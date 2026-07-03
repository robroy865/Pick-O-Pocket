# system/weather.py
# Fetch current weather from Open-Meteo (free, no API key).
# City geocoding via Open-Meteo Geocoding API.
# Both use plain HTTP so no SSL/urequests dependency.
# Cache stored in data/weather_cache.json.

import ujson

try:
    import socket
    HAS_SOCKET = True
except ImportError:
    HAS_SOCKET = False

_CACHE_FILE = "data/weather_cache.json"

_WMO = {
    0:  "Clear sky",
    1:  "Mainly clear",  2:  "Pt cloudy",   3:  "Overcast",
    45: "Fog",           48: "Icing fog",
    51: "Lt drizzle",    53: "Drizzle",      55: "Hvy drizzle",
    61: "Lt rain",       63: "Rain",         65: "Hvy rain",
    71: "Lt snow",       73: "Snow",         75: "Hvy snow",
    80: "Showers",       81: "Showers",      82: "Hvy showers",
    95: "Thunderstorm",
}


def _wmo_desc(code):
    return _WMO.get(int(code), "Code " + str(code))


def _http_get(host, path):
    """Minimal HTTP/1.0 GET — returns response body string or None."""
    if not HAS_SOCKET:
        return None
    try:
        addr = socket.getaddrinfo(host, 80)[0][-1]
        s = socket.socket()
        s.settimeout(10)
        s.connect(addr)
        req = "GET " + path + " HTTP/1.0\r\nHost: " + host + "\r\nConnection: close\r\n\r\n"
        s.send(req.encode())
        data = bytearray()
        while True:
            chunk = s.recv(512)
            if not chunk:
                break
            data += chunk
        s.close()
        sep = data.find(b"\r\n\r\n")
        return data[sep + 4:].decode("utf-8", "ignore") if sep >= 0 else None
    except Exception as e:
        print("weather _http_get:", e)
        return None


def load_cache():
    """Return cached weather dict or None."""
    try:
        with open(_CACHE_FILE) as f:
            return ujson.load(f)
    except:
        return None


def _save_cache(data):
    try:
        import uos
        try:
            uos.mkdir("data")
        except:
            pass
        with open(_CACHE_FILE, "w") as f:
            f.write(ujson.dumps(data))
    except Exception as e:
        print("weather _save_cache:", e)


def fetch(lat, lon, city="", ts_str=""):
    """Fetch current weather and update cache. Returns dict or None."""
    path = (
        "/v1/forecast?latitude=" + str(lat) +
        "&longitude=" + str(lon) +
        "&current_weather=true&forecast_days=1"
    )
    body = _http_get("api.open-meteo.com", path)
    if body is None:
        return None
    try:
        cw = ujson.loads(body)["current_weather"]
        data = {
            "temp":  cw["temperature"],
            "wind":  cw["windspeed"],
            "code":  cw["weathercode"],
            "desc":  _wmo_desc(cw["weathercode"]),
            "city":  city,
            "ts":    ts_str,
        }
        _save_cache(data)
        return data
    except Exception as e:
        print("weather fetch parse:", e)
        return None


def geocode(city_name):
    """Look up city → (lat, lon, display_name) or None."""
    path = "/v1/search?name=" + city_name.replace(" ", "%20") + "&count=1"
    body = _http_get("geocoding-api.open-meteo.com", path)
    if body is None:
        return None
    try:
        results = ujson.loads(body).get("results")
        if not results:
            return None
        r = results[0]
        name  = r.get("name", city_name)
        cc    = r.get("country_code", "")
        label = (name + ", " + cc) if cc else name
        return (r["latitude"], r["longitude"], label)
    except Exception as e:
        print("weather geocode parse:", e)
        return None
