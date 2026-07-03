# ui/clock_menu.py
# Clock menu for pic-o-pocket.
# Items: Clock display, Alarm, Timer, Stopwatch, Sync (NTP).
#
# Alarm and Timer ring screens (run_alarm_ring / run_timer_ring) are called
# from system/idle.py's system_tick() so they pull focus from anywhere —
# any menu or game loop that calls system_tick() will be interrupted.

import time
import math
import machine
from system import settings, sound, idle, wifi_state, bigdigits, alarm, countdown
from system.config import MENU_INPUT_DELAY

_ITEMS = ["Clock", "Analog", "Alarm", "Timer", "Stopwatch", "Sync"]

_DAYS   = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
_MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
           "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def _center(oled, text, y):
    oled.text(text, (128 - len(text) * 8) // 2, y, 1)


def _rtc_now():
    return machine.RTC().datetime()   # (year, month, day, weekday, hour, min, sec, subsec)


# Up/down read inverted for this menu only — physical up/down felt backwards
# on the Clock submenu specifically. Scoped to this file so games and every
# other menu (which use buttons.up()/buttons.down() directly) are untouched.
def _up(buttons):
    return buttons.down()


def _down(buttons):
    return buttons.up()


# ============================================================
# Clock display
# ============================================================

def _draw_clock(oled):
    oled.fill(0)
    t = _rtc_now()

    if t[0] < 2024:
        _center(oled, "--:--", 12)
        oled.text("< Not synced", 0, 54, 1)
    else:
        time_str = "{:02d}:{:02d}".format(t[4], t[5])
        w = bigdigits.width(time_str)
        bigdigits.draw(oled, time_str, (128 - w) // 2, 6)

        date_line = ("< " + _DAYS[t[3] % 7] + " " + str(t[2]) + " " +
                      _MONTHS[t[1] - 1] + " '" + "{:02d}".format(t[0] % 100))
        oled.text(date_line, 0, 54, 1)

    oled.show()


def _run_clock(oled, buttons):
    from ui.menu import wait_for_release

    wait_for_release(buttons)
    idle.reset_timer()
    _draw_clock(oled)

    last_update = time.ticks_ms()

    while True:
        if idle.system_tick(oled, buttons):
            _draw_clock(oled)
            last_update = time.ticks_ms()

        if buttons.left():
            wait_for_release(buttons)
            idle.reset_timer()
            return

        if time.ticks_diff(time.ticks_ms(), last_update) >= 1000:
            _draw_clock(oled)
            last_update = time.ticks_ms()

        time.sleep(0.05)


# ============================================================
# Analog clock
# ============================================================

def _draw_circle(oled, cx, cy, r):
    x, y, err = r, 0, 0
    while x >= y:
        oled.pixel(cx + x, cy + y, 1); oled.pixel(cx - x, cy + y, 1)
        oled.pixel(cx + x, cy - y, 1); oled.pixel(cx - x, cy - y, 1)
        oled.pixel(cx + y, cy + x, 1); oled.pixel(cx - y, cy + x, 1)
        oled.pixel(cx + y, cy - x, 1); oled.pixel(cx - y, cy - x, 1)
        y += 1
        err += 1 + 2 * y
        if 2 * (err - x) + 1 > 0:
            x -= 1
            err += 1 - 2 * x


def _draw_ticks(oled, cx, cy, r):
    for i in range(12):
        angle = i * (2 * math.pi / 12)
        s, c = math.sin(angle), math.cos(angle)
        x_out, y_out = cx + r * s,       cy - r * c
        x_in,  y_in  = cx + (r - 4) * s, cy - (r - 4) * c
        oled.line(int(x_in), int(y_in), int(x_out), int(y_out), 1)


def _draw_analog(oled):
    oled.fill(0)
    cx, cy, r = 64, 27, 26

    _draw_circle(oled, cx, cy, r)
    _draw_ticks(oled, cx, cy, r)

    t = _rtc_now()
    if t[0] < 2024:
        oled.text("< Not synced", 0, 56, 1)
        oled.show()
        return

    hour, minute, second = t[4], t[5], t[6]

    hour_angle = ((hour % 12) + minute / 60) * (2 * math.pi / 12)
    min_angle  = (minute + second / 60) * (2 * math.pi / 60)
    sec_angle  = second * (2 * math.pi / 60)

    def _hand(angle, length):
        x = cx + length * math.sin(angle)
        y = cy - length * math.cos(angle)
        oled.line(cx, cy, int(x), int(y), 1)

    _hand(hour_angle, r * 0.5)
    _hand(min_angle,  r * 0.75)
    _hand(sec_angle,  r * 0.85)

    oled.text("<", 2, 56, 1)
    oled.show()


def _run_analog(oled, buttons):
    from ui.menu import wait_for_release

    wait_for_release(buttons)
    idle.reset_timer()
    _draw_analog(oled)

    last_update = time.ticks_ms()

    while True:
        if idle.system_tick(oled, buttons):
            _draw_analog(oled)
            last_update = time.ticks_ms()

        if buttons.left():
            wait_for_release(buttons)
            idle.reset_timer()
            return

        if time.ticks_diff(time.ticks_ms(), last_update) >= 1000:
            _draw_analog(oled)
            last_update = time.ticks_ms()

        time.sleep(0.05)


# ============================================================
# Shared ring/flash screen — used by both Alarm and Timer
# ============================================================

def _draw_ring(oled, label, flash_on, text):
    oled.fill(0)
    if flash_on:
        _center(oled, label, 4)
        if text:
            w = bigdigits.width(text)
            bigdigits.draw(oled, text, (128 - w) // 2, 22)
        oled.text("         stop>", 0, 56, 1)
    oled.show()


def _run_ring(oled, buttons, label, jingle, ask_repeat, get_text):
    from ui.menu import wait_for_release

    orig_vol = settings.get("volume")
    sound.set_volume(max(orig_vol, 20))

    wait_for_release(buttons)

    phase_start  = time.ticks_ms()
    ringing      = True
    last_flash   = time.ticks_ms()
    flash_on     = True
    last_note_at = 0
    jingle_ms    = sum(d for _, d in jingle) + 400

    _draw_ring(oled, label, flash_on, get_text())

    while True:
        sound.update()
        now = time.ticks_ms()

        if time.ticks_diff(now, phase_start) >= 60000:
            phase_start = now
            ringing = not ringing
            sound.stop()

        if ringing and time.ticks_diff(now, last_note_at) >= jingle_ms:
            sound.play_jing(jingle)
            last_note_at = now

        if time.ticks_diff(now, last_flash) >= 500:
            flash_on   = not flash_on
            last_flash = now
            _draw_ring(oled, label, flash_on, get_text())

        # Accept up/down as well as right — if this fires while a portrait
        # game has remapped the buttons, "right" may not be the physical
        # button the user expects. Covering up/down too means some
        # combination of buttons always stops it, without the user ever
        # needing to know about the remap.
        if buttons.right() or _up(buttons) or _down(buttons):
            break

        time.sleep(0.05)

    sound.stop()
    sound.set_volume(orig_vol)
    wait_for_release(buttons)

    if ask_repeat:
        oled.fill(0)
        _center(oled, "Repeat tomorrow?", 20)
        oled.text("< no       yes >", 0, 54, 1)
        oled.show()
        while True:
            if buttons.right() or _up(buttons):
                wait_for_release(buttons)
                break
            if buttons.left() or _down(buttons):
                settings.set("alarm_enabled", False)
                wait_for_release(buttons)
                break
            time.sleep(0.05)


def _live_time_str():
    t = _rtc_now()
    return "{:02d}:{:02d}".format(t[4], t[5]) if t[0] >= 2024 else ""


def run_alarm_ring(oled, buttons):
    _run_ring(oled, buttons, "ALARM", sound.ALARM, ask_repeat=True, get_text=_live_time_str)


def run_timer_ring(oled, buttons):
    h, m, s = countdown.get_set_duration()
    text = "{:02d}:{:02d}:{:02d}".format(h, m, s) if h else "{:02d}:{:02d}".format(m, s)
    countdown.stop()
    _run_ring(oled, buttons, "TIMER", sound.TIMER, ask_repeat=False, get_text=lambda: text)


# ============================================================
# Alarm setup
# ============================================================

def _draw_alarm(oled, cursor, editing, time_field, enabled, hour, minute):
    oled.fill(0)
    _center(oled, "ALARM", 0)

    row0 = "Alarm: " + ("ON" if enabled else "OFF")

    hh = "{:02d}".format(hour)
    mm = "{:02d}".format(minute)
    if editing and cursor == 1:
        if time_field == 0:
            hh = "[" + hh + "]"
        else:
            mm = "[" + mm + "]"
    row1 = hh + ":" + mm

    rows = [row0, row1]
    ys   = [20, 36]

    for i, (row, y) in enumerate(zip(rows, ys)):
        if i == cursor and editing:
            oled.fill_rect(0, y - 1, 128, 10, 1)
            oled.text(row, 12, y, 0)
        else:
            if i == cursor:
                oled.text("-", 2, y, 1)
            oled.text(row, 12, y, 1)

    oled.text("<", 2, 56, 1)
    if editing:
        oled.text("^v", 110, 56, 1)
    oled.show()


def _run_alarm(oled, buttons):
    from ui.menu import wait_for_release

    enabled = bool(settings.get("alarm_enabled"))
    hour    = int(settings.get("alarm_hour"))
    minute  = int(settings.get("alarm_minute"))

    cursor     = 0
    editing    = False
    time_field = 0   # 0=hour, 1=minute — only relevant when cursor==1

    wait_for_release(buttons)
    idle.reset_timer()
    _draw_alarm(oled, cursor, editing, time_field, enabled, hour, minute)

    last_left = last_right = False
    up_hold = down_hold = 0
    _HOLD = 4

    while True:
        up    = buttons.up()
        down  = buttons.down()
        left  = buttons.left()
        right = buttons.right()

        if idle.system_tick(oled, buttons):
            _draw_alarm(oled, cursor, editing, time_field, enabled, hour, minute)

        up_hold   = up_hold + 1 if up else 0
        down_hold = down_hold + 1 if down else 0

        trigger_up   = up_hold == 1 or (editing and cursor == 1 and up_hold > _HOLD)
        trigger_down = down_hold == 1 or (editing and cursor == 1 and down_hold > _HOLD)

        if trigger_up:
            if editing:
                if cursor == 0:
                    enabled = not enabled
                elif time_field == 0:
                    hour = (hour + 1) % 24
                else:
                    minute = (minute + 1) % 60
            else:
                cursor = (cursor - 1) % 2
            _draw_alarm(oled, cursor, editing, time_field, enabled, hour, minute)

        if trigger_down:
            if editing:
                if cursor == 0:
                    enabled = not enabled
                elif time_field == 0:
                    hour = (hour - 1) % 24
                else:
                    minute = (minute - 1) % 60
            else:
                cursor = (cursor + 1) % 2
            _draw_alarm(oled, cursor, editing, time_field, enabled, hour, minute)

        if right and not last_right:
            if not editing:
                editing    = True
                time_field = 0
            elif cursor == 1:
                time_field = 1 - time_field
            _draw_alarm(oled, cursor, editing, time_field, enabled, hour, minute)

        if left and not last_left:
            if editing:
                editing = False
                _draw_alarm(oled, cursor, editing, time_field, enabled, hour, minute)
            else:
                settings.set("alarm_enabled", enabled)
                settings.set("alarm_hour", hour)
                settings.set("alarm_minute", minute)
                wait_for_release(buttons)
                idle.reset_timer()
                return

        last_left  = left
        last_right = right
        time.sleep(MENU_INPUT_DELAY)


# ============================================================
# Timer (countdown)
# ============================================================

def _draw_timer(oled, cursor, editing, time_field, running, hour, minute, second):
    oled.fill(0)
    _center(oled, "TIMER", 0)

    if running:
        rem = countdown.remaining_seconds()
        h = rem // 3600
        m = (rem % 3600) // 60
        s = rem % 60
        row0 = "{:02d}:{:02d}:{:02d}".format(h, m, s)
    else:
        hh = "{:02d}".format(hour)
        mm = "{:02d}".format(minute)
        ss = "{:02d}".format(second)
        if editing and cursor == 0:
            if time_field == 0:
                hh = "[" + hh + "]"
            elif time_field == 1:
                mm = "[" + mm + "]"
            else:
                ss = "[" + ss + "]"
        row0 = hh + ":" + mm + ":" + ss

    row1 = "Stop" if running else "Start"

    rows = [row0, row1]
    ys   = [20, 36]

    for i, (row, y) in enumerate(zip(rows, ys)):
        if i == cursor and editing and not running:
            oled.fill_rect(0, y - 1, 128, 10, 1)
            oled.text(row, 12, y, 0)
        else:
            if i == cursor and not running:
                oled.text("-", 2, y, 1)
            oled.text(row, 12, y, 1)

    oled.text("<", 2, 56, 1)
    if editing and not running:
        oled.text("^v", 110, 56, 1)
    oled.show()


def _run_timer(oled, buttons):
    from ui.menu import wait_for_release

    hour = minute = second = 0
    cursor     = 0
    editing    = False
    time_field = 0

    wait_for_release(buttons)
    idle.reset_timer()

    running = countdown.is_running()
    _draw_timer(oled, cursor, editing, time_field, running, hour, minute, second)

    last_left = last_right = False
    up_hold = down_hold = 0
    _HOLD = 4
    last_disp_update = time.ticks_ms()

    while True:
        up    = buttons.up()
        down  = buttons.down()
        left  = buttons.left()
        right = buttons.right()

        running = countdown.is_running()

        if idle.system_tick(oled, buttons):
            _draw_timer(oled, cursor, editing, time_field, running, hour, minute, second)
            last_disp_update = time.ticks_ms()

        if running and time.ticks_diff(time.ticks_ms(), last_disp_update) >= 1000:
            _draw_timer(oled, cursor, editing, time_field, running, hour, minute, second)
            last_disp_update = time.ticks_ms()

        up_hold   = up_hold + 1 if up else 0
        down_hold = down_hold + 1 if down else 0

        if not running:
            trigger_up   = up_hold == 1 or (editing and up_hold > _HOLD)
            trigger_down = down_hold == 1 or (editing and down_hold > _HOLD)

            if trigger_up:
                if editing and cursor == 0:
                    if time_field == 0:
                        hour = (hour + 1) % 24
                    elif time_field == 1:
                        minute = (minute + 1) % 60
                    else:
                        second = (second + 1) % 60
                elif not editing:
                    cursor = (cursor - 1) % 2
                _draw_timer(oled, cursor, editing, time_field, running, hour, minute, second)

            if trigger_down:
                if editing and cursor == 0:
                    if time_field == 0:
                        hour = (hour - 1) % 24
                    elif time_field == 1:
                        minute = (minute - 1) % 60
                    else:
                        second = (second - 1) % 60
                elif not editing:
                    cursor = (cursor + 1) % 2
                _draw_timer(oled, cursor, editing, time_field, running, hour, minute, second)

        if right and not last_right:
            if running:
                countdown.stop()
                running = False
                _draw_timer(oled, cursor, editing, time_field, running, hour, minute, second)
            elif cursor == 1:
                if hour or minute or second:
                    countdown.start(hour, minute, second)
                    running = True
                    editing = False
                    _draw_timer(oled, cursor, editing, time_field, running, hour, minute, second)
            elif cursor == 0:
                if not editing:
                    editing    = True
                    time_field = 0
                else:
                    time_field = (time_field + 1) % 3
                _draw_timer(oled, cursor, editing, time_field, running, hour, minute, second)

        if left and not last_left:
            if editing and not running:
                editing = False
                _draw_timer(oled, cursor, editing, time_field, running, hour, minute, second)
            else:
                wait_for_release(buttons)
                idle.reset_timer()
                return

        last_left  = left
        last_right = right
        time.sleep(MENU_INPUT_DELAY)


# ============================================================
# Stopwatch
# ============================================================

def _draw_stopwatch(oled, elapsed_ms, running, cursor):
    oled.fill(0)
    _center(oled, "STOPWATCH", 0)

    total_s = elapsed_ms // 1000
    ms = elapsed_ms % 1000
    h = total_s // 3600
    m = (total_s % 3600) // 60
    s = total_s % 60
    _center(oled, "{:02d}:{:02d}:{:02d}.{:03d}".format(h, m, s, ms), 20)

    items = ["Stop" if running else "Start", "Clear"]
    ys = [36, 46]
    for i, (label, y) in enumerate(zip(items, ys)):
        marker = "-" if i == cursor else " "
        oled.text(marker + " " + label, 12, y, 1)

    oled.text("<", 2, 56, 1)
    oled.show()


def _run_stopwatch(oled, buttons):
    from ui.menu import wait_for_release

    elapsed_base = 0
    start_tick   = 0
    running      = False
    cursor       = 0

    def _current_elapsed():
        if running:
            return elapsed_base + time.ticks_diff(time.ticks_ms(), start_tick)
        return elapsed_base

    wait_for_release(buttons)
    idle.reset_timer()
    _draw_stopwatch(oled, _current_elapsed(), running, cursor)

    last_up = last_down = last_left = last_right = False
    last_redraw = time.ticks_ms()

    while True:
        up    = buttons.up()
        down  = buttons.down()
        left  = buttons.left()
        right = buttons.right()

        if idle.system_tick(oled, buttons):
            _draw_stopwatch(oled, _current_elapsed(), running, cursor)

        if running and time.ticks_diff(time.ticks_ms(), last_redraw) >= 50:
            _draw_stopwatch(oled, _current_elapsed(), running, cursor)
            last_redraw = time.ticks_ms()

        if (up and not last_up) or (down and not last_down):
            cursor = 1 - cursor
            _draw_stopwatch(oled, _current_elapsed(), running, cursor)

        if right and not last_right:
            if cursor == 0:
                if running:
                    elapsed_base = _current_elapsed()
                    running = False
                else:
                    start_tick = time.ticks_ms()
                    running = True
            elif not running:
                elapsed_base = 0
            _draw_stopwatch(oled, _current_elapsed(), running, cursor)

        if left and not last_left:
            wait_for_release(buttons)
            idle.reset_timer()
            return

        last_up    = up
        last_down  = down
        last_left  = left
        last_right = right
        time.sleep(0.03 if running else MENU_INPUT_DELAY)


# ============================================================
# Sync (NTP)
# ============================================================

def _draw_sync(oled, utc_offset, time_str, status=None):
    oled.fill(0)
    _center(oled, "SYNC CLOCK", 0)

    sign = "+" if utc_offset >= 0 else ""
    _center(oled, "UTC " + sign + str(utc_offset), 14)
    _center(oled, "^v offset", 24)
    _center(oled, "Clock: " + time_str, 38)

    if status:
        _center(oled, status, 50)
    else:
        oled.text("<          sync>", 0, 54, 1)

    oled.show()


def _run_sync(oled, buttons):
    from ui.menu import wait_for_release
    from system import network_time

    wait_for_release(buttons)
    idle.reset_timer()

    if not wifi_state.available():
        oled.fill(0)
        _center(oled, "SYNC CLOCK", 0)
        _center(oled, "Not available", 28)
        oled.text("<", 2, 54, 1)
        oled.show()
        while not buttons.left():
            idle.system_tick(oled, buttons)
            time.sleep(0.05)
        wait_for_release(buttons)
        idle.reset_timer()
        return

    utc_offset = int(settings.get("utc_offset"))

    last_up = last_down = last_left = last_right = False

    _draw_sync(oled, utc_offset, network_time.get_time_str())

    while True:
        up    = buttons.up()
        down  = buttons.down()
        left  = buttons.left()
        right = buttons.right()

        if idle.system_tick(oled, buttons):
            _draw_sync(oled, utc_offset, network_time.get_time_str())

        if up and not last_up:
            utc_offset = min(14, utc_offset + 1)
            settings.set("utc_offset", utc_offset)
            _draw_sync(oled, utc_offset, network_time.get_time_str())

        if down and not last_down:
            utc_offset = max(-12, utc_offset - 1)
            settings.set("utc_offset", utc_offset)
            _draw_sync(oled, utc_offset, network_time.get_time_str())

        if left and not last_left:
            wait_for_release(buttons)
            idle.reset_timer()
            return

        if right and not last_right:
            wait_for_release(buttons)
            if not wifi_state.is_connected():
                _draw_sync(oled, utc_offset, network_time.get_time_str(), "Not connected")
                time.sleep(2)
                _draw_sync(oled, utc_offset, network_time.get_time_str())
            else:
                _draw_sync(oled, utc_offset, network_time.get_time_str(), "Syncing...")
                ok = network_time.sync(utc_offset)
                status = "Synced!" if ok else "Sync failed"
                sound.play_blocking(sound.Time_sync) if ok else sound.tone_back()
                _draw_sync(oled, utc_offset, network_time.get_time_str(), status)
                time.sleep(2)
                _draw_sync(oled, utc_offset, network_time.get_time_str())

        last_up    = up
        last_down  = down
        last_left  = left
        last_right = right
        time.sleep(MENU_INPUT_DELAY)


# ============================================================
# Main clock list
# ============================================================

def run(oled, buttons):
    from ui.menu import draw_list, move_selection, wait_for_release

    selected  = 0
    top_index = 0

    wait_for_release(buttons)
    idle.reset_timer()
    draw_list(oled, "CLOCK", _ITEMS, selected, top_index)

    last_up = last_down = last_left = last_right = False

    while True:
        up    = buttons.up()
        down  = buttons.down()
        left  = buttons.left()
        right = buttons.right()

        if idle.system_tick(oled, buttons):
            draw_list(oled, "CLOCK", _ITEMS, selected, top_index)

        if up and not last_up:
            selected, top_index = move_selection(selected, top_index, -1, len(_ITEMS))
            draw_list(oled, "CLOCK", _ITEMS, selected, top_index)

        if down and not last_down:
            selected, top_index = move_selection(selected, top_index, 1, len(_ITEMS))
            draw_list(oled, "CLOCK", _ITEMS, selected, top_index)

        if left and not last_left:
            wait_for_release(buttons)
            idle.reset_timer()
            return

        if right and not last_right:
            wait_for_release(buttons)

            item = _ITEMS[selected]
            if item == "Clock":
                _run_clock(oled, buttons)
            elif item == "Analog":
                _run_analog(oled, buttons)
            elif item == "Alarm":
                _run_alarm(oled, buttons)
            elif item == "Timer":
                _run_timer(oled, buttons)
            elif item == "Stopwatch":
                _run_stopwatch(oled, buttons)
            elif item == "Sync":
                _run_sync(oled, buttons)

            wait_for_release(buttons)
            idle.reset_timer()
            draw_list(oled, "CLOCK", _ITEMS, selected, top_index)

        last_up    = up
        last_down  = down
        last_left  = left
        last_right = right
        time.sleep(MENU_INPUT_DELAY)
