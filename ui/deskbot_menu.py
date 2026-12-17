# ui/deskbot_menu.py
# DESKBOT page: remote control for the Deskbot robot over Bluetooth.
# The radio work is in system/bluetooth_link.py.
#
# Screens:
#   DESKBOT   Connect / Disconnect, and Drive. LEFT = back, like the other menus.
#   DRIVE     UP and DOWN choose Horn or Back, LEFT and RIGHT use it.
#             LEFT does not mean "back" here, because it will steer the left
#             track later.
#
# For now the horn switches the light on Deskbot's Pico: on while held.
# Leaving the DESKBOT page always disconnects and switches Bluetooth off.

import time
from system import bluetooth_link
from system import idle
from system import sound
from system.config import MENU_INPUT_DELAY, MENU_START_Y, MENU_ROW_HEIGHT
from ui.menu import center_text, move_selection, wait_for_release

DRIVE_ITEMS       = ["Horn", "Back"]
DRIVE_INPUT_DELAY = 0.03     # seconds, shorter than in menus so the horn reacts fast
MESSAGE_MS        = 1500     # how long a message stays on the screen


# ============================================
#  Drawing
# ============================================
def _draw_message(oled, title, line1, line2="", bottom=""):
    oled.fill(0)
    center_text(oled, title, 0)
    center_text(oled, line1, 22)
    center_text(oled, line2, 34)
    oled.text(bottom, 2, 54, 1)
    oled.show()


def _show_message(oled, line1, line2=""):
    """Show a message for a moment. Keeps the sound going, so a beep can end."""
    _draw_message(oled, "DESKBOT", line1, line2)
    start = time.ticks_ms()
    while time.ticks_diff(time.ticks_ms(), start) < MESSAGE_MS:
        sound.update()
        time.sleep(0.01)


def _menu_items():
    return ["Disconnect" if bluetooth_link.is_connected() else "Connect", "Drive"]


def _draw_items(oled, title, items, selected):
    """Title and list, in the same style as the other menus. The caller adds the
    bottom line and calls oled.show(), so the screen is only drawn once."""
    oled.fill(0)
    center_text(oled, title, 0)
    for row in range(len(items)):
        y = MENU_START_Y + row * MENU_ROW_HEIGHT
        if row == selected:
            oled.text("-", 2, y, 1)
        oled.text(items[row], 14, y, 1)


def _draw_menu(oled, selected):
    _draw_items(oled, "DESKBOT", _menu_items(), selected)
    oled.text("<", 2, 54, 1)
    oled.text("Connected" if bluetooth_link.is_connected() else "Not connected", 22, 54, 1)
    oled.show()


def _draw_drive(oled, selected, horn_on):
    _draw_items(oled, "DRIVE", DRIVE_ITEMS, selected)

    if horn_on:
        hint = "HORN ON"
    elif DRIVE_ITEMS[selected] == "Horn":
        hint = "Hold < or >"
    else:
        hint = "Press < or >"
    center_text(oled, hint, 54)
    oled.show()


# ============================================
#  Connect
# ============================================
def _run_connect(oled, buttons):
    def show_step(line1, line2):
        _draw_message(oled, "CONNECT", line1, line2, "< cancel")

    cancelled = False

    def is_cancelled():
        nonlocal cancelled
        sound.update()               # called all the time while we wait
        if buttons.left():
            cancelled = True         # remember it, also after a very short press
        return cancelled

    problem = bluetooth_link.connect(show_step, is_cancelled)

    if problem is None:
        sound.tone_select()
        _show_message(oled, "Connected")
    elif problem != "Cancelled":
        sound.tone_error()
        _show_message(oled, problem, "Is Deskbot on?" if problem == "Not found" else "")


def _handle_lost_connection(oled):
    sound.tone_error()
    _show_message(oled, "Connection lost")
    bluetooth_link.turn_off()


# ============================================
#  Drive
# ============================================
def _run_drive(oled, buttons):
    # DRIVE SCREEN LOOP
    # - UP/DOWN = choose an item
    # - LEFT/RIGHT = use it (Horn: while held, Back: go back)
    # Exit: Back, or when the connection is gone (lost, sleep, 5 minutes idle)
    selected = 0
    horn_on  = False             # what Deskbot last confirmed

    _draw_drive(oled, selected, horn_on)

    last_up = last_down = last_side = False

    while bluetooth_link.is_connected():
        # --- system checks ---
        if idle.system_tick(oled, buttons):
            # A screensaver, alarm or warning was on the screen. Never leave the
            # horn on, and do not use the button press that ended it.
            if horn_on and bluetooth_link.send_light(False):
                horn_on = False
            wait_for_release(buttons)
            _draw_drive(oled, selected, horn_on)
            last_up = last_down = last_side = False
            continue
        # ---------------------

        up   = buttons.up()
        down = buttons.down()
        side = buttons.left() or buttons.right()

        # UP / DOWN = other item
        if (up and not last_up) or (down and not last_down):
            selected, _ = move_selection(selected, 0, -1 if up else 1, len(DRIVE_ITEMS))
            _draw_drive(oled, selected, horn_on)

        # Horn: only send a message when it changes. If Deskbot does not confirm,
        # horn_on stays the same, so it is sent again on the next pass.
        horn_wanted = side and DRIVE_ITEMS[selected] == "Horn"
        if horn_wanted != horn_on and bluetooth_link.send_light(horn_wanted):
            horn_on = horn_wanted
            _draw_drive(oled, selected, horn_on)

        # Back: needs a new press, not one that is still held from the horn
        if side and not last_side and DRIVE_ITEMS[selected] == "Back":
            return

        last_up   = up
        last_down = down
        last_side = side

        time.sleep(DRIVE_INPUT_DELAY)


# ============================================
#  DESKBOT page
# ============================================
def run(oled, buttons):
    """Opened from main.py."""
    try:
        _run_menu(oled, buttons)
    finally:
        # Also runs after an error or the Stop button in VS Code
        bluetooth_link.turn_off()


def _run_menu(oled, buttons):
    # DESKBOT MENU LOOP
    # - UP/DOWN = navigate list
    # - RIGHT = open item
    # - LEFT = back to main menu (this disconnects)
    selected = 0

    wait_for_release(buttons)
    idle.reset_timer()
    _draw_menu(oled, selected)

    was_connected = False
    last_up = last_down = last_left = last_right = False

    while True:
        # --- system checks ---
        if idle.system_tick(oled, buttons):
            wait_for_release(buttons)
            _draw_menu(oled, selected)
        # ---------------------

        if bluetooth_link.is_connection_lost():
            _handle_lost_connection(oled)
            _draw_menu(oled, selected)

        # Redraw if the connection came or went (also after 5 minutes idle)
        if bluetooth_link.is_connected() != was_connected:
            was_connected = bluetooth_link.is_connected()
            _draw_menu(oled, selected)

        up    = buttons.up()
        down  = buttons.down()
        left  = buttons.left()
        right = buttons.right()

        if (up and not last_up) or (down and not last_down):
            selected, _ = move_selection(selected, 0, -1 if up else 1, len(_menu_items()))
            _draw_menu(oled, selected)

        # LEFT = back to main menu
        if left and not last_left:
            wait_for_release(buttons)
            idle.reset_timer()
            return

        # RIGHT = open item
        if right and not last_right:
            wait_for_release(buttons)

            item = _menu_items()[selected]
            if item == "Connect":
                _run_connect(oled, buttons)
            elif item == "Disconnect":
                bluetooth_link.turn_off()
            elif bluetooth_link.is_connected():
                _run_drive(oled, buttons)
                if bluetooth_link.is_connection_lost():
                    _handle_lost_connection(oled)     # at once, also if a button is held
            else:
                sound.tone_error()
                _show_message(oled, "Connect first")

            wait_for_release(buttons)
            idle.reset_timer()
            _draw_menu(oled, selected)

        last_up    = up
        last_down  = down
        last_left  = left
        last_right = right

        time.sleep(MENU_INPUT_DELAY)
