# system/buttons.py
# Simple button handler for pic-o-pocket

from machine import Pin
from system.config import BUTTON_PINS, BUTTON_PINS_PORTRAIT

print("BOOT: creating buttons")

class Buttons:

    def __init__(self):
        self.remap(BUTTON_PINS)

    def remap(self, pins):
        self.up_pin    = Pin(pins["up"],    Pin.IN, Pin.PULL_UP)
        self.down_pin  = Pin(pins["down"],  Pin.IN, Pin.PULL_UP)
        self.left_pin  = Pin(pins["left"],  Pin.IN, Pin.PULL_UP)
        self.right_pin = Pin(pins["right"], Pin.IN, Pin.PULL_UP)

    def remap_to_port(self):
        self.up_pin    = Pin(BUTTON_PINS_PORTRAIT["up"],    Pin.IN, Pin.PULL_UP)
        self.down_pin  = Pin(BUTTON_PINS_PORTRAIT["down"],  Pin.IN, Pin.PULL_UP)
        self.left_pin  = Pin(BUTTON_PINS_PORTRAIT["left"],  Pin.IN, Pin.PULL_UP)
        self.right_pin = Pin(BUTTON_PINS_PORTRAIT["right"], Pin.IN, Pin.PULL_UP)

    # True when pressed
    def up(self):
        return not self.up_pin.value()

    def down(self):
        return not self.down_pin.value()

    def left(self):
        return not self.left_pin.value()

    def right(self):
        return not self.right_pin.value()
    
    
print("BOOT: buttons ok")