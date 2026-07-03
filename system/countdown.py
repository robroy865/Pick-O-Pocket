# system/countdown.py
# Countdown timer state — runs off ticks_ms(), independent of the RTC clock.
# Keeps counting even if the user navigates away; checked from
# idle.system_tick() so it pulls focus when it reaches zero.

import time

_end_tick = None   # ticks_ms() target; None = not running
_fired    = False  # True once is_due() has reported expiry (prevents re-firing)
_set_h = _set_m = _set_s = 0   # duration last passed to start() — for ring-screen display


def start(hours, minutes, seconds):
    global _end_tick, _fired, _set_h, _set_m, _set_s
    _set_h, _set_m, _set_s = hours, minutes, seconds
    total_ms  = ((hours * 60 + minutes) * 60 + seconds) * 1000
    _end_tick = time.ticks_add(time.ticks_ms(), total_ms)
    _fired    = False


def get_set_duration():
    """(hours, minutes, seconds) last passed to start()."""
    return _set_h, _set_m, _set_s


def stop():
    global _end_tick, _fired
    _end_tick = None
    _fired    = False


def is_running():
    return _end_tick is not None


def remaining_seconds():
    if _end_tick is None:
        return 0
    diff = time.ticks_diff(_end_tick, time.ticks_ms())
    return max(0, (diff + 999) // 1000)


def is_due():
    global _fired
    if _end_tick is None or _fired:
        return False
    if time.ticks_diff(time.ticks_ms(), _end_tick) >= 0:
        _fired = True
        return True
    return False
