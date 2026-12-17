# system/wifi_state.py
# Single source of truth for the WiFi radio's on/off state.
#
# main.py forces the radio off at boot (so it doesn't skew the VSYS ADC
# reading used for battery %), and ui/wifi_menu.py flips it on/off from the
# WIFI submenu. Both go through here instead of each holding their own
# network.WLAN handle, since main.py is the entry script and isn't meant to
# be imported back into by other modules.

try:
    import network
    HAS_WIFI = True
except ImportError:
    HAS_WIFI = False

_wlan        = None
_active      = False
_ever_active = False   # sticky — see battery_sense_compromised() below


def available():
    return HAS_WIFI


def is_active():
    return _active


def battery_sense_compromised():
    """True once the radio has been switched on this session.

    GPIO29 (VSYS_ADC_PIN in config.py) is wired to the wireless chip's SPI
    clock line on Pico W / Pico 2 W. Once cyw43 claims it, the VSYS-sense
    ADC reading in battery_status.py is garbage and stays that way even
    after disable() — only a reboot restores it. This stays True for the
    rest of the session even after the radio is turned back off, so
    callers know to stop trusting/polling that reading.
    """
    return _ever_active


# ============================================
#  Starting the radio chip
#  WiFi and Bluetooth share one chip. While it starts, MicroPython still lets
#  background tasks run in between. If one of them asks the chip something, the
#  chip is started a second time halfway through the first start, and the
#  PicoPocket can freeze. So: whoever starts the chip sets this note first, and
#  system/charge_mode.py skips its once-a-second check while the note is set.
# ============================================
_radio_starting = False


def set_radio_starting(starting):
    global _radio_starting
    _radio_starting = starting


def is_radio_starting():
    return _radio_starting


def mark_radio_used():
    """Bluetooth uses the same radio chip, so system/bluetooth_link.py calls
    this before it starts. See battery_sense_compromised() above."""
    global _ever_active
    _ever_active = True


def _get_wlan():
    global _wlan
    if _wlan is None:
        _wlan = network.WLAN(network.STA_IF)
    return _wlan


def get_wlan():
    """WLAN handle for the networks/weather/sync screens. None if no WiFi hardware."""
    return _get_wlan() if HAS_WIFI else None


def enable():
    global _active, _ever_active
    if not HAS_WIFI:
        return False
    was_active = _active
    _ever_active = True    # first, so the background check leaves the chip alone
    set_radio_starting(True)
    try:
        _get_wlan().active(True)
    finally:
        set_radio_starting(False)
    _active      = True
    if not was_active:
        # cyw43 firmware needs a moment to fully come out of reset after
        # active(True) — issuing commands too soon (e.g. connect()) raises
        # OSError EPERM, seen in the logs as "core not in reset"/"HT not ready".
        import time
        time.sleep(0.5)
    return True


def disable():
    global _active
    if not HAS_WIFI:
        return
    wlan = _get_wlan()
    try:
        wlan.disconnect()
    except Exception:
        # cyw43 firmware can raise TypeError (not OSError) when disconnect()
        # is called on an interface that was never activated this session —
        # harmless to ignore, we're turning the radio off either way.
        pass
    wlan.active(False)
    _active = False


def is_connected():
    """True when the STA interface has an IP (i.e. wlan.isconnected())."""
    if not HAS_WIFI or _wlan is None:
        return False
    try:
        return _wlan.isconnected()
    except OSError:
        return False


def get_ssid():
    """SSID currently connected to, or '' if not connected."""
    if not is_connected():
        return ""
    try:
        return _wlan.config("essid")
    except OSError:
        return ""


def get_ip():
    """Current IP address string, or '--' if not connected."""
    if not is_connected():
        return "--"
    try:
        return _wlan.ifconfig()[0]
    except OSError:
        return "--"


def scan():
    """Return list of (ssid_str, rssi_int) sorted by signal strength.
    Enables the radio first (sets _ever_active=True).
    Filters out hidden/empty SSIDs and deduplicates."""
    if not HAS_WIFI:
        return []
    enable()
    wlan = _get_wlan()
    try:
        nets = wlan.scan()
    except OSError:
        return []
    nets.sort(key=lambda n: n[3], reverse=True)
    seen   = set()
    result = []
    for n in nets:
        ssid = n[0].decode("utf-8", "ignore") if isinstance(n[0], bytes) else str(n[0])
        if ssid and ssid not in seen:
            seen.add(ssid)
            result.append((ssid, n[3]))
    return result


def connect_start(ssid, password):
    """Begin connecting to ssid/password. Non-blocking: poll is_connected().
    Returns False if no WiFi hardware."""
    if not HAS_WIFI:
        return False
    enable()
    wlan = _get_wlan()
    try:
        wlan.disconnect()
    except Exception:
        pass
    import time
    time.sleep(0.3)
    try:
        wlan.connect(ssid, password)
    except OSError as e:
        print("wifi_state.connect_start: connect() failed:", e)
        return False
    return True
