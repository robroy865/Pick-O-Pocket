# system/display.py
# pic-o-pocket display initialization
#
# Handles:
# - I2C setup
# - OLED startup
# - SH1106 display object
#
# IMPORTANT:
# Some OLEDs do not wake correctly from cold boot
# using SH1106 alone.
#
# We therefore briefly initialize the display
# using SSD1306 first to "prime" the OLED,
# then hand over to SH1106 for normal use.

from machine import Pin, I2C
import time

# Main display driver used by pic-o-pocket
from system.sh1106 import SH1106_I2C

# SSD1306 only used for startup priming
from system.ssd1306 import SSD1306_I2C


print("BOOT: loading display system")


# ------------------------------
# Display configuration
# ------------------------------

OLED_WIDTH = 128
OLED_HEIGHT = 64

# I2C pins
SDA_PIN = 20
SCL_PIN = 21

# Fast I2C speed
I2C_FREQ = 400000


# ------------------------------
# Default display rotation
#
# 0   = landscape
# 90  = portrait
# 180 = upside-down landscape
# 270 = reverse portrait
# ------------------------------

DEFAULT_ROTATION = 180


# ------------------------------
# SSD1306 wake/prime step
#
# Some OLEDs initialize more reliably
# if SSD1306 startup commands are sent first.
#
# After this, SH1106 takes over normally.
# ------------------------------

# Do not remove this primer unless SH1106 cold boot works reliably without it.
def prime_display(i2c):

    print("BOOT: priming OLED with SSD1306")

    try:

        primer = SSD1306_I2C(
            OLED_WIDTH,
            OLED_HEIGHT,
            i2c
        )

        # Clear old/random memory
        primer.fill(0)

        # Tiny startup marker
        primer.text(" ", 0, 0)

        primer.show()

        # Short delay lets OLED stabilize
        time.sleep(0.2)

        # Clear again before SH1106 starts
        primer.fill(0)
        primer.show()

        print("BOOT: SSD1306 prime ok")

    except Exception as e:

        print("BOOT: SSD1306 prime failed")
        print(e)


# ------------------------------
# Create OLED display
# ------------------------------

def create_display(rotation=DEFAULT_ROTATION):

    print("BOOT: creating I2C")

    # Create I2C bus
    i2c = I2C(
        0,
        sda=Pin(SDA_PIN),
        scl=Pin(SCL_PIN),
        freq=I2C_FREQ
    )

    # Wake/prime OLED first
    prime_display(i2c)

    print("BOOT: creating SH1106 display")

    # Create actual display object
    oled = SH1106_I2C(
        OLED_WIDTH,
        OLED_HEIGHT,
        i2c,
        rotate=rotation
    )

    # Ensure display is awake
    oled.sleep(False)

    # Start with clean framebuffer
    oled.fill(0)
    oled.show()

    print("BOOT: display ready")

    return oled