# ui/menu.py
# Menu helpers for pic-o-pocket

import time
import framebuf
import math
_cos = math.cos
_sin = math.sin
from system.config import VISIBLE_MENU_ROWS, MENU_START_Y, MENU_ROW_HEIGHT, MENU_INPUT_DELAY, BUTTON_PINS, BUTTON_PINS_PORTRAIT
from system import idle
from system import sound
from system import settings

MAIN_PAGES = [
    "HOME",
    "GAMES",
    "DESKBOT",
    "CLOCK",
    "MUSIC",
    "SCREENSAVER",
    "WIFI",
    "SETTINGS",
    "STATUS",
    "HALL OF FAME",
]


# ==============================
# Drawing/UI Helpers
# ==============================

def wait_for_release(buttons):
    while (
        buttons.left()
        or buttons.right()
        or buttons.up()
        or buttons.down()
    ):
        # --- system checks ---
        sound.update()
        # ---------------------
        time.sleep(0.01)


def center_text(oled, text, y):
    x = (128 - len(text) * 8) // 2
    oled.text(text, x, y, 1)


def draw_main(oled, page_index):
    oled.fill(0)

    title = MAIN_PAGES[page_index]

    if title == "HOME":
        center_text(oled, "Pic", 14)
        center_text(oled, "-o-", 26)
        center_text(oled, "Pocket", 38)
    else:
        center_text(oled, title, 28)

    oled.text("<", 2, 28, 1)
    oled.text(">", 120, 28, 1)

    oled.show()


def draw_placeholder(oled, title):
    oled.fill(0)

    center_text(oled, title, 18)
    center_text(oled, "Coming soon", 34)

    oled.text("<", 2, 54, 1)

    oled.show()


def draw_list(oled, title, items, selected, top_index):
    oled.fill(0)

    center_text(oled, title, 0)

    for row in range(VISIBLE_MENU_ROWS):
        item_index = top_index + row

        if item_index >= len(items):
            break

        y = MENU_START_Y + row * MENU_ROW_HEIGHT

        if item_index == selected:
            oled.text("-", 2, y, 1)

        oled.text(items[item_index], 14, y, 1)

    oled.text("<", 2, 54, 1)

    oled.show()


def move_selection(selected, top_index, direction, item_count):
    if item_count <= 0:
        return 0, 0

    selected += direction

    # Wrap around
    if selected < 0:
        selected = item_count - 1

    if selected >= item_count:
        selected = 0

    # Keep selected item visible
    if selected < top_index:
        top_index = selected

    if selected >= top_index + VISIBLE_MENU_ROWS:
        top_index = selected - VISIBLE_MENU_ROWS + 1

    # Fix top_index when wrapping back to top
    if selected == 0:
        top_index = 0

    # Fix top_index when wrapping to bottom
    if selected == item_count - 1:
        top_index = max(0, item_count - VISIBLE_MENU_ROWS)

    return selected, top_index

def _draw_pbm(oled, path, fallback_text):
    try:
        with open(path, "rb") as f:
            if f.readline().strip() != b"P4":
                raise ValueError("Not P4")
            dims = []
            while len(dims) < 2:
                line = f.readline()
                if not line.startswith(b"#"):
                    dims.extend(line.split())
            w, h = int(dims[0]), int(dims[1])
            data = bytearray(f.read())

        fb = framebuf.FrameBuffer(data, w, h, framebuf.MONO_HLSB)
        oled.fill(0)
        oled.blit(fb, 0, 0)
        del data, fb

    except Exception as e:
        print(f"_draw_pbm: load failed ({path}): {e}")
        oled.fill(0)
        center_text(oled, fallback_text, 28)


def draw_now_playing(oled):
    _draw_pbm(oled, "assets/music_image.pbm", "NOW PLAYING")
    oled.text("<", 2, 54, 1)
    oled.show()


def draw_game_preview(oled, name, half=False, landscape=False):
    _draw_pbm(oled, "assets/" + name + ".pbm", name)
    if half:
        if landscape:
            oled.fill_rect(0, 48, 128, 16, 0)   # block bottom 25% (last 16px)
        else:
            oled.fill_rect(96, 0, 32, 64, 0)    # block right 25% (last 32px)
    oled.show()

def draw_rotate_hint(oled, direction="left", duration_ms=1500):
    oled.fill(0)

    if direction == "left":
        _draw_pbm(oled, "assets/rotate.pbm", "Rotate device")
    else:
        # Load pbm into framebuf, flip horizontally, blit to oled
        try:
            with open("assets/rotate.pbm", "rb") as f:
                if f.readline().strip() != b"P4":
                    raise ValueError("Not P4")
                dims = []
                while len(dims) < 2:
                    line = f.readline()
                    if not line.startswith(b"#"):
                        dims.extend(line.split())
                w, h = int(dims[0]), int(dims[1])
                data = bytearray(f.read())

            src = framebuf.FrameBuffer(data, w, h, framebuf.MONO_HLSB)
            flipped = bytearray(len(data))
            dst = framebuf.FrameBuffer(flipped, w, h, framebuf.MONO_HLSB)
            for x in range(w):
                for y in range(h):
                    dst.pixel(w - 1 - x, y, src.pixel(x, y))
            oled.fill(0)
            oled.blit(dst, 0, 0)
        except Exception as e:
            print("rotate hint error:", e)
            center_text(oled, "Rotate device", 28)

    oled.show()
    time.sleep(duration_ms / 1000)


# ==============================
# Menu Pages/Screens
# ==============================


#HOLDER 
def open_placeholder(oled, buttons, title):
    # PLACEHOLDER MENU LOOP
    # Shows "Coming soon" screen
    # - Waits for user input (LEFT = back)
    # - Handles idle/screensaver timeout
    # Exit: When user presses LEFT button
    # Duration: User-dependent (or until idle timeout)

    draw_placeholder(oled, title)
    wait_for_release(buttons)

    while True:  # <------------------------WHILE LOOP START HERE ---------------------
        # --- system checks ---
        if idle.system_tick(oled, buttons):
            draw_placeholder(oled, title)
        # ---------------------

        # LEFT = back to main menu
        if buttons.left():
            wait_for_release(buttons)
            return  # ===== EXIT PLACEHOLDER LOOP =====

        time.sleep(0.05)


#---Screensaver submenu---    
def open_screensaver_menu(oled, buttons, screensaver_items):
    # SCREENSAVER SUBMENU LOOP
    # Selects and plays screensavers from list
    # - UP/DOWN = navigate list (MENU_INPUT_DELAY = 0.15s between checks)
    # - LEFT = back to main menu
    # - RIGHT = play selected screensaver (can run for SCREENSAVER_TIMEOUT_MS = 2 min)
    # Exit: When user presses LEFT button
    # Duration: User-dependent + screensaver playtime

    selected = 0
    top_index = 0

    wait_for_release(buttons)
    idle.reset_timer()

    draw_list(oled, "SCREENSAVER", screensaver_items, selected, top_index)

    last_up = False
    last_down = False
    last_left = False
    last_right = False

    while True:  # <------------------------WHILE LOOP START HERE ---------------------
        up = buttons.up()
        down = buttons.down()
        left = buttons.left()
        right = buttons.right()

        # --- system checks ---
        if idle.system_tick(oled, buttons):
            draw_list(oled, "SCREENSAVER", screensaver_items, selected, top_index)
        # ---------------------

        # UP = previous item
        if up and not last_up:
            selected, top_index = move_selection(
                selected,
                top_index,
                -1,
                len(screensaver_items)
            )
            draw_list(oled, "SCREENSAVER", screensaver_items, selected, top_index)

        if down and not last_down:
            selected, top_index = move_selection(
                selected,
                top_index,
                1,
                len(screensaver_items)
            )
            draw_list(oled, "SCREENSAVER", screensaver_items, selected, top_index)

        # LEFT = back to main menu
        if left and not last_left:
            wait_for_release(buttons)
            idle.reset_timer()
            return  # ===== EXIT SCREENSAVER MENU LOOP =====

        # RIGHT = play selected screensaver
        if right and not last_right:
            wait_for_release(buttons)

            try:
                module_name = "screensavers." + screensaver_items[selected]
                saver = __import__(module_name, None, None, ["run"])

                # Screensaver runs for up to SCREENSAVER_TIMEOUT_MS (2 min)
                # Buttons are checked inside screensaver.run()
                result = saver.run(
                    oled,
                    buttons,
                    duration_ms=settings.get("screensaver_timeout_ms")
                )

                if result == "timeout":
                    idle.simple_sleep(oled, buttons)

            except Exception as e:
                print(f"ERROR loading screensaver: {e}")
                draw_placeholder(oled, "Load Error")
                time.sleep(1)

            wait_for_release(buttons)
            idle.reset_timer()
            draw_list(oled, "SCREENSAVER", screensaver_items, selected, top_index)

        last_up = up
        last_down = down
        last_left = left
        last_right = right

        # Poll delay for menu input (MENU_INPUT_DELAY = 0.15s)
        time.sleep(MENU_INPUT_DELAY)


#---Music submenu---
def open_music_menu(oled, buttons, music_items):
    # MUSIC SUBMENU LOOP
    # Selects and plays songs from list
    # - UP/DOWN = navigate list (MENU_INPUT_DELAY = 0.15s between checks)
    # - LEFT = back to main menu
    # - RIGHT = play selected song (blocking, stoppable with LEFT)
    # Exit: When user presses LEFT button
    # Duration: User-dependent + song playtime
    # Image shown during playback, list redrawn on stop/finish
    # Exit: When user presses LEFT button
    # Duration: User-dependent + song playtime

    selected = 0
    top_index = 0

    wait_for_release(buttons)
    idle.reset_timer()

    draw_list(oled, "MUSIC", music_items, selected, top_index)

    last_up = False
    last_down = False
    last_left = False
    last_right = False

    while True:  # <------------------------WHILE LOOP START HERE ---------------------
        up = buttons.up()
        down = buttons.down()
        left = buttons.left()
        right = buttons.right()

        # --- system checks ---
        if idle.system_tick(oled, buttons):
            draw_list(oled, "MUSIC", music_items, selected, top_index)
        # ---------------------

        # UP = previous item
        if up and not last_up:
            selected, top_index = move_selection(
                selected,
                top_index,
                -1,
                len(music_items)
            )
            draw_list(oled, "MUSIC", music_items, selected, top_index)

        # DOWN = next item
        if down and not last_down:
            selected, top_index = move_selection(
                selected,
                top_index,
                1,
                len(music_items)
            )
            draw_list(oled, "MUSIC", music_items, selected, top_index)

        # LEFT = back to main menu
        if left and not last_left:
            wait_for_release(buttons)
            idle.reset_timer()
            return  # ===== EXIT MUSIC MENU LOOP =====

        # RIGHT = play selected song
        if right and not last_right:
            wait_for_release(buttons)

            # Show image before playback — stays on screen during song
            draw_now_playing(oled)

            try:
                module_name = "music." + music_items[selected]
                sound.play_music(module_name, buttons)

            except Exception as e:
                print(f"ERROR loading song: {e}")
                draw_placeholder(oled, "Load Error")
                time.sleep(1)

            wait_for_release(buttons)
            idle.reset_timer()
            draw_list(oled, "MUSIC", music_items, selected, top_index)
        
        last_up = up
        last_down = down
        last_left = left
        last_right = right

        # Poll delay for menu input (MENU_INPUT_DELAY = 0.15s)
        time.sleep(MENU_INPUT_DELAY)



#---Hall of Fame---

def _draw_hof_page(oled, entries, idx):
    oled.fill(0)
    center_text(oled, "HALL OF FAME", 2)
    oled.hline(0, 12, 128, 1)

    if not entries:
        center_text(oled, "No scores yet", 28)
        oled.text("<", 2, 54, 1)
        oled.show()
        return

    game, name, score = entries[idx]
    center_text(oled, game.upper(), 22)

    line = name + "  " + str(score)
    oled.text(line, (128 - len(line) * 8) // 2, 36, 1)

    oled.text("<", 2, 54, 1)
    nav = str(idx + 1) + "/" + str(len(entries))
    center_text(oled, nav, 54)
    if len(entries) > 1:
        oled.text("^v", 110, 54, 1)

    oled.show()


def open_hall_of_fame(oled, buttons):
    # HALL OF FAME LOOP
    # Shows high scores per game, one game per page.
    # - UP/DOWN = page between games (sorted by score, highest first)
    # - LEFT    = back to main menu
    # Exit: When user presses LEFT button

    from system import scores as _scores

    data    = _scores.get_all()
    entries = [(game, e["name"], e["score"]) for game, e in data.items()]
    entries.sort(key=lambda e: e[2], reverse=True)

    idx = 0

    wait_for_release(buttons)
    idle.reset_timer()
    _draw_hof_page(oled, entries, idx)

    last_up   = False
    last_down = False
    last_left = False

    while True:  # <------------------------WHILE LOOP START HERE ---------------------
        up   = buttons.up()
        down = buttons.down()
        left = buttons.left()

        # --- system checks ---
        if idle.system_tick(oled, buttons):
            _draw_hof_page(oled, entries, idx)
        # ---------------------

        if up and not last_up and entries:
            idx = (idx - 1) % len(entries)
            _draw_hof_page(oled, entries, idx)

        if down and not last_down and entries:
            idx = (idx + 1) % len(entries)
            _draw_hof_page(oled, entries, idx)

        if left and not last_left:
            wait_for_release(buttons)
            idle.reset_timer()
            return  # ===== EXIT HALL OF FAME LOOP =====

        last_up   = up
        last_down = down
        last_left = left

        time.sleep(MENU_INPUT_DELAY)


#---Status submenu---
def open_status_menu(oled, buttons):
    # STATUS SUBMENU LOOP
    # - UP/DOWN = navigate list
    # - LEFT = back to main menu
    # - RIGHT = open selected item
    # Exit: When user presses LEFT button

    from system import battery_status
    from system import minor_status

    STATUS_ITEMS = ["Battery", "CPU", "Memory", "Temperature", "Uptime"]

    selected  = 0
    top_index = 0

    wait_for_release(buttons)
    idle.reset_timer()

    draw_list(oled, "STATUS", STATUS_ITEMS, selected, top_index)

    last_up    = False
    last_down  = False
    last_left  = False
    last_right = False

    while True:  # <------------------------WHILE LOOP START HERE ---------------------
        up    = buttons.up()
        down  = buttons.down()
        left  = buttons.left()
        right = buttons.right()

        # --- system checks ---
        if idle.system_tick(oled, buttons):
            draw_list(oled, "STATUS", STATUS_ITEMS, selected, top_index)
        # ---------------------

        # UP = previous item
        if up and not last_up:
            selected, top_index = move_selection(selected, top_index, -1, len(STATUS_ITEMS))
            draw_list(oled, "STATUS", STATUS_ITEMS, selected, top_index)

        # DOWN = next item
        if down and not last_down:
            selected, top_index = move_selection(selected, top_index, 1, len(STATUS_ITEMS))
            draw_list(oled, "STATUS", STATUS_ITEMS, selected, top_index)

        # LEFT = back to main menu
        if left and not last_left:
            wait_for_release(buttons)
            idle.reset_timer()
            return  # ===== EXIT STATUS MENU LOOP =====

        # RIGHT = open selected item
        if right and not last_right:
            wait_for_release(buttons)

            item = STATUS_ITEMS[selected]

            if item == "Battery":
                battery_status.run(oled, buttons)
            elif item == "Memory":
                minor_status.run_memory(oled, buttons)
            elif item == "Uptime":
                minor_status.run_uptime(oled, buttons)
            elif item == "Temperature":
                minor_status.run_temp(oled, buttons)
            elif item == "CPU":
                minor_status.run_cpu(oled, buttons)
            else:
                open_placeholder(oled, buttons, item.upper())

            wait_for_release(buttons)
            idle.reset_timer()
            draw_list(oled, "STATUS", STATUS_ITEMS, selected, top_index)

        last_up    = up
        last_down  = down
        last_left  = left
        last_right = right

        time.sleep(MENU_INPUT_DELAY)


#---Games submenu---
def open_games_menu(oled, buttons, game_items):
    # GAMES SUBMENU LOOP
    # Lists games loaded from the games folder
    # - UP/DOWN = navigate list (MENU_INPUT_DELAY = 0.15s between checks)
    # - LEFT = back to main menu
    # - RIGHT = reserved (does nothing for now)
    # Exit: When user presses LEFT button
    # Duration: User-dependent

    selected = 0
    top_index = 0

    wait_for_release(buttons)
    idle.reset_timer()

    draw_list(oled, "GAMES", game_items, selected, top_index)

    last_up = False
    last_down = False
    last_left = False
    last_right = False

    while True:  # <------------------------WHILE LOOP START HERE ---------------------
            up = buttons.up()
            down = buttons.down()
            left = buttons.left()
            right = buttons.right()

            # --- system checks ---
            if idle.system_tick(oled, buttons):
                draw_list(oled, "GAMES", game_items, selected, top_index)
            # ---------------------

            # UP = previous item
            if up and not last_up:
                selected, top_index = move_selection(
                    selected,
                    top_index,
                    -1,
                    len(game_items)
                )
                draw_list(oled, "GAMES", game_items, selected, top_index)

            # DOWN = next item
            if down and not last_down:
                selected, top_index = move_selection(
                    selected,
                    top_index,
                    1,
                    len(game_items)
                )
                draw_list(oled, "GAMES", game_items, selected, top_index)

            # LEFT = back to main menu
            if left and not last_left:
                wait_for_release(buttons)
                idle.reset_timer()
                return  # ===== EXIT GAMES MENU LOOP =====

            # RIGHT = show preview, then launch or go back
            if right and not last_right:
                wait_for_release(buttons)
                # Read orientation flag from the game module

                _gmod = __import__("games." + game_items[selected], None, None, ["LANDSCAPE"])
                _is_landscape = getattr(_gmod, "LANDSCAPE", False)

                if not _is_landscape:
                    draw_rotate_hint(oled, direction="left", duration_ms=1500)
                    buttons.remap_to_port()

                draw_game_preview(oled, game_items[selected], half=True, landscape=_is_landscape)
                
                try:
                    sound.play_blocking(getattr(sound, game_items[selected].replace(" ", "_")))
                except:
                    pass




                draw_game_preview(oled, game_items[selected], landscape=_is_landscape)
                idle.reset_timer()

                # Wait for LEFT (back) or RIGHT (launch)
                confirmed = False
                while True:
                    if idle.system_tick(oled, buttons):
                        draw_game_preview(oled, game_items[selected], landscape=_is_landscape)
                    if buttons.left():
                        break
                    if buttons.right():
                        confirmed = True
                        break
                    time.sleep(0.05)

                wait_for_release(buttons)

                if confirmed:
                    try:
                        module_name = "games." + game_items[selected]
                        game = __import__(module_name, None, None, ["run"])
                        game.run(oled, buttons)
                    except Exception as e:
                        print(f"ERROR loading game: {e}")
                        draw_placeholder(oled, "Load Error")
                        time.sleep(1)

                    wait_for_release(buttons)

                if not _is_landscape:
                    draw_rotate_hint(oled, direction="right", duration_ms=1000)
                    buttons.remap(BUTTON_PINS)

                idle.reset_timer()
                draw_list(oled, "GAMES", game_items, selected, top_index)

            last_up = up
            last_down = down
            last_left = left
            last_right = right

            # Poll delay for menu input (MENU_INPUT_DELAY = 0.15s)
            time.sleep(MENU_INPUT_DELAY)
    