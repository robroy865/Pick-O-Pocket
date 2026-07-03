# ui/wifi_menu.py
# WiFi menu for pic-o-pocket.
# Modelled on ui/settings_menu.py: list of items, RIGHT opens a submenu, LEFT goes back.
#
# On/Off    — shows current radio state; DOWN or RIGHT toggles it.
# Networks  — scan, connect, save credentials.
# Weather   — show cached weather; set location; refresh.
# Sync      — set UTC offset, sync clock via NTP.

import time
from system import settings, sound, idle, wifi_state
from system.config import MENU_INPUT_DELAY

_ITEMS = ["On/Off", "Networks", "Weather"]

# ------------------------------------
# Shared character-entry charset
# \x00 = OK sentinel (displayed as "OK", RIGHT to confirm)
# ------------------------------------
_CHARSET = "\x00 ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789!@#$%-_+=.,"
_CN = len(_CHARSET)


def _center(oled, text, y):
    oled.text(text, (128 - len(text) * 8) // 2, y, 1)


# ============================================================
# Generic text entry
# ============================================================

def _lbl(ch):
    return "OK" if ch == "\x00" else ch


def _draw_text_entry(oled, title, text, ci, mask):
    oled.fill(0)
    _center(oled, title[:16], 0)

    # Entered text (masked or plain), last 14 chars + cursor
    disp = ("*" * len(text)) if mask else text
    vis  = (disp[-14:] if len(disp) > 14 else disp) + "_"
    oled.text(vis, 0, 14, 1)

    # Char picker: prev [curr] next
    prev_lbl = _lbl(_CHARSET[(ci - 1) % _CN])
    curr_lbl = _lbl(_CHARSET[ci])
    next_lbl = _lbl(_CHARSET[(ci + 1) % _CN])
    row = prev_lbl + " [" + curr_lbl + "] " + next_lbl
    _center(oled, row, 28)

    oled.text("<del   ^v   add>", 0, 52, 1)
    oled.show()


def _enter_text(oled, buttons, title="TEXT", max_len=63, mask=False):
    """
    General text entry widget.
    UP/DOWN  — scroll charset (with auto-repeat).
    RIGHT    — append current char; RIGHT on [OK] confirms.
    LEFT     — delete last char; LEFT on empty = cancel (returns None).
    Returns entered string or None if cancelled.
    """
    from ui.menu import wait_for_release

    ci = 2   # start at 'A' (index 2: \x00=0, space=1, A=2)
    text = ""

    wait_for_release(buttons)
    _draw_text_entry(oled, title, text, ci, mask)

    up_held = down_held = 0
    last_left = last_right = False

    while True:
        up    = buttons.up()
        down  = buttons.down()
        left  = buttons.left()
        right = buttons.right()

        if idle.system_tick(oled, buttons):
            wait_for_release(buttons)
            _draw_text_entry(oled, title, text, ci, mask)
            up_held = down_held = 0
            last_left = last_right = False

        changed = False

        if up:
            up_held += 1
            if up_held == 1 or (up_held > 6 and up_held % 2 == 0):
                ci = (ci - 1) % _CN
                changed = True
        else:
            up_held = 0

        if down:
            down_held += 1
            if down_held == 1 or (down_held > 6 and down_held % 2 == 0):
                ci = (ci + 1) % _CN
                changed = True
        else:
            down_held = 0

        if changed:
            _draw_text_entry(oled, title, text, ci, mask)

        if right and not last_right:
            if _CHARSET[ci] == "\x00":   # OK sentinel
                return text if text else None
            elif len(text) < max_len:
                text += _CHARSET[ci]
                ci = 2   # reset to 'A' for next char
                _draw_text_entry(oled, title, text, ci, mask)

        if left and not last_left:
            if text:
                text = text[:-1]
                _draw_text_entry(oled, title, text, ci, mask)
            else:
                return None   # cancel on empty string

        last_left  = left
        last_right = right
        time.sleep(0.05)


# ============================================================
# On/Off
# ============================================================

def _draw_onoff(oled, status_line=None):
    oled.fill(0)
    _center(oled, "WIFI", 0)

    if not wifi_state.available():
        _center(oled, "Not available", 26)
    else:
        state = "ON" if wifi_state.is_active() else "OFF"
        _center(oled, "WiFi: " + state, 14)

        if wifi_state.is_active():
            if wifi_state.is_connected():
                _center(oled, "Connected", 28)
                _center(oled, wifi_state.get_ssid()[:16], 38)
            else:
                _center(oled, "NOT", 28)
                _center(oled, "Connected", 38)

        if status_line:
            _center(oled, status_line, 48)
        oled.text(">", 120, 56, 1)

    oled.text("<", 2, 56, 1)
    oled.show()


def _run_onoff(oled, buttons):
    from ui.menu import wait_for_release

    wait_for_release(buttons)
    idle.reset_timer()
    _draw_onoff(oled)

    last_left = last_right = False

    while True:
        left  = buttons.left()
        right = buttons.right()

        if idle.system_tick(oled, buttons):
            _draw_onoff(oled)

        if wifi_state.available() and (right and not last_right):
            if wifi_state.is_active():
                _draw_onoff(oled, "Turning off...")
                wifi_state.disable()
                settings.set("wifi_enabled", False)
                sound.tone_back()
                _draw_onoff(oled)
            else:
                _draw_onoff(oled, "Turning on...")
                wifi_state.enable()
                settings.set("wifi_enabled", True)
                sound.tone_select()
                _draw_onoff(oled)
                _offer_last_connection(oled, buttons)
                _draw_onoff(oled)
                wait_for_release(buttons)
                last_left = last_right = False

        if left and not last_left:
            wait_for_release(buttons)
            idle.reset_timer()
            return

        last_left  = left
        last_right = right
        time.sleep(MENU_INPUT_DELAY)


def _offer_last_connection(oled, buttons):
    """After enabling WiFi from the On/Off screen, offer to reconnect to
    the last network we successfully connected to. Does nothing if there's
    no last SSID, or its password is no longer saved."""
    from ui.menu import wait_for_release
    from system import wifi_networks

    last_ssid = settings.get("last_wifi_ssid")
    if not last_ssid:
        return
    password = wifi_networks.find(last_ssid)
    if password is None:
        return

    wait_for_release(buttons)
    oled.fill(0)
    _center(oled, "Use last", 10)
    _center(oled, "connection?", 22)
    _center(oled, last_ssid[:16], 36)
    oled.text("< no       yes >", 0, 54, 1)
    oled.show()

    while True:
        if buttons.right():
            wait_for_release(buttons)
            connected, cancelled = _animate_connect(oled, buttons, last_ssid, password)
            if not cancelled:
                ip = wifi_state.get_ip() if connected else ""
                _draw_connect_result(oled, connected, last_ssid, ip)
                sound.tone_select() if connected else sound.tone_back()
                while True:
                    if buttons.left() or buttons.right():
                        break
                    idle.system_tick(oled, buttons)
                    time.sleep(0.05)
                wait_for_release(buttons)
            return
        if buttons.left():
            wait_for_release(buttons)
            return
        idle.system_tick(oled, buttons)
        time.sleep(0.05)


# ============================================================
# Networks
# ============================================================

def _signal_str(rssi):
    if rssi >= -60: return "***"
    if rssi >= -75: return "** "
    return "*  "


def _draw_scanning(oled, dots):
    oled.fill(0)
    _center(oled, "NETWORKS", 0)
    _center(oled, "Scanning" + "." * (dots % 4), 26)
    oled.show()


def _draw_connecting(oled, ssid, dots):
    oled.fill(0)
    _center(oled, "Connecting" + "." * (dots % 4), 16)
    _center(oled, ssid[:16], 30)
    oled.text("< cancel", 0, 54, 1)
    oled.show()


def _draw_connect_result(oled, ok, ssid, ip=""):
    oled.fill(0)
    if ok:
        _center(oled, "Connected!", 10)
        _center(oled, ssid[:16], 24)
        _center(oled, ip[:16], 38)
    else:
        _center(oled, "Failed", 10)
        _center(oled, ssid[:16], 24)
        _center(oled, "Wrong password?", 38)
    oled.text(">", 120, 54, 1)
    oled.text("<", 2, 54, 1)
    oled.show()


def _draw_save_prompt(oled, ssid):
    oled.fill(0)
    _center(oled, "Save network?", 10)
    _center(oled, ssid[:16], 26)
    oled.text("< no       yes >", 0, 54, 1)
    oled.show()


def _animate_connect(oled, buttons, ssid, password, timeout_ms=15000):
    """Start connecting and animate while polling. Returns (connected, cancelled)."""
    from ui.menu import wait_for_release

    wifi_state.connect_start(ssid, password)
    start = time.ticks_ms()
    dots = 0
    connected = cancelled = False

    while True:
        if wifi_state.is_connected():
            connected = True
            break
        if time.ticks_diff(time.ticks_ms(), start) >= timeout_ms:
            break
        if buttons.left():
            cancelled = True
            break
        idle.system_tick(oled, buttons)
        _draw_connecting(oled, ssid, dots)
        dots += 1
        time.sleep(0.5)

    wait_for_release(buttons)
    if connected:
        settings.set("last_wifi_ssid", ssid)
    return connected, cancelled


def _run_networks(oled, buttons):
    from ui.menu import draw_list, move_selection, wait_for_release
    from system import wifi_networks

    wait_for_release(buttons)
    idle.reset_timer()

    if not wifi_state.available():
        oled.fill(0)
        _center(oled, "NETWORKS", 0)
        _center(oled, "Not available", 28)
        oled.text("<", 2, 54, 1)
        oled.show()
        while not buttons.left():
            idle.system_tick(oled, buttons)
            time.sleep(0.05)
        wait_for_release(buttons)
        return

    # ---- Scan ----
    dots = 0
    _draw_scanning(oled, dots)

    nets = wifi_state.scan()   # enables radio, returns [(ssid, rssi)]

    if not nets:
        oled.fill(0)
        _center(oled, "NETWORKS", 0)
        _center(oled, "None found", 26)
        oled.text("<", 2, 54, 1)
        oled.show()
        while not buttons.left():
            idle.system_tick(oled, buttons)
            time.sleep(0.05)
        wait_for_release(buttons)
        return

    # Format for draw_list: "ssid....   ***"
    net_labels = []
    for ssid, rssi in nets:
        short = (ssid[:10] + "  " + _signal_str(rssi))[:14]
        net_labels.append(short)

    selected  = 0
    top_index = 0
    draw_list(oled, "NETWORKS", net_labels, selected, top_index)

    last_up = last_down = last_left = last_right = False

    while True:
        up    = buttons.up()
        down  = buttons.down()
        left  = buttons.left()
        right = buttons.right()

        if idle.system_tick(oled, buttons):
            draw_list(oled, "NETWORKS", net_labels, selected, top_index)

        if up and not last_up:
            selected, top_index = move_selection(selected, top_index, -1, len(nets))
            draw_list(oled, "NETWORKS", net_labels, selected, top_index)

        if down and not last_down:
            selected, top_index = move_selection(selected, top_index, 1, len(nets))
            draw_list(oled, "NETWORKS", net_labels, selected, top_index)

        if left and not last_left:
            wait_for_release(buttons)
            idle.reset_timer()
            return

        if right and not last_right:
            wait_for_release(buttons)
            ssid = nets[selected][0]

            # Check for saved password
            saved_pw = wifi_networks.find(ssid)
            password = None

            if saved_pw is not None:
                # Offer to use saved password
                oled.fill(0)
                _center(oled, ssid[:16], 8)
                _center(oled, "Use saved pass?", 24)
                oled.text("< no       yes >", 0, 54, 1)
                oled.show()
                wait_for_release(buttons)
                while True:
                    if buttons.right():
                        password = saved_pw
                        break
                    if buttons.left():
                        break   # fall through to password entry
                    idle.system_tick(oled, buttons)
                    time.sleep(0.05)
                wait_for_release(buttons)

            if password is None:
                password = _enter_text(oled, buttons, "PASSWORD", max_len=63, mask=True)

            if password is None:
                # Cancelled
                draw_list(oled, "NETWORKS", net_labels, selected, top_index)
                last_up = last_down = last_left = last_right = False
                continue

            # ---- Connect with animation ----
            connected, cancelled = _animate_connect(oled, buttons, ssid, password)

            if not cancelled:
                ip = wifi_state.get_ip() if connected else ""
                _draw_connect_result(oled, connected, ssid, ip)
                sound.tone_select() if connected else sound.tone_back()

                # Wait for user to dismiss
                while True:
                    if buttons.left() or buttons.right():
                        break
                    idle.system_tick(oled, buttons)
                    time.sleep(0.05)

                if connected and saved_pw != password:
                    # Offer to save (only if this is a new or changed password)
                    wait_for_release(buttons)
                    _draw_save_prompt(oled, ssid)
                    while True:
                        if buttons.right():
                            wifi_networks.save(ssid, password)
                            sound.tone_select()
                            break
                        if buttons.left():
                            break
                        idle.system_tick(oled, buttons)
                        time.sleep(0.05)

            wait_for_release(buttons)
            idle.reset_timer()
            draw_list(oled, "NETWORKS", net_labels, selected, top_index)

        last_up    = up
        last_down  = down
        last_left  = left
        last_right = right
        time.sleep(MENU_INPUT_DELAY)


# ============================================================
# Weather
# ============================================================

def _draw_weather_ok(oled, cache):
    """Full weather display — city name is the title."""
    oled.fill(0)

    city_line = (cache.get("city") or "WEATHER")[:16]
    _center(oled, city_line, 0)

    temp_line = str(cache["temp"]) + "C  " + cache["desc"][:9]
    _center(oled, temp_line[:16], 14)

    wind_line = "Wind: " + str(int(cache["wind"])) + " km/h"
    _center(oled, wind_line, 26)

    ts = cache.get("ts", "")
    if ts:
        _center(oled, "At: " + ts, 38)

    # < back | Cv = down to change city | R> = right to refresh
    oled.text("<", 2, 54, 1)
    oled.text("Cv", 56, 54, 1)
    oled.text("R>", 112, 54, 1)
    oled.show()


def _draw_weather_empty(oled, city_set):
    oled.fill(0)
    _center(oled, "WEATHER", 0)
    if city_set:
        _center(oled, "No data yet", 20)
        _center(oled, "Connect WiFi", 32)
        _center(oled, "then press >", 42)
    else:
        _center(oled, "Set location", 20)
        _center(oled, "> to enter city", 32)
    oled.text("<", 2, 54, 1)
    oled.text(">", 120, 54, 1)
    oled.show()


def _run_weather(oled, buttons):
    from ui.menu import wait_for_release
    from system import weather, network_time

    wait_for_release(buttons)
    idle.reset_timer()

    if not wifi_state.available():
        oled.fill(0)
        _center(oled, "WEATHER", 0)
        _center(oled, "Not available", 28)
        oled.text("<", 2, 54, 1)
        oled.show()
        while not buttons.left():
            idle.system_tick(oled, buttons)
            time.sleep(0.05)
        wait_for_release(buttons)
        idle.reset_timer()
        return

    def _redraw():
        cache    = weather.load_cache()
        city_set = bool(settings.get("weather_city"))
        if cache:
            _draw_weather_ok(oled, cache)
        else:
            _draw_weather_empty(oled, city_set)

    _redraw()

    last_left = last_right = last_down = False

    while True:
        left  = buttons.left()
        right = buttons.right()
        down  = buttons.down()

        if idle.system_tick(oled, buttons):
            _redraw()

        if left and not last_left:
            wait_for_release(buttons)
            idle.reset_timer()
            return

        if down and not last_down and not right:
            # Only offer city change when we have cached data to display
            if weather.load_cache():
                wait_for_release(buttons)
                oled.fill(0)
                _center(oled, "Change city?", 20)
                oled.text("< no       yes >", 0, 54, 1)
                oled.show()
                while True:
                    if buttons.right():
                        wait_for_release(buttons)
                        _run_weather_location(oled, buttons)
                        break
                    if buttons.left():
                        wait_for_release(buttons)
                        break
                    idle.system_tick(oled, buttons)
                    time.sleep(0.05)
                _redraw()

        if right and not last_right and not down:
            wait_for_release(buttons)

            city_set = bool(settings.get("weather_city"))

            if not city_set:
                # No location yet — enter city name
                _run_weather_location(oled, buttons)
                _redraw()
            elif not wifi_state.is_connected():
                oled.fill(0)
                _center(oled, "WEATHER", 0)
                _center(oled, "Not connected", 26)
                _center(oled, "Enable WiFi first", 40)
                oled.show()
                time.sleep(2)
                _redraw()
            else:
                # Refresh weather
                oled.fill(0)
                _center(oled, "WEATHER", 0)
                _center(oled, "Fetching...", 26)
                oled.show()

                lat  = settings.get("weather_lat")
                lon  = settings.get("weather_lon")
                city = settings.get("weather_city")
                ts   = network_time.get_time_str()

                data = weather.fetch(lat, lon, city=city, ts_str=ts)

                if data:
                    sound.tone_select()
                else:
                    oled.fill(0)
                    _center(oled, "Fetch failed", 26)
                    oled.show()
                    sound.tone_back()
                    time.sleep(2)

                _redraw()

        last_left  = left
        last_right = right
        last_down  = down
        time.sleep(MENU_INPUT_DELAY)


def _run_weather_location(oled, buttons):
    """City name entry → geocode → confirm → save lat/lon to settings."""
    from ui.menu import wait_for_release
    from system import weather

    city_name = _enter_text(oled, buttons, "CITY NAME", max_len=32, mask=False)
    if not city_name:
        return

    oled.fill(0)
    _center(oled, "Looking up...", 26)
    oled.show()

    if not wifi_state.is_connected():
        oled.fill(0)
        _center(oled, "Not connected", 20)
        _center(oled, "Connect first", 34)
        oled.show()
        time.sleep(2)
        return

    result = weather.geocode(city_name)

    if result is None:
        oled.fill(0)
        _center(oled, "Not found", 20)
        _center(oled, city_name[:16], 34)
        oled.show()
        time.sleep(2)
        return

    lat, lon, label = result

    oled.fill(0)
    _center(oled, "Found:", 6)
    _center(oled, label[:16], 18)
    oled.text("< no       yes >", 0, 54, 1)
    oled.show()

    wait_for_release(buttons)
    while True:
        if buttons.right():
            settings.set("weather_lat",  lat)
            settings.set("weather_lon",  lon)
            settings.set("weather_city", label)
            sound.tone_select()
            break
        if buttons.left():
            break
        idle.system_tick(oled, buttons)
        time.sleep(0.05)

    wait_for_release(buttons)


# ============================================================
# Main WiFi list
# ============================================================

def run(oled, buttons):
    from ui.menu import draw_list, move_selection, wait_for_release

    selected  = 0
    top_index = 0

    wait_for_release(buttons)
    idle.reset_timer()
    draw_list(oled, "WIFI", _ITEMS, selected, top_index)

    last_up = last_down = last_left = last_right = False

    while True:
        up    = buttons.up()
        down  = buttons.down()
        left  = buttons.left()
        right = buttons.right()

        if idle.system_tick(oled, buttons):
            draw_list(oled, "WIFI", _ITEMS, selected, top_index)

        if up and not last_up:
            selected, top_index = move_selection(selected, top_index, -1, len(_ITEMS))
            draw_list(oled, "WIFI", _ITEMS, selected, top_index)

        if down and not last_down:
            selected, top_index = move_selection(selected, top_index, 1, len(_ITEMS))
            draw_list(oled, "WIFI", _ITEMS, selected, top_index)

        if left and not last_left:
            wait_for_release(buttons)
            idle.reset_timer()
            return

        if right and not last_right:
            wait_for_release(buttons)

            item = _ITEMS[selected]
            if item == "On/Off":
                _run_onoff(oled, buttons)
            elif item == "Networks":
                _run_networks(oled, buttons)
            elif item == "Weather":
                _run_weather(oled, buttons)

            wait_for_release(buttons)
            idle.reset_timer()
            draw_list(oled, "WIFI", _ITEMS, selected, top_index)

        last_up    = up
        last_down  = down
        last_left  = left
        last_right = right

        time.sleep(MENU_INPUT_DELAY)
