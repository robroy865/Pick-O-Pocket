# system/settings.py
# Persistent user preferences for pic-o-pocket.
# Persists to data/settings.json.

import ujson

_FILE = "data/settings.json"

DEFAULTS = {
    "first_run":              True,
    "username":               "Player",
    "volume":                 50,        # 0–100; maps to PWM 0–10000
    "screensaver_timeout_ms": 50000,    # idle ms before screensaver starts
    "sleep_timeout_ms":       30000,     # ms screensaver runs before sleep
    "temp_warn": 55,              # Celsius; when to show temp warning screen and pause console operation
    "temp_resume": 40,            # Celsius; when to resume normal operation after temp warning
    "ntc_enabled": True,          # Whether to use the NTC thermistor for temperature readings. Toggle off when not present
    "wifi_enabled":  False,   # Last user-chosen WiFi state, for display only — boot always forces off
    "utc_offset":    0,       # Hours offset from UTC (-12 .. +14)
    "boot_wifi":     "no",    # "no" | "sync" | "on" — WiFi behaviour at boot
    "weather_lat":   0.0,
    "weather_lon":   0.0,
    "weather_city":  "",      # Empty = location not set yet
    "last_wifi_ssid": "",     # Most recently connected SSID — offered on On/Off toggle
    "alarm_enabled":  False,
    "alarm_hour":     7,
    "alarm_minute":   0,
}

def load():
    try:
        with open(_FILE, "r") as f:
            data = ujson.load(f)
    except:
        # Read/parse failed (transient I/O hiccup, missing file, etc.) — fall
        # back to defaults in memory only. Do NOT save here: the file on disk
        # may still be intact, and writing defaults now would permanently
        # wipe any real settings on the next successful read.
        return dict(DEFAULTS)

    # Backfill any keys added in later firmware versions
    changed = False
    for k, v in DEFAULTS.items():
        if k not in data:
            data[k] = v
            changed = True
    if changed:
        save(data)
    return data


def _dumps_pretty(data):
    out = "{\n"
    items = list(data.items())
    for i, (k, v) in enumerate(items):
        comma = "," if i < len(items) - 1 else ""
        # ujson.dumps() already escapes strings correctly and handles bools/
        # dicts/numbers — the old manual '"' + v + '"' wrapping for strings
        # didn't escape quotes/backslashes, which could corrupt the file
        # and silently reset all settings to defaults on the next load().
        out += '"' + k + '": ' + ujson.dumps(v) + comma + "\n"
    out += "}"
    return out


def save(data):
    try:
        import uos
        try:
            uos.mkdir("data")
        except:
            pass
        with open(_FILE, "w") as f:
            f.write(_dumps_pretty(data))
    except Exception as e:
        print("settings: save failed:", e)


def get(key):
    return load().get(key, DEFAULTS.get(key))


def set(key, value):
    data = load()
    data[key] = value
    save(data)


print("settings: module loaded")
