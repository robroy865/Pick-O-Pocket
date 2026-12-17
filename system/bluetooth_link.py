# system/bluetooth_link.py
# Bluetooth connection from the PicoPocket to Deskbot.
# The screens are in ui/deskbot_menu.py. This file only does the radio work.
#
# How it works:
#   Deskbot's Pico keeps calling out "I am Deskbot". connect() listens for that,
#   connects, and asks where Deskbot's light switch is. After that
#   send_light(True) and send_light(False) switch the light on Deskbot.
#
# Bluetooth is only on between connect() and turn_off(). turn_off() is called:
#   - when you leave the DESKBOT page             (ui/deskbot_menu.py)
#   - when the PicoPocket goes to sleep           (simple_sleep in system/idle.py)
#   - after 5 minutes without a button press      (temp_tick in system/idle.py)
#
# Bluetooth and WiFi share one radio chip, so WiFi is switched off first.

import time
from system import wifi_state

# ------------------------------
# ID numbers: these must be the same in the sketch on Deskbot's Pico
# ------------------------------
DESKBOT_SERVICE_ID = "d35b0001-7c1e-4b6a-9f20-5de5cb070001"   # "this is a Deskbot"
LIGHT_SWITCH_ID    = "d35b0002-7c1e-4b6a-9f20-5de5cb070001"   # the light switch

# ------------------------------
# Numbers that MicroPython uses to say what happened (fixed, from its manual)
# ------------------------------
EVENT_DEVICE_HEARD      = 5
EVENT_SEARCH_STOPPED    = 6
EVENT_CONNECTED         = 7
EVENT_DISCONNECTED      = 8
EVENT_SERVICE_FOUND     = 9
EVENT_SERVICES_DONE     = 10
EVENT_VALUE_FOUND       = 11
EVENT_VALUES_DONE       = 12
EVENT_MESSAGE_CONFIRMED = 17

# ------------------------------
# How long each step may take, in seconds
# ------------------------------
SEARCH_SECONDS     = 10
CONNECT_SECONDS    = 10
QUESTION_SECONDS   = 5
CONFIRM_SECONDS    = 2
DISCONNECT_SECONDS = 1

# ------------------------------
# State. _on_event() fills this in, in the background.
# ------------------------------
_radio             = None    # MicroPython's Bluetooth object, None = Bluetooth is off
_service_id        = None
_light_id          = None
_deskbot_address   = None    # known once Deskbot has been heard
_signal_strength   = None    # in dBm, closer to 0 = stronger
_connection        = None    # number of the connection, None = not connected
_service_range     = None    # where the Deskbot service starts and ends
_light_switch      = None    # where the light switch is
_last_finished     = None    # the last step that finished
_message_error     = 0       # 0 = the last message arrived well
_disconnecting     = False   # True while we break the connection ourselves
_connection_lost   = False   # True if the connection broke by itself


def _forget_everything():
    global _deskbot_address, _signal_strength, _connection, _service_range
    global _light_switch, _last_finished, _message_error
    global _disconnecting, _connection_lost
    _deskbot_address = _signal_strength = _connection = _service_range = None
    _light_switch = _last_finished = None
    _message_error = 0
    _disconnecting = _connection_lost = False


# ============================================
#  Background: MicroPython calls this when something happens on the radio.
#  It only writes it down. The functions below read it.
# ============================================
def _on_event(event, data):
    global _deskbot_address, _signal_strength, _connection, _service_range
    global _light_switch, _last_finished, _message_error, _connection_lost

    if event == EVENT_DEVICE_HEARD:
        address_type, address, _, signal, announcement = data
        if _deskbot_address is None and bytes(_service_id) in bytes(announcement):
            _deskbot_address = (address_type, bytes(address))   # copy, MicroPython reuses it
            _signal_strength = signal
    elif event == EVENT_CONNECTED:
        _connection = data[0]
    elif event == EVENT_DISCONNECTED:
        if _connection is not None and not _disconnecting:
            _connection_lost = True
        _connection = None
    elif event == EVENT_SERVICE_FOUND:
        _service_range = (data[1], data[2])
    elif event == EVENT_VALUE_FOUND:
        if data[4] == _light_id:
            _light_switch = data[2]
    elif event == EVENT_MESSAGE_CONFIRMED:
        _message_error = data[2]

    if event in (EVENT_SEARCH_STOPPED, EVENT_SERVICES_DONE,
                 EVENT_VALUES_DONE, EVENT_MESSAGE_CONFIRMED):
        _last_finished = event


def _wait_for(is_ready, seconds, is_cancelled=None):
    """Wait until is_ready() is true. False if it takes too long or is cancelled."""
    start = time.ticks_ms()
    while not is_ready():
        if is_cancelled is not None and is_cancelled():
            return False
        if time.ticks_diff(time.ticks_ms(), start) > seconds * 1000:
            return False
        time.sleep_ms(10)
    return True


# ============================================
#  Status
# ============================================
def is_on():
    """True while Bluetooth uses the radio."""
    return _radio is not None


def is_connected():
    return _connection is not None and _light_switch is not None


def is_connection_lost():
    """True if the connection broke by itself (Deskbot off or too far away).
    Stays True until turn_off() or the next connect()."""
    return _connection_lost


# ============================================
#  On and off
# ============================================
def _turn_on():
    global _radio, _service_id, _light_id
    import bluetooth                     # only loaded when it is needed

    if wifi_state.is_active():
        wifi_state.disable()
    # Must come before the radio starts. It tells system/charge_mode.py to leave
    # the radio chip on, and the battery code to use its estimate.
    wifi_state.mark_radio_used()

    _service_id = bluetooth.UUID(DESKBOT_SERVICE_ID)
    _light_id   = bluetooth.UUID(LIGHT_SWITCH_ID)
    _forget_everything()
    _radio = bluetooth.BLE()
    wifi_state.set_radio_starting(True)  # pauses the USB check in charge_mode.py
    try:
        _radio.active(True)
    finally:
        wifi_state.set_radio_starting(False)
    _radio.irq(_on_event)


def turn_off():
    """Disconnect from Deskbot and switch Bluetooth off. Does nothing if it is
    already off."""
    global _radio, _disconnecting
    if _radio is None:
        return
    print("BLUETOOTH: off")
    _disconnecting = True
    try:
        if _connection is not None:
            _radio.gap_disconnect(_connection)
            _wait_for(lambda: _connection is None, DISCONNECT_SECONDS)
    except OSError as e:                 # the connection was already gone
        print("BLUETOOTH: disconnect:", e)
    finally:
        radio = _radio
        _radio = None
        try:
            radio.active(False)
        finally:
            _forget_everything()


# ============================================
#  Connect
# ============================================
def connect(show_step, is_cancelled):
    """Search for Deskbot and connect.
    show_step(text, text) is called at every step, to show it on the screen.
    is_cancelled() must return True when the user wants to stop.
    Returns None if it worked, "Cancelled", or a short text saying what failed."""
    turn_off()                           # always start clean
    problem = "Bluetooth error"
    try:
        show_step("Bluetooth on", "")
        _turn_on()
        problem = _connect_steps(show_step, is_cancelled)
    except ImportError:
        problem = "No Bluetooth"         # this Pico or MicroPython does not have it
    except OSError as e:
        print("BLUETOOTH: connect failed:", e)
        problem = "BT error " + str(e.args[0] if e.args else "?")
    finally:
        if problem is not None:
            turn_off()
    print("BLUETOOTH:", problem or "connected")
    return problem


def _connect_steps(show_step, is_cancelled):
    # 1. Listen until Deskbot is heard
    show_step("Searching...", "")
    _radio.gap_scan(0, 30000, 30000)     # 0 = keep listening until we stop it
    found = _wait_for(lambda: _deskbot_address, SEARCH_SECONDS, is_cancelled)
    _radio.gap_scan(None)
    _wait_for(lambda: _last_finished == EVENT_SEARCH_STOPPED, DISCONNECT_SECONDS)
    if not found:
        return "Cancelled" if is_cancelled() else "Not found"

    # 2. Connect
    show_step("Found Deskbot", "Signal " + str(_signal_strength))
    _radio.gap_connect(_deskbot_address[0], _deskbot_address[1])
    if not _wait_for(lambda: _connection is not None, CONNECT_SECONDS, is_cancelled):
        return "Cancelled" if is_cancelled() else "No connection"

    # 3. Ask where the light switch is
    _radio.gattc_discover_services(_connection, _service_id)
    _wait_for(lambda: _last_finished == EVENT_SERVICES_DONE or _connection is None,
              QUESTION_SECONDS)
    if _service_range is not None and _connection is not None:
        _radio.gattc_discover_characteristics(_connection, _service_range[0],
                                              _service_range[1])
        _wait_for(lambda: _last_finished == EVENT_VALUES_DONE or _connection is None,
                  QUESTION_SECONDS)
    if not is_connected():
        return "No connection"
    return None


# ============================================
#  Messages to Deskbot
# ============================================
def send_light(light_on):
    """Switch Deskbot's light on or off. True if Deskbot confirmed it."""
    global _last_finished
    if not is_connected():
        return False
    _last_finished = None
    try:
        _radio.gattc_write(_connection, _light_switch,
                           b"\x01" if light_on else b"\x00", 1)   # 1 = ask to confirm
    except OSError as e:                 # the connection broke just now
        print("BLUETOOTH: could not send:", e)
        return False
    _wait_for(lambda: _last_finished == EVENT_MESSAGE_CONFIRMED or _connection is None,
              CONFIRM_SECONDS)
    return _last_finished == EVENT_MESSAGE_CONFIRMED and _message_error == 0
