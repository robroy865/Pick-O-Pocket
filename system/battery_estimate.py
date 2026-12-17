# system/battery_estimate.py
# Rough battery-percent estimate for when real VSYS sensing is unavailable
# (see wifi_state.battery_sense_compromised()).
#
# This is NOT a measurement — there's no current-sense hardware on this
# board (no shunt resistor, no fuel-gauge IC). It's a coulomb-counting
# style estimate: integrate known typical current draw over elapsed time,
# anchored to the last real reading captured the moment the real sensor
# became unusable. Accuracy depends entirely on BATTERY_CAPACITY_MAH /
# BASELINE_CURRENT_MA / WIFI_EXTRA_CURRENT_MA in config.py being close to
# reality — treat the result as a ballpark, not a precise number.

import time
from system import wifi_state
from system import bluetooth_link
from system.config import (
    BATTERY_CAPACITY_MAH, BASELINE_CURRENT_MA, WIFI_EXTRA_CURRENT_MA,
    BLUETOOTH_EXTRA_CURRENT_MA,
)

_baseline_percent  = None
_baseline_time     = None
_last_tick         = None
_wifi_elapsed_ms   = 0
_bluetooth_elapsed_ms = 0
_charge_elapsed_ms = 0   # time spent charging — excluded from drain calculation


def tick(last_known_percent):
    """Call every loop once battery_sense_compromised() is True.
    Anchors the estimate to last_known_percent on the first call."""
    global _baseline_percent, _baseline_time, _last_tick, _wifi_elapsed_ms, _charge_elapsed_ms
    global _bluetooth_elapsed_ms
    from system import battery_status  # lazy — avoids circular import

    now = time.ticks_ms()

    if _baseline_percent is None:
        _baseline_percent = last_known_percent
        _baseline_time    = now
        _last_tick        = now
        return

    dt = time.ticks_diff(now, _last_tick)
    if battery_status.is_charging():
        _charge_elapsed_ms += dt   # don't count drain while plugged in
    elif wifi_state.is_active():
        _wifi_elapsed_ms += dt
    elif bluetooth_link.is_on():
        _bluetooth_elapsed_ms += dt
    _last_tick = now


def estimate():
    """Estimated percent remaining (int), or None before tick() has run."""
    if _baseline_percent is None:
        return None

    total_hours  = time.ticks_diff(_last_tick, _baseline_time) / 3600000
    wifi_hours   = _wifi_elapsed_ms / 3600000
    bluetooth_hours = _bluetooth_elapsed_ms / 3600000
    charge_hours = _charge_elapsed_ms / 3600000
    active_hours = total_hours - charge_hours   # exclude time plugged in

    consumed_mah     = BASELINE_CURRENT_MA * active_hours + WIFI_EXTRA_CURRENT_MA * wifi_hours
    consumed_mah    += BLUETOOTH_EXTRA_CURRENT_MA * bluetooth_hours
    consumed_percent = consumed_mah / BATTERY_CAPACITY_MAH * 100

    return max(0, min(100, round(_baseline_percent - consumed_percent)))
