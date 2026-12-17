# test/bt_test.py
# Bluetooth test with Deskbot, PicoPocket side. Pair with BT_TEST_BOT.ino on
# the robot's Pico. It does not change any setting or file on the PicoPocket.
#
# What it does:
#   1. Searches for Deskbot and connects. No pairing, no code to confirm.
#   2. While you hold any button, the light on Deskbot is on.
#   3. If the connection is lost, it searches again.
# Every step is printed in the VS Code terminal and shown on the screen.
#
# Run it from VS Code with "Run current file on Pico" (no upload needed).
# Stop it with the Stop button.

import time
import bluetooth

from system.display import create_display
from system.buttons import Buttons


# ------------------------------
# The same two ID numbers as in BT_TEST_BOT.ino. They must match exactly.
# ------------------------------

SERVICE_ID = bluetooth.UUID("d35b0001-7c1e-4b6a-9f20-5de5cb070001")  # "this is a Deskbot"
LIGHT_ID   = bluetooth.UUID("d35b0002-7c1e-4b6a-9f20-5de5cb070001")  # the light switch

# Numbers that MicroPython uses to say what happened (fixed, from its manual)
SCAN_RESULT, SCAN_DONE       = 5, 6     # heard a device / finished searching
CONNECTED, DISCONNECTED      = 7, 8
SERVICE_FOUND, SERVICES_DONE = 9, 10
VALUE_FOUND, VALUES_DONE     = 11, 12
WRITE_DONE                   = 17       # Deskbot confirmed a message


# ------------------------------
# Notes from the Bluetooth radio
# MicroPython calls on_event() in the background when something happens. It
# only writes it down here, and the main program below reads it.
# ------------------------------

class Notes:
    def clear(self):
        self.robot     = None     # address of Deskbot, once heard
        self.signal    = None     # signal strength in dBm (closer to 0 = stronger)
        self.conn      = None     # number of the connection, None = not connected
        self.service   = None     # where the Deskbot service starts and ends
        self.light     = None     # where the light switch is
        self.done      = None     # last step that finished
        self.status    = 0        # 0 = the last message arrived well

notes = Notes()
notes.clear()


def on_event(event, data):
    if event == SCAN_RESULT:
        addr_type, addr, _, rssi, adv = data
        if notes.robot is None and bytes(SERVICE_ID) in bytes(adv):
            notes.robot  = (addr_type, bytes(addr))     # copy: MicroPython reuses it
            notes.signal = rssi
    elif event == CONNECTED:
        notes.conn = data[0]
    elif event == DISCONNECTED:
        notes.conn = None
    elif event == SERVICE_FOUND:
        notes.service = (data[1], data[2])
    elif event == VALUE_FOUND:
        if data[4] == LIGHT_ID:
            notes.light = data[2]
    elif event == WRITE_DONE:
        notes.status = data[2]

    if event in (SCAN_DONE, SERVICES_DONE, VALUES_DONE, WRITE_DONE):
        notes.done = event


def wait_for(check, seconds):
    """Wait until check() is true. Returns False if it takes too long."""
    start = time.ticks_ms()
    while not check():
        if time.ticks_diff(time.ticks_ms(), start) > seconds * 1000:
            return False
        time.sleep_ms(10)
    return True


# ------------------------------
# Screen and terminal
# ------------------------------

oled = create_display()
buttons = Buttons()


def say(line1, line2=""):
    print("BT:", line1, line2)
    oled.fill(0)
    oled.text("BLUETOOTH TEST", 0, 0, 1)
    oled.text(line1, 0, 24, 1)
    oled.text(line2, 0, 40, 1)
    oled.show()


def any_button():
    return buttons.up() or buttons.down() or buttons.left() or buttons.right()


# ------------------------------
# The steps
# ------------------------------

def connect(ble):
    """Search, connect and find the light switch. True if it all worked."""
    notes.clear()
    say("Searching...")
    ble.gap_scan(0, 30000, 30000)                # search until we stop it
    found = wait_for(lambda: notes.robot, 10)
    ble.gap_scan(None)                           # stop searching
    wait_for(lambda: notes.done == SCAN_DONE, 2)
    if not found:
        say("Not found", "Trying again")
        time.sleep(1)
        return False

    say("Found Deskbot", "Signal " + str(notes.signal))
    ble.gap_connect(notes.robot[0], notes.robot[1])
    if not wait_for(lambda: notes.conn is not None, 10):
        say("No connection", "Trying again")
        try:
            ble.gap_connect(None)                # give up this attempt
        except OSError:
            pass
        time.sleep(1)
        return False

    # Ask Deskbot where its light switch is
    ble.gattc_discover_services(notes.conn, SERVICE_ID)
    wait_for(lambda: notes.done == SERVICES_DONE or notes.conn is None, 5)
    if notes.service and notes.conn is not None:
        ble.gattc_discover_characteristics(notes.conn, notes.service[0], notes.service[1])
        wait_for(lambda: notes.done == VALUES_DONE or notes.conn is None, 5)
    if notes.light is None or notes.conn is None:
        say("No light switch", "Trying again")
        disconnect(ble)
        time.sleep(1)
        return False

    say("CONNECTED", "Hold a button")
    return True


def send_light(ble, on):
    """Send 1 (on) or 0 (off) and wait until Deskbot confirms it."""
    notes.done = None
    ble.gattc_write(notes.conn, notes.light, b"\x01" if on else b"\x00", 1)
    if wait_for(lambda: notes.done == WRITE_DONE or notes.conn is None, 2) \
            and notes.conn is not None and notes.status == 0:
        say("Light ON" if on else "Light OFF", "Confirmed")
    else:
        say("No answer")


def disconnect(ble):
    if notes.conn is not None:
        ble.gap_disconnect(notes.conn)
        wait_for(lambda: notes.conn is None, 2)


def main():
    ble = bluetooth.BLE()
    ble.active(True)                             # Bluetooth on
    ble.irq(on_event)
    try:
        while True:
            if not connect(ble):
                continue
            light_on = False
            while notes.conn is not None:
                pressed = any_button()
                if pressed != light_on:          # only send when it changes
                    light_on = pressed
                    try:
                        send_light(ble, light_on)
                    except OSError as e:         # the link dropped just now
                        print("BT: could not send:", e)
                time.sleep_ms(20)
            say("Link lost")
            time.sleep(1)
    finally:
        # Also runs when you press Stop: disconnect, Bluetooth off, clear screen
        try:
            disconnect(ble)
        finally:
            ble.active(False)
            oled.fill(0)
            oled.show()
            print("BT: stopped")


main()
