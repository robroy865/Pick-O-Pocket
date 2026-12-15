# tests/charge_test.py
# One-off test for the planned charge mode. It only reads and displays,
# it does not change any setting or file on the PicoPocket.
#
# It answers three questions:
#   1. Can the Pico tell that USB is plugged in?        (USB line)
#   2. Does the voltage show the slide switch position? (USBhi / USBlo lines)
#   3. Is the battery temperature believable?           (Batt line)
#
# Run it from VS Code with "Run current file on Pico" (no upload needed).
# Stop it with the Stop button, or by switching the PicoPocket off.

import math
import sys
import time
import machine
from machine import ADC, Pin

from system.display import create_display
from system.buttons import Buttons


# ------------------------------
# USB detection
# On the W boards the "USB is present" signal goes to the WiFi chip, not to
# a normal pin. Reading it does not turn WiFi on.
# ------------------------------

def usb_present():
    """True / False, or None if the signal cannot be read."""
    try:
        return bool(Pin("WL_GPIO2", Pin.IN).value())
    except Exception as e:
        print("USB signal error:", e)
        return None


# ------------------------------
# VSYS voltage (what the Pico runs on)
# GPIO29 is shared: it measures VSYS, but it is also the clock line to the
# WiFi chip. So we borrow the pin for a moment and then put its settings
# back exactly as they were, or the USB signal would stop working.
# ------------------------------

if "RP2350" in sys.implementation._machine:      # Pico 2 W
    _IO_BASE, _PAD_BASE = 0x40028000, 0x40038000
else:                                            # Pico W
    _IO_BASE, _PAD_BASE = 0x40014000, 0x4001C000

_CTRL_29 = _IO_BASE + 29 * 8 + 4                 # what the pin is used for
_PAD_29  = _PAD_BASE + 29 * 4 + 4                # its electrical settings


def read_vsys():
    """VSYS in volts, average of 16 readings."""
    irq = machine.disable_irq()                  # nobody else may use the pin now
    ctrl = machine.mem32[_CTRL_29]
    pad  = machine.mem32[_PAD_29]
    try:
        Pin(25, Pin.OUT, value=1)                # connects VSYS to GPIO29
        adc = ADC(Pin(29))
        time.sleep_us(20)
        total = 0
        for _ in range(16):
            total += adc.read_u16()
    finally:
        machine.mem32[_PAD_29]  = pad            # give the pin back
        machine.mem32[_CTRL_29] = ctrl
        machine.enable_irq(irq)
    return total / 16 / 65535 * 3.3 * 3          # the board divides VSYS by 3


# ------------------------------
# Battery temperature
# Same formula as system/minor_status.py, but without the 5 degrees that the
# normal screen subtracts when it thinks the battery is not charging.
# ------------------------------

_ntc = ADC(Pin(28))


def read_batt_temp():
    """Degrees C, or None if no sensor is connected."""
    total = 0
    for _ in range(16):
        total += _ntc.read_u16()
    v = total / 16 / 65535 * 3.3
    if v <= 0 or v >= 3.3:
        return None
    r = 10000 * v / (3.3 - v)
    if r < 500 or r > 50000:
        return None
    ln_r = math.log(r)
    return 1 / (0.0048554654 - 0.0004132593 * ln_r
                + 0.0000029348 * ln_r ** 3) - 273.15


# ------------------------------
# Main loop: refreshes about 5 times a second
# ------------------------------

def volts(v):
    return "--" if v is None else "{:.2f}V".format(v)


def main():
    oled = create_display()
    buttons = Buttons()

    usb_hi = None        # highest and lowest voltage seen while USB was in,
    usb_lo = None        # so the numbers can still be read afterwards

    try:
        while True:
            # Check USB before and after the voltage, so a reading taken
            # exactly while unplugging is not counted.
            usb_before = usb_present()
            vsys = read_vsys()
            usb  = usb_present()

            if usb_before and usb:
                usb_hi = vsys if usb_hi is None else max(usb_hi, vsys)
                usb_lo = vsys if usb_lo is None else min(usb_lo, vsys)

            temp = read_batt_temp()

            pressed = ""
            for name in ("left", "right", "up", "down"):
                if getattr(buttons, name)():
                    pressed = name.upper()

            lines = (
                "CHARGE TEST",
                "USB:   " + ("ERROR" if usb is None else "YES" if usb else "NO"),
                "Now:   " + volts(vsys),
                "USBhi: " + volts(usb_hi),
                "USBlo: " + volts(usb_lo),
                "Batt:  " + ("NO SENSOR" if temp is None else "{:.1f}C".format(temp)),
                "Btn:   " + pressed,
            )
            oled.fill(0)
            for row, text in enumerate(lines):
                oled.text(text, 0, row * 9, 1)
            oled.show()

            time.sleep(0.2)
    finally:
        oled.fill(0)
        oled.show()


main()
