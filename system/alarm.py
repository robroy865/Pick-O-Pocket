# system/alarm.py
# Daily alarm — fires once per matching minute, checked from idle.system_tick()
# so it pulls focus regardless of what menu/game is currently active.

import machine
from system import settings

_last_fired = None   # (year, month, day, hour, minute) of the last trigger


def is_due():
    """True once, the first time the RTC matches the saved alarm time."""
    global _last_fired

    if not settings.get("alarm_enabled"):
        return False

    t = machine.RTC().datetime()
    if t[0] < 2024:
        return False   # clock never synced — can't know real time

    h, m = t[4], t[5]
    if h != settings.get("alarm_hour") or m != settings.get("alarm_minute"):
        return False

    key = (t[0], t[1], t[2], h, m)
    if key == _last_fired:
        return False   # already triggered this exact minute

    _last_fired = key
    return True
