# main.py
# Main launcher for pic-o-pocket
#
# Handles:
# - startup screen
# - main page navigation
# - opening submenus/apps
# - idle/screensaver behaviour

print("BOOT: starting imports")

import time
import os

# Disable WiFi chip immediately to keep ADC readings accurate and minimise
# idle power draw — system/wifi_state.py is the single source of truth for
# whether the radio is on, since ui/wifi_menu.py also needs to flip it.
from system import wifi_state
wifi_state.disable()
HAS_WIFI    = wifi_state.available()
WIFI_ACTIVE = wifi_state.is_active()

# USB plugged in? Then run charge mode: nothing else starts. It only returns
# if programming mode was chosen (hold any button for 2 seconds).
from system import charge_mode
charge_mode.take_switch_note()    # was USB plugged in while it was switched on?
if charge_mode.usb_present():
    charge_mode.run()
else:
    charge_mode.wifi_chip_off()   # on battery: the chip is not needed yet

# Take one real battery reading now — GPIO29 (VSYS sense) is still clean
# because WiFi is off. This seeds battery_estimate.py's anchor percent so
# that if WiFi is later enabled (e.g. NTP boot-sync), the estimate starts
# from the real level rather than 0.
from system import battery_status as _bat_boot
_bat_boot.tick()
del _bat_boot   # not needed as a module-level name

# OLED display setup,
from system.display import create_display

# Button handler class
from system.buttons import Buttons

# Idle/sleep/screensaver system
from system import idle

# UI drawing helpers
from ui import menu

#sounds
from system import sound

# Settings
from system import settings

# Config
from system.config import DISPLAY_ROTATION, BUTTON_POLL_DELAY, MENU_INPUT_DELAY

# ------------------------------
# Display setup
# ------------------------------

oled = create_display(rotation=DISPLAY_ROTATION)
buttons = Buttons()

# From here on, check in the background whether USB gets plugged in
charge_mode.start_watch(oled)

# ------------------------------
# Apply saved settings at boot
# ------------------------------

_boot_settings = settings.load()
sound.set_volume(_boot_settings.get("volume", 50))
idle.reload_settings()


# ------------------------------
# Screensaver list
# ------------------------------
screensaver_items = []

files = os.listdir("screensavers")

for filename in files:

    if filename.endswith(".py") and filename != "__init__.py":
        screensaver_items.append(filename[:-3])

screensaver_items.sort()

print("BOOT: screensavers found:", screensaver_items)

idle.set_screensavers(screensaver_items)


# ------------------------------
# Music list
# ------------------------------
music_items = []

files = os.listdir("music")

for filename in files:
    if filename.endswith(".py") and filename != "__init__.py":
        music_items.append(filename[:-3])

music_items.sort()

print("BOOT: music found:", music_items)

# ------------------------------
# Games list
# ------------------------------
game_items = []

files = os.listdir("games")

for filename in files:
    if filename.endswith(".py") and filename != "__init__.py":
        game_items.append(filename[:-3])

game_items.sort()

print("BOOT: games found:", game_items)


# ------------------------------
# Startup screen
# ------------------------------

print("BOOT: drawing startup")

def draw_startup():
    oled.fill(0)

    menu.center_text(oled, "pic-o-pocket", 20)
    menu.center_text(oled, "Starting...", 34)

    oled.show()
        


# ------------------------------
# Startup sequence
# ------------------------------

draw_startup()

# ------------------------------
# Boot NTP sync (if enabled)
# The real battery reading above was taken first so the estimate has a
# valid anchor even though WiFi will mark the sensor as compromised.
# ------------------------------

_boot_wifi_mode = _boot_settings.get("boot_wifi", "no")

if _boot_wifi_mode != "no" and HAS_WIFI:
    from system import wifi_networks, network_time

    def _boot_msg(line):
        oled.fill(0)
        menu.center_text(oled, "Pico: Booting", 14)
        menu.center_text(oled, line, 30)
        oled.show()

    _saved_nets = wifi_networks.get_all()
    if not _saved_nets:
        _boot_msg("No saved wifi")
        time.sleep(2)
    else:
        _connected = False
        for _net in _saved_nets:
            _boot_msg("Scanning Wifi")
            wifi_state.connect_start(_net["ssid"], _net["password"])
            _start = time.ticks_ms()
            while not wifi_state.is_connected():
                if time.ticks_diff(time.ticks_ms(), _start) >= 12000:
                    break
                time.sleep(0.2)
            if wifi_state.is_connected():
                _connected = True
                break

        if _connected:
            _boot_msg("Connected")
            time.sleep(1)
            _boot_msg("Syncing")
            network_time.sync(_boot_settings.get("utc_offset", 0))
            sound.play_blocking(sound.Time_sync)
            if _boot_wifi_mode == "sync":
                wifi_state.disable()   # radio off after sync; _ever_active stays True
            # "on" mode: leave the radio enabled and connected
        else:
            _boot_msg("Wifi Failed")
            time.sleep(2)
            wifi_state.disable()

sound.play_blocking(sound.STARTUP)

#time.sleep(2)

# ------------------------------
# Main menu setup
# ------------------------------

page_index = 0

menu.draw_main(oled, page_index)

idle.reset_timer()


# Previous button states
last_left = False
last_right = False
last_down = False


# ------------------------------
# Main system loop
# This is the primary runtime loop that never exits
# - Checks buttons continuously (BUTTON_POLL_DELAY = 0.05s)
# - Updates sound each iteration
# - Checks idle/screensaver timeout each iteration
# - Routes to submenus when needed
# Exit: Never (unless device is powered off)
# ------------------------------

print("BOOT: entering main loop")

try: # this is to ensure that if the main loop ever exits (e.g. due to an error/break), the display is cleared for safet and to avoid burn in.

    while True: # <------------------------WHILE LOOP START HERE ---  MAIN LOOP ---------------------

        # --- system checks ---
        left = buttons.left()
        right = buttons.right()
        up = buttons.up()
        down = buttons.down()

        if idle.system_tick(oled, buttons):
            menu.wait_for_release(buttons)
            menu.draw_main(oled, page_index)
        # ---------------------

        # LEFT = previous page
        if left and not last_left:
            sound.tone_nav()
            page_index -= 1

            # Wrap from HOME to last page
            if page_index < 0:
                page_index = len(menu.MAIN_PAGES) - 1

            menu.draw_main(oled, page_index)

            idle.reset_timer()

        # RIGHT = next page
        if right and not last_right:
            sound.tone_nav()
            page_index += 1

            # Wrap from last page back to HOME
            if page_index >= len(menu.MAIN_PAGES):
                page_index = 0

            menu.draw_main(oled, page_index)

            idle.reset_timer()

        # DOWN = open selected page
        if down and not last_down:

            title = menu.MAIN_PAGES[page_index]

            idle.reset_timer()

            # Open music submenu
            if title == "MUSIC":
                menu.open_music_menu(oled, buttons, music_items)
                menu.draw_main(oled, page_index)

            # Open screensaver submenu
            elif title == "SCREENSAVER":
                menu.open_screensaver_menu(oled, buttons, screensaver_items)
                menu.draw_main(oled, page_index)

            # Open games submenu
            elif title == "GAMES":
                menu.open_games_menu(oled, buttons, game_items)
                menu.draw_main(oled, page_index)

            # Open Deskbot remote control (Bluetooth)
            elif title == "DESKBOT":
                from ui import deskbot_menu
                deskbot_menu.run(oled, buttons)
                menu.draw_main(oled, page_index)

            # Open hall of fame
            elif title == "HALL OF FAME":
                menu.open_hall_of_fame(oled, buttons)
                menu.draw_main(oled, page_index)

            # Open status submenu
            elif title == "STATUS":
                menu.open_status_menu(oled, buttons)
                menu.draw_main(oled, page_index)

            # Open clock menu
            elif title == "CLOCK":
                from ui import clock_menu
                clock_menu.run(oled, buttons)
                menu.draw_main(oled, page_index)

            # Open settings menu
            elif title == "SETTINGS":
                from ui import settings_menu
                settings_menu.run(oled, buttons)
                menu.draw_main(oled, page_index)

            # Open wifi menu
            elif title == "WIFI":
                from ui import wifi_menu
                wifi_menu.run(oled, buttons)
                menu.draw_main(oled, page_index)

            # Placeholder pages for unfinished apps
            elif title != "HOME":
                menu.wait_for_release(buttons)
                menu.open_placeholder(oled, buttons, title)
                menu.draw_main(oled, page_index)

        # Store previous button states
        last_left = left
        last_right = right
        last_down = down

        # Small delay keeps CPU usage sane (BUTTON_POLL_DELAY = 0.05s)
        time.sleep(BUTTON_POLL_DELAY)

finally: # end of try block (burn in protection)
    oled.fill(0)
    oled.show()