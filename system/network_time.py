# system/network_time.py
# NTP time sync for pic-o-pocket.
# Requires WiFi to be connected (call wifi_state.is_connected() first).
# Note: machine.RTC() has no battery backup on Pico W/2W — time is lost
# on every power-off. That's why auto-sync at boot is the intended flow.

try:
    import socket
    HAS_SOCKET = True
except ImportError:
    HAS_SOCKET = False
import struct
import time
import machine

_NTP_HOST  = "pool.ntp.org"
_NTP_PORT  = 123
_NTP_DELTA = 2208988800   # seconds from 1900-01-01 to 1970-01-01


def sync(utc_offset_hours=0):
    """Query pool.ntp.org and set the RTC. Returns True on success."""
    if not HAS_SOCKET:
        return False
    try:
        addr = socket.getaddrinfo(_NTP_HOST, _NTP_PORT)[0][-1]
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.settimeout(5)
        pkt = bytearray(48)
        pkt[0] = 0x1B   # LI=0, VN=3, Mode=3 (client)
        s.sendto(pkt, addr)
        pkt = s.recv(48)
        s.close()

        secs  = struct.unpack("!I", pkt[40:44])[0] - _NTP_DELTA
        secs += int(utc_offset_hours * 3600)
        t     = time.gmtime(secs)
        # RTC.datetime: (year, month, day, weekday, hour, min, sec, subsec)
        machine.RTC().datetime((t[0], t[1], t[2], t[6], t[3], t[4], t[5], 0))
        return True
    except Exception as e:
        print("NTP sync failed:", e)
        return False


def get_time_str():
    """Return 'HH:MM' from the RTC, or '--:--' if never synced."""
    t = machine.RTC().datetime()
    if t[0] < 2024:
        return "--:--"
    return "{:02d}:{:02d}".format(t[4], t[5])


def get_date_str():
    """Return 'DD/MM/YY' from the RTC, or '-- / --' if never synced."""
    t = machine.RTC().datetime()
    if t[0] < 2024:
        return "--/--/--"
    return "{:02d}/{:02d}/{:02d}".format(t[2], t[1], t[0] % 100)
