# ui/settings_menu.py
# Settings menu for pic-o-pocket.
# Modelled on open_status_menu: list of items, RIGHT opens a submenu, LEFT goes back.
#
# Volume submenu  — UP/DOWN adjust in steps of 5; LEFT saves + exits.
# Idle submenu    — two rows (Screensaver, Sleep); UP/DOWN select row; RIGHT enters
#                   edit mode (row highlighted); UP/DOWN cycle value; LEFT exits
#                   edit mode back to row selection; LEFT in row-selection saves + exits.
# Factory Reset   — RIGHT confirms, LEFT cancels.

import time
import machine
from system import settings, sound, idle
from system.config import MENU_INPUT_DELAY

_TIMEOUT_OPTIONS = [5000, 30000, 60000, 120000, 300000, 600000, 0]
_TIMEOUT_LABELS  = ["5s", "30s", "1min", "2min", "5min", "10min", "Never"]

_ITEMS = ["Volume", "Timeout", "Temp Guard", "Thermosensor", "Boot", "About", "Factory Reset"]


def _center(oled, text, y):
    oled.text(text, (128 - len(text) * 8) // 2, y, 1)


def _find(lst, val, default=1):
    try:
        return lst.index(val)
    except:
        return default


# ================================
# Volume submenu
# ================================

def _draw_volume(oled, vol):
    oled.fill(0)
    _center(oled, "VOLUME", 0)

    # Vertical bar, shifted in from the left edge
    bx, by, bw, bh = 20, 10, 10, 44
    oled.rect(bx, by, bw, bh, 1)
    fill_h = vol * (bh - 2) // 100
    if fill_h > 0:
        oled.fill_rect(bx + 1, by + 1 + (bh - 2) - fill_h, bw - 2, fill_h, 1)

    # Percentage centred in the area to the right of the bar
    label = str(vol) + "%"
    rx = bx + bw + 4
    oled.text(label, rx + (128 - rx - len(label) * 8) // 2, 28, 1)

    oled.text("<", 2, 56, 1)
    oled.text("^v", 110, 56, 1)
    oled.show()


def _run_volume(oled, buttons):
    from ui.menu import wait_for_release

    vol = settings.get("volume")
    wait_for_release(buttons)
    idle.reset_timer()
    _draw_volume(oled, vol)

    up_hold   = 0
    down_hold = 0
    last_left = False
    _HOLD = 4  # iterations before auto-repeat starts (~0.6 s at MENU_INPUT_DELAY)

    while True:
        up   = buttons.up()
        down = buttons.down()
        left = buttons.left()

        if idle.system_tick(oled, buttons):
            _draw_volume(oled, vol)

        # UP held: first press + every frame after hold threshold
        if up:
            up_hold  += 1
            down_hold = 0
            if (up_hold == 1 or up_hold > _HOLD) and vol < 100:
                vol += 5
                sound.set_volume(vol)
                if up_hold == 1:
                    sound.play_tone(880, 200)
                _draw_volume(oled, vol)
        elif down:
            down_hold += 1
            up_hold    = 0
            if (down_hold == 1 or down_hold > _HOLD) and vol > 0:
                vol -= 5
                sound.set_volume(vol)
                if down_hold == 1:
                    sound.play_tone(880, 200)
                _draw_volume(oled, vol)
        else:
            up_hold = down_hold = 0

        if left and not last_left:
            settings.set("volume", vol)
            wait_for_release(buttons)
            idle.reset_timer()
            return  # ===== EXIT VOLUME SUBMENU =====

        last_left = left
        time.sleep(MENU_INPUT_DELAY)


# ================================
# Idle timeout submenu
# ================================

def _draw_idle(oled, cursor, editing, ss_idx, sl_idx):
    oled.fill(0)
    _center(oled, "TIMEOUT", 0)

    rows = [
        "Scrsvr: " + _TIMEOUT_LABELS[ss_idx],
        "Sleep:  " + _TIMEOUT_LABELS[sl_idx],
    ]
    ys = [18, 32]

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


def _run_idle(oled, buttons):
    from ui.menu import wait_for_release

    data   = settings.load()
    ss_idx = _find(_TIMEOUT_OPTIONS, data.get("screensaver_timeout_ms", 30000))
    sl_idx = _find(_TIMEOUT_OPTIONS, data.get("sleep_timeout_ms", 30000))

    cursor  = 0
    editing = False

    wait_for_release(buttons)
    idle.reset_timer()
    _draw_idle(oled, cursor, editing, ss_idx, sl_idx)

    last_up = last_down = last_left = last_right = False

    while True:
        up    = buttons.up()
        down  = buttons.down()
        left  = buttons.left()
        right = buttons.right()

        if idle.system_tick(oled, buttons):
            _draw_idle(oled, cursor, editing, ss_idx, sl_idx)

        # UP/DOWN: move cursor (navigation) or cycle value (edit mode)
        if up and not last_up:
            if editing:
                if cursor == 0:
                    ss_idx = (ss_idx + 1) % len(_TIMEOUT_OPTIONS)
                else:
                    sl_idx = (sl_idx + 1) % len(_TIMEOUT_OPTIONS)
            else:
                cursor = (cursor - 1) % 2
            _draw_idle(oled, cursor, editing, ss_idx, sl_idx)

        if down and not last_down:
            if editing:
                if cursor == 0:
                    ss_idx = (ss_idx - 1) % len(_TIMEOUT_OPTIONS)
                else:
                    sl_idx = (sl_idx - 1) % len(_TIMEOUT_OPTIONS)
            else:
                cursor = (cursor + 1) % 2
            _draw_idle(oled, cursor, editing, ss_idx, sl_idx)

        # RIGHT: enter edit mode (only from navigation mode)
        if right and not last_right and not editing:
            editing = True
            _draw_idle(oled, cursor, editing, ss_idx, sl_idx)

        # LEFT: exit edit mode → go back to row selection; or save + exit if not editing
        if left and not last_left:
            if editing:
                editing = False
                _draw_idle(oled, cursor, editing, ss_idx, sl_idx)
            else:
                data["screensaver_timeout_ms"] = _TIMEOUT_OPTIONS[ss_idx]
                data["sleep_timeout_ms"]       = _TIMEOUT_OPTIONS[sl_idx]
                settings.save(data)
                idle.reload_settings()
                wait_for_release(buttons)
                idle.reset_timer()
                return  # ===== EXIT IDLE SUBMENU =====

        last_up    = up
        last_down  = down
        last_left  = left
        last_right = right
        time.sleep(MENU_INPUT_DELAY)

# ================================
# Temp Guard submenu
# ================================

_TEMP_WARN_MIN   = 40   # minimum allowed cutoff temp
_TEMP_WARN_MAX   = 65   # maximum allowed cutoff temp (protect PLA)
_TEMP_RESUME_MIN = 30   # minimum allowed resume temp (must be reachable)
_TEMP_MIN_GAP    = 2    # minimum gap between cutoff and resume


def _draw_temp_guard(oled, cursor, editing, warn, resume, show_warning):
    oled.fill(0)
    _center(oled, "TEMP GUARD", 0)

    rows = [
        f"Shutdown: {warn}C",
        f"Resume  : {resume}C",
        "Warninig!",
    ]
    ys = [18, 32, 46]

    for i, (row, y) in enumerate(zip(rows, ys)):
        if i == cursor and editing:
            oled.fill_rect(0, y - 1, 128, 10, 1)
            oled.text(row, 12, y, 0)
        else:
            if i == cursor:
                oled.text("-", 2, y, 1)
            oled.text(row, 12, y, 1)

    if show_warning:
        _center(oled, "Min gap: 2C", 44)

    oled.text("<", 2, 56, 1)
    if editing:
        oled.text("^v", 110, 56, 1)
    oled.show()

_TEMP_INFO_LINES = [ #temp info section here
    "Warning!!",
    "",
    "High shutdown",
    "temps risk",
    "hardware damage.",
    "",
    "Low values cause",
    "needless",
    "shutdowns.",
    "",
    "Low resume values",
    "may not be",
    "reachable. Place",
    "Pico in fridge",
    "to help cool",
    "down.",
]

def _draw_temp_info(oled, top): 
    oled.fill(0)
    for i in range(4):
        if top + i < len(_TEMP_INFO_LINES):
            oled.text(_TEMP_INFO_LINES[top + i], 0, i * 12, 1)
    oled.text("<", 2, 56, 1)
    oled.text("^v", 110, 56, 1)
    oled.show()


def _run_temp_info(oled, buttons):
    from ui.menu import wait_for_release
    top = 0
    max_top = max(0, len(_TEMP_INFO_LINES) - 4)
    wait_for_release(buttons)
    _draw_temp_info(oled, top)

    up_hold = down_hold = 0
    _HOLD = 4
    last_left = False

    while True:
        up   = buttons.up()
        down = buttons.down()
        left = buttons.left()

        if idle.system_tick(oled, buttons):
            _draw_temp_info(oled, top)

        if up:
            up_hold   += 1
            down_hold  = 0
            if (up_hold == 1 or up_hold > _HOLD) and top > 0:
                top -= 1
                _draw_temp_info(oled, top)
        elif down:
            down_hold += 1
            up_hold    = 0
            if (down_hold == 1 or down_hold > _HOLD) and top < max_top:
                top += 1
                _draw_temp_info(oled, top)
        else:
            up_hold = down_hold = 0

        if left and not last_left:
            wait_for_release(buttons)
            return

        last_left = left
        time.sleep(MENU_INPUT_DELAY)
        time.sleep(MENU_INPUT_DELAY) #--eo temp info 


def _run_temp_guard(oled, buttons):
    from ui.menu import wait_for_release

    data   = settings.load()
    warn   = data.get("temp_warn",   55)
    resume = data.get("temp_resume", 40)

    cursor       = 0
    editing      = False
    show_warning = False

    wait_for_release(buttons)
    idle.reset_timer()
    _draw_temp_guard(oled, cursor, editing, warn, resume, show_warning)

    last_up = last_down = last_left = last_right = False

    up_hold   = 0
    down_hold = 0
    _HOLD     = 4

    while True:
        up    = buttons.up()
        down  = buttons.down()
        left  = buttons.left()
        right = buttons.right()

        if idle.system_tick(oled, buttons):
            _draw_temp_guard(oled, cursor, editing, warn, resume, show_warning)

        if up:
            up_hold   += 1
            down_hold  = 0
            if up_hold == 1 or (up_hold > _HOLD and editing):
                if editing:
                    show_warning = False
                    if cursor == 0:
                        new_warn = min(warn + 1, _TEMP_WARN_MAX)
                        if new_warn - resume >= _TEMP_MIN_GAP:
                            warn = new_warn
                        else:
                            show_warning = True
                    elif cursor == 1:
                        new_resume = min(resume + 1, warn - _TEMP_MIN_GAP)
                        if new_resume >= _TEMP_RESUME_MIN:
                            resume = new_resume
                        else:
                            show_warning = True
                else:
                    cursor = (cursor - 1) % 3
                _draw_temp_guard(oled, cursor, editing, warn, resume, show_warning)
        elif down:
            down_hold += 1
            up_hold    = 0
            if down_hold == 1 or (down_hold > _HOLD and editing):
                if editing:
                    show_warning = False
                    if cursor == 0:
                        new_warn = max(warn - 1, max(resume + _TEMP_MIN_GAP, _TEMP_WARN_MIN))
                        if new_warn - resume >= _TEMP_MIN_GAP:
                            warn = new_warn
                        else:
                            show_warning = True
                    elif cursor == 1:
                        new_resume = max(resume - 1, _TEMP_RESUME_MIN)
                        resume = new_resume
                else:
                    cursor = (cursor + 1) % 3
                _draw_temp_guard(oled, cursor, editing, warn, resume, show_warning)
        else:
            up_hold = down_hold = 0

        if right and not last_right:
            if cursor == 2:
                _run_temp_info(oled, buttons)
                _draw_temp_guard(oled, cursor, editing, warn, resume, show_warning)
            elif not editing:
                editing = True
                _draw_temp_guard(oled, cursor, editing, warn, resume, show_warning)

        if left and not last_left:
            if editing:
                editing      = False
                show_warning = False
                _draw_temp_guard(oled, cursor, editing, warn, resume, show_warning)
            else:
                data["temp_warn"]   = warn
                data["temp_resume"] = resume
                settings.save(data)
                idle.reload_settings()
                wait_for_release(buttons)
                idle.reset_timer()
                return  # ===== EXIT TEMP GUARD SUBMENU =====

        last_left  = left
        last_right = right
        time.sleep(MENU_INPUT_DELAY)   

# ================================
# Thermosensor submenu
# ================================

def _draw_thermosensor(oled, cursor, ntc_enabled):
    oled.fill(0)
    _center(oled, "THERMOSENSOR", 0)

    rows = [
        "NTC: " + ("Present" if ntc_enabled else "Absent"),
        "Info",
    ]
    ys = [18, 32]

    for i, (row, y) in enumerate(zip(rows, ys)):
        if i == cursor:
            oled.text("-", 2, y, 1)
        oled.text(row, 12, y, 1)

    oled.text("<", 2, 56, 1)
    oled.text(">", 120, 56, 1)
    oled.show()


def _draw_thermosensor_info(oled):
    oled.fill(0)
    _center(oled, "INFO", 0)
    oled.text("No thermosensor", 0, 12, 1)
    oled.text("on battery?", 0, 22, 1)
    oled.text("Set NTC Present", 0, 34, 1)
    oled.text("to No.", 0, 44, 1)
    oled.text("<", 2, 56, 1)
    oled.show()

def _run_thermosensor_info(oled, buttons):
    from ui.menu import wait_for_release
    wait_for_release(buttons)
    _draw_thermosensor_info(oled)

    last_left = False

    while True:
        left = buttons.left()

        if idle.system_tick(oled, buttons):
            _draw_thermosensor_info(oled)

        if left and not last_left:
            wait_for_release(buttons)
            return

        last_left = left
        time.sleep(MENU_INPUT_DELAY)    


def _run_thermosensor(oled, buttons):
    from ui.menu import wait_for_release

    data        = settings.load()
    ntc_enabled = data.get("ntc_enabled", True)
    cursor      = 0

    wait_for_release(buttons)
    idle.reset_timer()
    _draw_thermosensor(oled, cursor, ntc_enabled)

    last_up = last_down = last_left = last_right = False

    while True:
        up    = buttons.up()
        down  = buttons.down()
        left  = buttons.left()
        right = buttons.right()

        if idle.system_tick(oled, buttons):
            _draw_thermosensor(oled, cursor, ntc_enabled)

        if up and not last_up:
            cursor = (cursor - 1) % 2
            _draw_thermosensor(oled, cursor, ntc_enabled)

        if down and not last_down:
            cursor = (cursor + 1) % 2
            _draw_thermosensor(oled, cursor, ntc_enabled)

        if right and not last_right:
            if cursor == 0:
                ntc_enabled = not ntc_enabled
                data["ntc_enabled"] = ntc_enabled
                settings.save(data)
                _draw_thermosensor(oled, cursor, ntc_enabled)
            elif cursor == 1:
                _run_thermosensor_info(oled, buttons)
                _draw_thermosensor(oled, cursor, ntc_enabled)

        if left and not last_left:
            wait_for_release(buttons)
            idle.reset_timer()
            return  # ===== EXIT THERMOSENSOR SUBMENU =====

        last_up    = up
        last_down  = down
        last_left  = left
        last_right = right
        time.sleep(MENU_INPUT_DELAY)           

# ================================
# About 
# ================================

def _run_about():
    lines = []
    try:
        with open("data/about.txt", "r") as f:
            for line in f:
                lines.append(line.strip())
    except:
        lines = ["about.txt", "not found"]

    return lines


def _draw_about(oled, lines, top):
    oled.fill(0)
    for i in range(4):
        if top + i < len(lines):
            oled.text(lines[top + i], 0, i * 12, 1)
    oled.text("<", 2, 56, 1)
    oled.text("^v", 110, 56, 1)
    oled.show()

    up_hold   = 0
    down_hold = 0
    _HOLD     = 4

def _run_about_screen(oled, buttons):
    from ui.menu import wait_for_release

    lines = _run_about()
    top = 0
    max_top = max(0, len(lines) - 4)

    wait_for_release(buttons)
    idle.reset_timer()
    _draw_about(oled, lines, top)

    up_hold = down_hold = 0
    _HOLD = 4
    last_left = False

    while True:
        up   = buttons.up()
        down = buttons.down()
        left = buttons.left()

        if idle.system_tick(oled, buttons):
            _draw_about(oled, lines, top)

        if up:
            up_hold   += 1
            down_hold  = 0
            if (up_hold == 1 or up_hold > _HOLD) and top > 0:
                top -= 1
                _draw_about(oled, lines, top)
        elif down:
            down_hold += 1
            up_hold    = 0
            if (down_hold == 1 or down_hold > _HOLD) and top < max_top:
                top += 1
                _draw_about(oled, lines, top)
        else:
            up_hold = down_hold = 0

        if left and not last_left:
            wait_for_release(buttons)
            idle.reset_timer()
            return  # ===== EXIT ABOUT SCREEN =====

        last_left = left
        time.sleep(MENU_INPUT_DELAY)

# ================================
# Boot settings
# ================================

_BOOT_OPTIONS = ["no", "sync", "on"]
_BOOT_LABELS  = {"no": "No", "sync": "Sync only", "on": "Wifi on"}


def _draw_boot(oled, mode):
    oled.fill(0)
    _center(oled, "BOOT", 0)
    _center(oled, "Wifi on start:", 18)
    _center(oled, _BOOT_LABELS[mode], 32)
    oled.text("<          save>", 0, 54, 1)
    oled.show()


def _run_boot(oled, buttons):
    from ui.menu import wait_for_release
    from system import wifi_state

    wait_for_release(buttons)
    idle.reset_timer()

    if not wifi_state.available():
        oled.fill(0)
        _center(oled, "BOOT", 0)
        _center(oled, "No WiFi", 26)
        _center(oled, "hardware", 36)
        oled.text("<", 2, 54, 1)
        oled.show()
        while not buttons.left():
            idle.system_tick(oled, buttons)
            time.sleep(0.05)
        wait_for_release(buttons)
        idle.reset_timer()
        return

    mode = settings.get("boot_wifi")
    if mode not in _BOOT_OPTIONS:
        mode = "no"
    idx = _BOOT_OPTIONS.index(mode)
    _draw_boot(oled, _BOOT_OPTIONS[idx])

    last_up = last_down = last_left = last_right = False

    while True:
        up    = buttons.up()
        down  = buttons.down()
        left  = buttons.left()
        right = buttons.right()

        if idle.system_tick(oled, buttons):
            _draw_boot(oled, _BOOT_OPTIONS[idx])

        if up and not last_up:
            idx = (idx - 1) % len(_BOOT_OPTIONS)
            _draw_boot(oled, _BOOT_OPTIONS[idx])

        if down and not last_down:
            idx = (idx + 1) % len(_BOOT_OPTIONS)
            _draw_boot(oled, _BOOT_OPTIONS[idx])

        if right and not last_right:
            settings.set("boot_wifi", _BOOT_OPTIONS[idx])
            sound.tone_select()
            wait_for_release(buttons)
            idle.reset_timer()
            return

        if left and not last_left:
            wait_for_release(buttons)
            idle.reset_timer()
            return

        last_up    = up
        last_down  = down
        last_left  = left
        last_right = right
        time.sleep(MENU_INPUT_DELAY)


# Factory Reset
# ================================


def _draw_confirm(oled):
    oled.fill(0)
    _center(oled, "FACTORY RESET", 0)
    _center(oled, "Erase all data?", 20)
    _center(oled, "<NO         YES>", 54)
    oled.show()


def _run_reset(oled, buttons):
    from ui.menu import wait_for_release
    import uos

    wait_for_release(buttons)
    _draw_confirm(oled)

    while True:
        if buttons.left():
            wait_for_release(buttons)
            return
        if buttons.right():
            for path in ("data/settings.json", "data/scores.json", "data/wifi.json", "data/weather_cache.json"):
                try:
                    uos.remove(path)
                except:
                    pass
            machine.reset()
        time.sleep(0.05)

# ================================
# Main settings list
# ================================

def run(oled, buttons):
    from ui.menu import draw_list, move_selection, wait_for_release

    selected  = 0
    top_index = 0

    wait_for_release(buttons)
    idle.reset_timer()
    draw_list(oled, "SETTINGS", _ITEMS, selected, top_index)

    last_up = last_down = last_left = last_right = False

    while True:  # <------------------------WHILE LOOP START HERE ---------------------
        up    = buttons.up()
        down  = buttons.down()
        left  = buttons.left()
        right = buttons.right()

        # --- system checks ---
        if idle.system_tick(oled, buttons):
            draw_list(oled, "SETTINGS", _ITEMS, selected, top_index)
        # ---------------------

        if up and not last_up:
            selected, top_index = move_selection(selected, top_index, -1, len(_ITEMS))
            draw_list(oled, "SETTINGS", _ITEMS, selected, top_index)

        if down and not last_down:
            selected, top_index = move_selection(selected, top_index, 1, len(_ITEMS))
            draw_list(oled, "SETTINGS", _ITEMS, selected, top_index)

        if left and not last_left:
            wait_for_release(buttons)
            idle.reset_timer()
            return  # ===== EXIT SETTINGS MENU =====

        if right and not last_right:
            wait_for_release(buttons)

            item = _ITEMS[selected]
            if item == "Volume":
                _run_volume(oled, buttons)
            elif item == "Timeout":
                _run_idle(oled, buttons)
            elif item == "About":                 
                _run_about_screen(oled, buttons) 
            elif item == "Factory Reset":
                _run_reset(oled, buttons)
            elif item == "Temp Guard":
                _run_temp_guard(oled, buttons)
            elif item == "Thermosensor":
                _run_thermosensor(oled, buttons)
            elif item == "Boot":
                _run_boot(oled, buttons)

            wait_for_release(buttons)
            idle.reset_timer()
            draw_list(oled, "SETTINGS", _ITEMS, selected, top_index)

        last_up    = up
        last_down  = down
        last_left  = left
        last_right = right

        time.sleep(MENU_INPUT_DELAY)
