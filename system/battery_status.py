# system/battery_status.py
# Battery monitoring with background updates every 30 seconds.
# Call tick() from the main loop to keep readings fresh.
# Call run(oled, buttons) to show the cached data. Press LEFT to exit.

from system.config import BATTERY_CORRECTION, BATTERY_MAX, BATTERY_MIN, BATTERY_LOW_LEVELS
from system import wifi_state
from system import charge_mode
import time

UPDATE_INTERVAL_MS = 5000  # 5 seconds - this is to check the battery status every 5 seconds, which is more frequent than the original 30 seconds, to ensure more up-to-date information is available when the user checks the battery status. 

_voltage         = 0.0
_percent         = 0
_charging        = False
_prev_charging   = None   # None = first read, no transition yet
_charge_event    = None   # "plugin" | "plugout" | None
_low_batt_event  = False  # True when a low-battery threshold is newly crossed
_alerted_levels  = set()  # thresholds already notified this session
_last_update     = None   # None forces a read on first tick()


def check_low_level(percent):
    """Mark any newly-crossed low-battery thresholds, from either a real
    reading or the rough estimate in battery_estimate.py — shares
    _alerted_levels so a threshold never fires twice regardless of which
    source caught it first."""
    global _low_batt_event
    # Mark ALL newly crossed levels at once so only one notification fires
    # even if the battery drops several levels between checks
    newly = [l for l in BATTERY_LOW_LEVELS if percent <= l and l not in _alerted_levels]
    if newly:
        for l in newly:
            _alerted_levels.add(l)
        _low_batt_event = True


def _read():
    global _voltage, _percent, _charging, _prev_charging, _charge_event
    raw_volts = charge_mode.read_vsys()

    # debug print - useful for checking
    print(f"Volts: {raw_volts}")

    # Normal use is only possible on battery, except in programming mode.
    # (This used to be a guess from the voltage, which a full battery could fool.)
    new_chg   = charge_mode.programming
    volts     = raw_volts + BATTERY_CORRECTION
    _voltage  = round(volts, 2)
    pct       = (volts - BATTERY_MIN) / (BATTERY_MAX - BATTERY_MIN) * 100
    _percent  = round(max(0, min(100, pct)))

    if _prev_charging is not None and new_chg != _prev_charging:
        _charge_event = "plugin" if new_chg else "plugout"

    _charging      = new_chg
    _prev_charging = new_chg

    check_low_level(_percent)


def get_low_batt_event():
    global _low_batt_event
    ev = _low_batt_event
    _low_batt_event = False
    return ev


def tick():
    global _last_update
    now = time.ticks_ms()
    if _last_update is None or time.ticks_diff(now, _last_update) >= UPDATE_INTERVAL_MS:
        _read()
        _last_update = now


def get_charge_event():
    global _charge_event
    ev = _charge_event
    _charge_event = None
    return ev


def get_percent():
    """Last real VSYS-derived reading — used by battery_estimate.py as its
    anchor point once that reading becomes unavailable."""
    return _percent


def is_charging():
    return _charging


def draw_low_batt_notification(oled):
    oled.fill(0)
    title = "BATTERY LOW"
    oled.text(title, (128 - len(title) * 8) // 2, 0, 1)
    bx = (128 - 56) // 2
    oled.rect(bx, 14, 56, 22, 1)
    oled.fill_rect(bx + 56, 20, 6, 10, 1)
    fill_w = int(52 * _percent / 100)
    if fill_w > 0:
        oled.fill_rect(bx + 2, 16, fill_w, 18, 1)
    pct_str = f"{_percent}%"
    oled.text(pct_str, (128 - len(pct_str) * 8) // 2, 48, 1)
    oled.show()


def draw_plugin_notification(oled):
    oled.fill(0)

    label = "CHARGING"
    oled.text(label, (128 - len(label) * 8) // 2, 0, 1)

    # Original coords flipped vertically (tip now at bottom) and
    # remapped to x: centred on 128px screen, y: 10..60 (below label).
    import array
    bolt = array.array('h', [
        46, 60,   # tip (bottom)
        76, 29,   # upper arm — right, kink level
        61, 29,   # kink notch
        81, 10,   # top right
        59, 10,   # top left
        46, 37,   # kink — left extension
        56, 37,   # kink — back to lower arm
    ])
    oled.poly(0, 0, bolt, 1, True)
    oled.show()


def draw_plugout_notification(oled):
    oled.fill(0)

    label = "BATTERY"
    oled.text(label, (128 - len(label) * 8) // 2, 0, 1)

    # Horizontal battery bar — 56px body, centred on screen
    bx = (128 - 56) // 2   # = 36
    oled.rect(bx, 16, 56, 22, 1)                        # body
    oled.fill_rect(bx + 56, 22, 6, 10, 1)               # nub
    fill_w = int(52 * _percent / 100)
    if fill_w > 0:
        oled.fill_rect(bx + 2, 18, fill_w, 18, 1)       # charge level

    pct_str = f"{_percent}%"
    oled.text(pct_str, (128 - len(pct_str) * 8) // 2, 48, 1)
    oled.show()


def _draw(oled):
    oled.fill(0)

    # Header — centred in the left panel (0..103)
    label = "CHARGING" if _charging else "BATTERY"
    oled.text(label, (104 - len(label) * 8) // 2, 0, 1)

    # Mask readings while charging (VSYS skewed by USB voltage).
    # Once WiFi has been on this session (VSYS pin corrupted by cyw43 SPI
    # clock — see wifi_state.battery_sense_compromised()), fall back to
    # the rough time/current estimate and label it clearly.
    display_percent = _percent   # default for battery bar

    if _charging:
        oled.text("--%", 8, 21, 1)
        oled.text("--V", 8, 36, 1)
    elif wifi_state.battery_sense_compromised():
        from system import battery_estimate
        est = battery_estimate.estimate()
        display_percent = est if est is not None else _percent
        pct_str = str(display_percent) + "%"
        oled.text(pct_str,     (104 - len(pct_str) * 8) // 2, 14, 1)
        oled.text("est. until", 12,                             27, 1)
        oled.text("reboot",     28,                             40, 1)
    else:
        oled.text(f"{_percent}%", 8, 21, 1)
        oled.text(f"{_voltage}V", 8, 36, 1)

    # Back button
    oled.text("<", 2, 54, 1)

    # Vertical battery bar (right side)
    bx, by, bw, bh = 108, 4, 16, 56
    oled.rect(bx, by, bw, bh, 1)
    inner_h  = bh - 2
    filled_h = int(inner_h * display_percent / 100)
    if filled_h > 0:
        oled.fill_rect(bx + 1, by + 1 + (inner_h - filled_h), bw - 2, filled_h, 1)

    oled.show()


def run(oled, buttons):
    from system import idle

    _draw(oled)
    last_drawn = _last_update

    while True:
        if buttons.left():
            oled.fill(0)
            oled.show()
            return

        if idle.system_tick(oled, buttons):
            # Screensaver/sleep just ended — wait for button release then redraw
            while idle.any_button(buttons):
                time.sleep(0.01)
            _draw(oled)
            last_drawn = _last_update
        elif _last_update != last_drawn:
            # 30-second background update arrived — refresh display
            _draw(oled)
            last_drawn = _last_update

        time.sleep(0.05)
