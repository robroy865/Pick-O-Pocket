# system/wifi_networks.py
# Persists saved WiFi credentials to data/wifi.json.
# Format: [{"ssid": "...", "password": "..."}, ...]

import ujson

_FILE = "data/wifi.json"


def _load():
    try:
        with open(_FILE) as f:
            return ujson.load(f)
    except:
        return []


def _save(nets):
    try:
        import uos
        try:
            uos.mkdir("data")
        except:
            pass
        with open(_FILE, "w") as f:
            f.write(ujson.dumps(nets))
    except Exception as e:
        print("wifi_networks: save failed:", e)


def get_all():
    return _load()


def find(ssid):
    """Return saved password for ssid, or None."""
    for n in _load():
        if n.get("ssid") == ssid:
            return n.get("password")
    return None


def save(ssid, password):
    """Save or update credentials for ssid."""
    nets = _load()
    for n in nets:
        if n.get("ssid") == ssid:
            n["password"] = password
            _save(nets)
            return
    nets.append({"ssid": ssid, "password": password})
    _save(nets)


def remove(ssid):
    nets = [n for n in _load() if n.get("ssid") != ssid]
    _save(nets)
