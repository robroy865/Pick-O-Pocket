# system/charge_mode.py
# Charge mode for pic-o-pocket.
#
# When USB is plugged in, nothing else runs: no menu, no games, no WiFi.
# The Pico only watches the battery and gives two kinds of alarm:
#   WARNING  battery warm, or time to unplug: a 1 second beep every 7 seconds
#   DANGER   battery too hot, or the slide switch is on: a 1 second siren
#            every other second, and a flashing screen. The switch alarm only
#            ends when USB is unplugged AND the switch is off (power gone).
# The sounds are in system/sound.py, the limits in system/config.py.
#
# IMPORTANT: this code can only WARN. It cannot stop or slow the charging,
# because the TP4056 charger works on its own. Never leave it charging
# unattended.
#
# How it is used (see main.py):
#   1. At start-up main.py calls run() if USB is plugged in.
#      run() never returns, unless programming mode is chosen.
#   2. start_watch() then checks every 2 seconds in the background. If USB is
#      plugged in while the PicoPocket is in use, it restarts into charge mode.
#
# Programming mode: hold any button for 2 seconds while USB is plugged in.
# Everything then works as normal for testing code, but the temperature and
# switch alarms stay on (the 45 minute warning does not).

import math
import sys
import time
import machine
from machine import ADC, Pin, Timer

from system import wifi_state
from system.config import (
    CHARGE_WARM_C, CHARGE_HOT_C, CHARGE_REMIND_MIN, CHARGE_WARN_VOLUME,
    CHARGE_DANGER_VOLUME, CHARGE_SWITCH_ON_V, VSYS_ADC_PIN, VBUS_SENSE_PIN,
)

programming = False      # True while in programming mode (USB is plugged in)

_SCREEN_ON_MS = 10000    # screen stays on this long after a button press
_HOLD_MS      = 2000     # hold a button this long for programming mode
_COOLER_BY    = 2        # an alarm ends when it is this many degrees cooler

# How often each alarm sounds, and how often its message flashes
_WARN_SOUND_MS   = 7000
_WARN_FLASH_MS   = 14000
_DANGER_SOUND_MS = 2000
_DANGER_FLASH_MS = 5000
_FLASH_ON_MS     = 2000  # how long a flashed message stays on the screen


# ============================================
#  USB signal
#  On the W boards this signal goes to the WiFi chip, not to a normal pin.
#  Reading it wakes the chip, but does not turn WiFi on.
# ============================================
def usb_present():
    """True or False, or None if the signal cannot be read."""
    try:
        if wifi_state.available():
            return bool(Pin("WL_GPIO2", Pin.IN).value())
        return bool(Pin(VBUS_SENSE_PIN, Pin.IN).value())   # boards without WiFi
    except Exception as e:
        print("CHARGE: USB signal error:", e)
        return None


def wifi_chip_off():
    """Switch the WiFi chip fully off to save the battery. It starts again by
    itself when WiFi is turned on. Does nothing once WiFi has been used."""
    if not wifi_state.available() or wifi_state.battery_sense_compromised():
        return
    try:
        wifi_state.get_wlan().deinit()
    except Exception as e:
        print("CHARGE: WiFi chip off failed:", e)


# ============================================
#  VSYS voltage (what the Pico runs on)
#  GPIO29 measures VSYS, but it is also the clock line to the WiFi chip. So we
#  borrow the pin for a moment and put its settings back exactly as they were.
# ============================================
if "RP2350" in sys.implementation._machine:        # Pico 2 W
    _IO_BASE, _PAD_BASE, _WATCHDOG_BASE = 0x40028000, 0x40038000, 0x400D8000
else:                                              # Pico W
    _IO_BASE, _PAD_BASE, _WATCHDOG_BASE = 0x40014000, 0x4001C000, 0x40058000

_CTRL = _IO_BASE + VSYS_ADC_PIN * 8 + 4            # what the pin is used for
_PAD  = _PAD_BASE + VSYS_ADC_PIN * 4 + 4           # its electrical settings


def read_vsys():
    """VSYS in volts. The speaker pulls the voltage down in very short pulses,
    so take five readings and keep the highest."""
    best = 0
    for _ in range(5):
        best = max(best, _read_vsys_once())
        time.sleep_us(137)
    return best


def _read_vsys_once():
    irq  = machine.disable_irq()                   # nobody else may use the pin now
    ctrl = machine.mem32[_CTRL]
    pad  = machine.mem32[_PAD]
    try:
        if wifi_state.available():
            Pin(25, Pin.OUT, value=1)              # connects VSYS to GPIO29
        adc = ADC(Pin(VSYS_ADC_PIN))
        time.sleep_us(20)
        total = 0
        for _ in range(16):
            total += adc.read_u16()
    finally:
        machine.mem32[_PAD]  = pad                 # give the pin back
        machine.mem32[_CTRL] = ctrl
        machine.enable_irq(irq)
    return total / 16 / 65535 * 3.3 * 3            # the board divides VSYS by 3


# ============================================
#  Battery temperature
#  Same formula as system/minor_status.py, without its 5 degree correction,
#  which is only for use on battery.
# ============================================
_ntc = ADC(Pin(28))
_ntc_enabled = True


def read_batt_temp():
    """Degrees C, or None if there is no (working) sensor."""
    if not _ntc_enabled:
        return None
    total = 0
    for _ in range(16):
        total += _ntc.read_u16()
    v = total / 16 / 65535 * 3.3
    if v <= 0 or v >= 3.3:
        return None
    r = 10000 * v / (3.3 - v)
    if r < 500 or r > 50000:
        return None
    ln_r = math.log(r)
    return 1 / (0.0048554654 - 0.0004132593 * ln_r
                + 0.0000029348 * ln_r ** 3) - 273.15


# ============================================
#  Alarm checks, used by charge mode and programming mode
# ============================================
_level     = 0           # 0 = fine, 1 = warm, 2 = too hot
_switch_on = False       # True once the slide switch was found to be on
_low_volts = 0           # low voltage readings in a row

# A note that survives a restart, but not a loss of power. It is written when
# USB is plugged in while the PicoPocket is in use: it was running on the
# battery then, so the slide switch must be on.
_NOTE      = _WATCHDOG_BASE + 0x0C                 # spare memory in the chip
_NOTE_TEXT = 0x50505357                            # "PPSW"


def _restart_with_switch_on():
    machine.mem32[_NOTE] = _NOTE_TEXT
    machine.reset()


def take_switch_note():
    """Call once at start-up: reads the note and wipes it."""
    global _switch_on
    _switch_on = machine.mem32[_NOTE] == _NOTE_TEXT
    machine.mem32[_NOTE] = 0


def _check_temp(temp):
    """Works out the new level. It only goes down again once the battery is
    clearly cooler, so the alarm does not switch on and off at the limit."""
    global _level
    if temp is None:
        _level = 0
    elif temp >= CHARGE_HOT_C or (_level == 2 and temp > CHARGE_HOT_C - _COOLER_BY):
        _level = 2
    elif temp >= CHARGE_WARM_C or (_level >= 1 and temp > CHARGE_WARM_C - _COOLER_BY):
        _level = 1
    else:
        _level = 0


def _check_switch(volts):
    """With the slide switch on, the battery pulls VSYS down. Two low readings
    in a row start the alarm. A higher voltage does not end it: a full battery
    stops pulling after a few seconds, although the switch is still on."""
    global _switch_on, _low_volts
    _low_volts = _low_volts + 1 if volts < CHARGE_SWITCH_ON_V else 0
    if _low_volts >= 2:
        _switch_on = True


# ============================================
#  Screens. Every line is centred, 16 characters at most.
# ============================================
def _show(oled, lines, inverted=False):
    oled.fill(1 if inverted else 0)
    for text, y in lines:
        oled.text(text, (128 - len(text) * 8) // 2, y, 0 if inverted else 1)
    oled.show()


def _values(temp, volts, minutes):
    t = "--C" if temp is None else "{:.0f}C".format(temp)
    text = "{} {:.2f}V".format(t, volts)
    return text if minutes is None else "{} {}min".format(text, minutes)


def _show_charging(oled, temp, volts, minutes):
    _show(oled, [
        ("CHARGING", 0),
        (_values(temp, volts, minutes), 14),
        ("NO TEMP SENSOR" if temp is None else "", 24),
        ("Unplug USB, then", 34),
        ("switch on to use", 44),
        ("Hold=programming", 56),
    ])


def _show_warning(oled, temp, volts, minutes):
    _show(oled, [
        ("BATTERY WARM" if _level == 1 else "TIME TO UNPLUG", 6),
        ("UNPLUG USB", 26),
        (_values(temp, volts, minutes), 48),
    ])


def _show_danger(oled, temp, usb):
    """Black on white, so it stands out. Shows both problems if there are two."""
    lines = []
    if _level == 2:
        lines += ["BATTERY TOO HOT!", "UNPLUG NOW" if usb else "{:.0f}C".format(temp)]
    if _switch_on:
        lines += ["SWITCH IS ON!"]
        if usb:
            lines += ["UNPLUG USB AND"]
        lines += ["TURN SWITCH OFF"]
    gap = 64 // len(lines)
    _show(oled, [(text, i * gap + (gap - 8) // 2)
                 for i, text in enumerate(lines)], inverted=True)


# ============================================
#  Charge mode
# ============================================
def run():
    """Runs while USB is plugged in. Restarts the Pico when USB is unplugged,
    except during the switch alarm: that goes on until the switch is off.
    Returns only if programming mode was chosen."""
    global programming, _ntc_enabled

    from system import settings, sound
    from system.buttons import Buttons
    from system.config import DISPLAY_ROTATION
    from system.display import create_display

    print("CHARGE: charge mode")
    oled    = create_display(rotation=DISPLAY_ROTATION)
    buttons = Buttons()
    _ntc_enabled = settings.get("ntc_enabled")
    user_volume  = settings.get("volume")

    def play(notes, min_volume):
        """Plays in the background, at min_volume or louder."""
        sound.set_volume(max(user_volume, min_volume))
        sound.play_jing(notes)

    start       = time.ticks_ms()
    last_second = time.ticks_add(start, -1000)     # do the first check at once
    last_button = start                            # the screen starts switched on
    press_start = None                             # when the button went down
    state       = 0                                # 0 = fine, 1 = warning, 2 = danger
    state_start = start                            # sounds and flashes count from here
    sounds_done = 0                                # alarm sounds so far in this state
    screen_on   = True
    redraw      = True
    unplugged   = 0                                # checks in a row without USB
    sensor_ok   = True
    minutes     = 0
    temp        = read_batt_temp()
    volts       = read_vsys()

    play(sound.CHARGE_START, CHARGE_WARN_VOLUME)

    while True:
        sound.update()
        now = time.ticks_ms()

        # ---- Buttons: show the screen, or hold for programming mode ----
        if buttons.left() or buttons.right() or buttons.up() or buttons.down():
            last_button = now
            if press_start is None:
                press_start = now
            elif time.ticks_diff(now, press_start) >= _HOLD_MS:
                sound.stop()
                oled.sleep(False)
                _show(oled, [("PROGRAMMING MODE", 12),
                             ("Alarms stay on", 32),
                             ("Keep switch OFF", 46)])
                time.sleep(1.5)
                while (buttons.left() or buttons.right()
                       or buttons.up() or buttons.down()):
                    time.sleep(0.05)
                programming = True
                return
        else:
            press_start = None

        # ---- Once a second: USB, temperature, switch and time ----
        # Only while the speaker is quiet, because it disturbs the voltage.
        if time.ticks_diff(now, last_second) >= 1000 and not sound.is_busy():
            last_second = now
            redraw  = True
            minutes = time.ticks_diff(now, start) // 60000

            # USB gone twice in a row: restart, which opens the normal menu.
            # (With the slide switch off, the Pico simply loses power.)
            unplugged = unplugged + 1 if usb_present() is False else 0
            if unplugged >= 2 and not _switch_on:
                machine.reset()

            temp  = read_batt_temp()
            volts = read_vsys()
            _check_temp(temp)
            if not unplugged:
                _check_switch(volts)               # only means something on USB

            # Sensor missing: beep once, the screen shows NO TEMP SENSOR
            if temp is None and sensor_ok:
                play(sound.CHARGE_WARNING, CHARGE_WARN_VOLUME)
                last_button = now
            sensor_ok = temp is not None

            # Danger comes before warning
            if _level == 2 or _switch_on:
                new_state = 2
            elif _level == 1 or minutes >= CHARGE_REMIND_MIN:
                new_state = 1
            else:
                new_state = 0
            if new_state != state:
                state       = new_state
                state_start = now
                sounds_done = 0

        # ---- Sound and screen ----
        in_state = time.ticks_diff(now, state_start)
        if state == 2:
            if in_state >= sounds_done * _DANGER_SOUND_MS:
                sounds_done = in_state // _DANGER_SOUND_MS + 1
                play(sound.CHARGE_DANGER, CHARGE_DANGER_VOLUME)
            flash = in_state % _DANGER_FLASH_MS < _FLASH_ON_MS
        elif state == 1:
            if in_state >= sounds_done * _WARN_SOUND_MS:
                sounds_done = in_state // _WARN_SOUND_MS + 1
                play(sound.CHARGE_WARNING, CHARGE_WARN_VOLUME)
            flash = in_state % _WARN_FLASH_MS < _FLASH_ON_MS
        else:
            flash = False

        want_on = flash or time.ticks_diff(now, last_button) < _SCREEN_ON_MS
        if want_on and (redraw or not screen_on):
            if state == 2:
                _show_danger(oled, temp, not unplugged)
            elif state == 1:
                _show_warning(oled, temp, volts, minutes)
            else:
                _show_charging(oled, temp, volts, minutes)
            redraw = False
        if want_on != screen_on:
            oled.sleep(not want_on)
            screen_on = want_on

        time.sleep(0.01)


# ============================================
#  Background check during normal use and in programming mode
#  A timer calls _watch() every second, also inside games, music and
#  screensavers, so none of those files need to know about charging.
# ============================================
_watch_timer = None
_watch_oled  = None
_last_volts  = None
_last_sound  = None
_last_flash  = None


def start_watch(oled):
    global _watch_timer, _watch_oled
    _watch_oled = oled
    if _watch_timer is None:
        _watch_timer = Timer(-1, period=1000, mode=Timer.PERIODIC, callback=_watch)


def _watch(timer):
    # Never ask the radio chip anything while it is starting, that can freeze
    # the PicoPocket. See set_radio_starting() in system/wifi_state.py.
    if wifi_state.is_radio_starting():
        return
    try:
        if programming:
            _watch_programming()
        elif _usb_was_plugged_in():
            _restart_with_switch_on()              # starts again in charge mode
    except Exception as e:
        print("CHARGE: watch error:", e)


def _usb_was_plugged_in():
    global _last_volts

    # WiFi has been used: the chip is awake, so simply ask it
    if wifi_state.battery_sense_compromised():
        return usb_present() is True

    # WiFi chip is off. Waking it every second would drain the battery, so
    # only ask when the voltage is above a full battery, or suddenly jumps up.
    volts = read_vsys()
    suspicious = volts > 4.25 or (_last_volts is not None
                                  and volts - _last_volts > 0.10)
    _last_volts = volts
    if not suspicious:
        return False
    if usb_present() is True:
        return True
    wifi_chip_off()
    return False


def _watch_programming():
    """Same alarms as charge mode. The message shows while the alarm sounds,
    then the screen gets its own picture back."""
    global _last_sound, _last_flash
    from system import sound

    usb = usb_present() is not False
    if not usb and not _switch_on:
        machine.reset()                            # unplugged: back to normal
    temp  = read_batt_temp()
    volts = read_vsys()
    _check_temp(temp)
    if usb:
        _check_switch(volts)

    if _level == 2 or _switch_on:
        notes, volume = sound.CHARGE_DANGER, CHARGE_DANGER_VOLUME
        sound_ms, flash_ms = _DANGER_SOUND_MS, _DANGER_FLASH_MS
    elif _level == 1:
        notes, volume = sound.CHARGE_WARNING, CHARGE_WARN_VOLUME
        sound_ms, flash_ms = _WARN_SOUND_MS, _WARN_FLASH_MS
    else:
        _last_sound = _last_flash = None
        return

    now = time.ticks_ms()
    if _last_sound is not None and time.ticks_diff(now, _last_sound) < sound_ms - 100:
        return
    _last_sound = now

    picture = None
    if _last_flash is None or time.ticks_diff(now, _last_flash) >= flash_ms - 100:
        _last_flash = now
        picture = bytes(_watch_oled.renderbuf)     # remember what was on the screen
        _watch_oled.sleep(False)
        if sound_ms == _DANGER_SOUND_MS:
            _show_danger(_watch_oled, temp, usb)
        else:
            _show_warning(_watch_oled, temp, volts, None)

    old = sound._volume
    sound.set_volume(volume)
    sound._volume = max(old, sound._volume)
    try:
        sound.play_blocking(notes)
    finally:
        sound._volume = old                        # back to the user's volume
        if picture:
            _watch_oled.renderbuf[:] = picture
            _watch_oled.show(True)
