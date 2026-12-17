# system/idle.py
# Handles:
# - inactivity timing
# - screensaver launching
# - sleep/wake behaviour

import time
import random
from system import sound
from system import battery_status
from system import battery_estimate
from system import wifi_state
from system import bluetooth_link
from system.config import BLUETOOTH_IDLE_OFF_MS
from system import alarm
from system import countdown
from machine import ADC
import machine

# TEMP setup for Pico
# Cached from settings; call reload_settings() after boot or after saving settings.
_temp_adc        = ADC(4)
_temp_c          = 0.0
_temp_warn_c     = 55.0
_temp_event      = False
_last_temp_check = None
_TEMP_INTERVAL   = 5000
_min_temp_c       = 40

# Cached from settings; call reload_settings() after boot or after saving settings.
_screensaver_timeout_ms = 120000   # ms idle before screensaver starts
_sleep_timeout_ms       = 30000    # ms screensaver runs before sleep


_NEVER = 0x7FFFFFFF  # ~596 h; used when "never" is selected

# ===Loading settings from file===
def reload_settings():
    global _screensaver_timeout_ms, _sleep_timeout_ms, _temp_warn_c, _min_temp_c
    from system import settings
    _screensaver_timeout_ms = settings.get("screensaver_timeout_ms")
    _sleep_timeout_ms       = settings.get("sleep_timeout_ms")
    _temp_warn_c            = settings.get("temp_warn")
    _min_temp_c             = settings.get("temp_resume")

# ============================================
#  Temperature monitoring (Pico internal sensor)
# ============================================
def _read_temp():
    global _temp_c, _temp_event, _last_temp_check
    now = time.ticks_ms()
    if _last_temp_check is None or time.ticks_diff(now, _last_temp_check) >= _TEMP_INTERVAL:
        raw     = _temp_adc.read_u16()
        volts   = raw * 3.3 / 65535
        _temp_c = round(27 - (volts - 0.706) / 0.001721, 1)

        # debug print - usefull for cheching where ticks happen   
        print(f"Temp : {_temp_c}C ")
        
        _last_temp_check = now
        if _temp_c >= _temp_warn_c:
            _temp_event = True


def _draw_temp_warning(oled, y_offset=0, x_offset=0, show_cooling=True):
    oled.fill(0)
    oled.text(f"Too Hot: {_temp_c}C",  x_offset, 16 + y_offset, 1)
    if show_cooling:
        oled.text("Cooling down...", x_offset, 28 + y_offset, 1)
    else:
        oled.text("Back shortly...", x_offset, 28 + y_offset, 1)
    oled.text(f"Target: {_min_temp_c}C", x_offset, 40 + y_offset, 1)
    oled.show()


def _wait_for_cooldown(oled):
    print("IDLE: temperature cooldown")
    offsets = [
        (0, -8), (4, -8), (8, -8),
        (8, 0), (8, 8), (4, 8),
        (0, 8), (0, 0), (4, 0),
    ]
    i = 0
    while True:
        x, y = offsets[random.randint(0, len(offsets) - 1)]
        _draw_temp_warning(oled, y_offset=y, x_offset=x, show_cooling=(i % 2 == 0))
        i += 1
        _read_temp()
        if _temp_c <= _min_temp_c:
            break
        time.sleep(5)
    oled.fill(0)
    oled.show()

def _bluetooth_idle_check():
    # Normally sleep switches Bluetooth off first. This is for when the
    # screensaver or sleep is set to "never", so it cannot stay on unnoticed.
    if bluetooth_link.is_on():
        idle_time = time.ticks_diff(time.ticks_ms(), last_input_time)
        if idle_time > BLUETOOTH_IDLE_OFF_MS:
            print("IDLE: Bluetooth off, no button press for 5 minutes")
            bluetooth_link.turn_off()


def temp_tick(oled):
    global _temp_event
    _bluetooth_idle_check()    # here, because screensavers call temp_tick() too
    _read_temp()
    if _temp_event:
        _temp_event = False
        _wait_for_cooldown(oled)
        return True
    return False


# ============================================
#  Alarm/timer check for active gameplay loops
#  Lighter than system_tick() — skips screensaver/battery
#  handling so it can be called every frame during a game.
# ============================================
def clock_tick(oled, buttons):
    if alarm.is_due():
        from ui import clock_menu
        clock_menu.run_alarm_ring(oled, buttons)
        return True

    if countdown.is_due():
        from ui import clock_menu
        clock_menu.run_timer_ring(oled, buttons)
        return True

    return False

# ============================================
#  Screensaver and sleep handling
# ============================================
# Last user interaction time
last_input_time = time.ticks_ms()

_screensaver_items = []

def set_screensavers(items):
    global _screensaver_items
    _screensaver_items = items


# True if any button is pressed
def any_button(buttons):
    return (
        buttons.left()
        or buttons.right()
        or buttons.up()
        or buttons.down()
    )


# Reset inactivity timer
def reset_timer():
    global last_input_time
    last_input_time = time.ticks_ms()


# Check if idle timeout reached
def should_start_screensaver(buttons):

    if any_button(buttons):
        reset_timer()
        return False

    idle_time = time.ticks_diff(
        time.ticks_ms(),
        last_input_time
    )

    if _screensaver_timeout_ms == 0:
        return False  # "never" screensaver
    return idle_time > _screensaver_timeout_ms


# Run one random screensaver from the list passed in by main.py
def run_random_screensaver(oled, buttons):

    # Safety check: no savers found
    if len(_screensaver_items) == 0:
        return

    # Pick one saver name
    selected = random.choice(_screensaver_items)

    print("IDLE: starting screensaver:", selected)

    # Import selected saver module dynamically
    module_name = "screensavers." + selected
    saver = __import__(module_name, None, None, ["run"])

    # IMPORTANT:
    # return WHY the saver stopped
    return saver.run(
        oled,
        buttons,
        duration_ms=_sleep_timeout_ms if _sleep_timeout_ms > 0 else _NEVER
    )



# ============================================
# Main system tick to be called every iteration of any main loop
# ============================================

def system_tick(oled, buttons):
    sound.update()

    # Once the radio's been switched on this session, GPIO29 (VSYS sense)
    # is corrupted by the wireless chip's SPI clock and won't recover until
    # reboot — stop polling the real sensor and fall back to a rough
    # time/current estimate instead. See wifi_state.battery_sense_compromised().
    if wifi_state.battery_sense_compromised():
        battery_estimate.tick(battery_status.get_percent())
        # Charging current isn't modelled, so don't let the estimate raise
        # a low-battery alarm while plugged in — it'd just be wrong.
        if not battery_status.is_charging():
            est = battery_estimate.estimate()
            if est is not None:
                battery_status.check_low_level(est)
    else:
        battery_status.tick()

    if temp_tick(oled):
        return True

    if alarm.is_due():
        from ui import clock_menu
        clock_menu.run_alarm_ring(oled, buttons)
        return True

    if countdown.is_due():
        from ui import clock_menu
        clock_menu.run_timer_ring(oled, buttons)
        return True

    if battery_status.get_low_batt_event():
        battery_status.draw_low_batt_notification(oled)
        sound.play_blocking(sound.DEAD_BATT)
        return True

    event = battery_status.get_charge_event()
    if event == "plugin":
        battery_status.draw_plugin_notification(oled)
        sound.play_blocking(sound.PLUG_IN)
        time.sleep(2)
        return True
    elif event == "plugout":
        battery_status.draw_plugout_notification(oled)
        sound.play_blocking(sound.PLUG_OUT)
        time.sleep(2)
        return True

    return handle_idle(oled, buttons)


# Handle full idle sequence
def handle_idle(oled, buttons):

    if should_start_screensaver(buttons):

        result = run_random_screensaver(
            oled,
            buttons
        )

        if result == "timeout":
            simple_sleep(oled, buttons)

        reset_timer()
                
        return True

    return False

#SLEEPY animation
def sleep_animation(oled):

    messages = [
        "Sleepy.",
        "Sleepy..",
        "Sleepy...",
        "Zzz"
    ]

    for msg in messages:

        oled.fill(0)

        x = (128 - len(msg) * 8) // 2
        oled.text(msg, x, 28, 1)

        oled.show()

        # Pump sound.update() in small steps (rather than one time.sleep(0.5))
        # so the queued SLEEP jingle actually advances while the animation
        # plays, instead of sitting frozen in the queue until simple_sleep's
        # lightsleep loop picks it back up afterwards.
        for _ in range(10):
            sound.update()
            time.sleep(0.05)

    # The jingle can easily outlast the animation above — if we moved on to
    # machine.lightsleep() while it's still sounding, each lightsleep nap
    # glitches the PWM output into audible static. Wait it out here instead,
    # capped so a stuck/silent sound module can't hang sleep forever.
    waited_ms = 0
    while sound.is_busy() and waited_ms < 8000:
        sound.update()
        time.sleep(0.05)
        waited_ms += 50

# Simple sleep:
# - add going to sleep animation
# - OLED off
# - WiFi radio off if it was left on (lightsleep() doesn't touch the cyw43
#   chip — it's separate silicon and keeps drawing power on its own).
#   Not reactivated on wake; whatever screen needs it next turns it back on,
#   same as any other cold start.
# - Bluetooth off as well: this disconnects Deskbot. Press Connect again after
#   waking up.
# - CPU paused via lightsleep() between checks (real power saving — see
#   below) rather than spinning in a tight time.sleep() poll loop
# - wakes on: any button press (instant, via GPIO IRQ), the alarm, or the
#   countdown timer becoming due
def simple_sleep(oled, buttons):

    print("IDLE: entering sleep")
    if wifi_state.is_active():
        wifi_state.disable()
    bluetooth_link.turn_off()
    sound.play_jing(sound.SLEEP)
    sleep_animation(oled)
    oled.sleep(True)

    # A GPIO falling edge ends lightsleep() immediately, so a button press
    # wakes instantly rather than waiting for the next poll. The handler
    # itself does nothing — the edge alone is enough to end the sleep.
    wake_pins = [buttons.up_pin, buttons.down_pin, buttons.left_pin, buttons.right_pin]
    for p in wake_pins:
        p.irq(trigger=machine.Pin.IRQ_FALLING, handler=lambda pin: None)

    try:
        while True:
            sound.update()

            if any_button(buttons):
                break

            if alarm.is_due():
                from ui import clock_menu
                clock_menu.run_alarm_ring(oled, buttons)
                oled.sleep(False)
                reset_timer()
                return

            if countdown.is_due():
                from ui import clock_menu
                clock_menu.run_timer_ring(oled, buttons)
                oled.sleep(False)
                reset_timer()
                return

            # Pauses the CPU clock instead of busy-waiting — the 1s cap is
            # just how often we re-check the alarm/timer; a button press
            # wakes well before that via the IRQ above.
            machine.lightsleep(1000)
    finally:
        for p in wake_pins:
            p.irq(handler=None)

    print("IDLE: wake detected")
    oled.sleep(False)

    while any_button(buttons):
        time.sleep(0.01)

    reset_timer()