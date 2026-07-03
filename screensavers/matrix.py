# screensavers/matrix.py
# Matrix rain screensaver
# Columns of falling characters giving a classic Matrix effect

import time
import random
from system import sound
from system import idle

# Characters to use - simple ASCII that look good on OLED
CHARS = "01#@ !X"

# Display dimensions
WIDTH  = 128
HEIGHT = 64

# Character size (built-in font is 8x8)
CHAR_W = 8
CHAR_H = 8

# Number of columns
COL_COUNT = WIDTH // CHAR_W   # 16 columns

def run(oled, buttons, duration_ms=None):

    start_time = time.ticks_ms()

    # Each column tracks:
    # [y_position, speed, active]
    columns = []

    for i in range(COL_COUNT):
        columns.append([
            random.randint(-HEIGHT, 0),   # y start - staggered
            random.randint(1, 3),          # speed
            random.randint(0, 1)           # active or not
        ])

    while True: # <------------------------WHILE LOOP START HERE ---------------------

        # --- system checks ---
        sound.update()
        idle.temp_tick(oled)
        # ---------------------

        # Exit screensaver immediately if user presses any button.
        if (
            buttons.left()
            or buttons.right()
            or buttons.up()
            or buttons.down()
        ):
            return "button"

        oled.fill(0)

        for i, col in enumerate(columns):

            y     = col[0]
            speed = col[1]
            active = col[2]

            if not active:
                continue

            x = i * CHAR_W

            # Draw a trail of characters down the column
            for j in range(5):
                draw_y = y - j * CHAR_H

                if 0 <= draw_y < HEIGHT:
                    char = random.choice(CHARS)
                    oled.text(char, x, draw_y, 1)

            # Move column down
            col[0] += speed

            # Reset column when it goes off screen
            if y > HEIGHT + CHAR_H * 5:
                col[0] = random.randint(-HEIGHT, -CHAR_H)
                col[1] = random.randint(1, 3)
                col[2] = 1
        oled.show()

        time.sleep(0.08)

        # Optional runtime limit.
        # This is NOT the inactivity timer.
        # Inactivity is handled in system/idle.py.
        # This only says: "stop this saver after duration_ms".
        if duration_ms is not None:
            if time.ticks_diff(time.ticks_ms(), start_time) > duration_ms:
                return "timeout"