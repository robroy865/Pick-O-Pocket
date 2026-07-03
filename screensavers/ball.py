# screensavers/ball.py
# Simple bouncing ball screensaver

import time
from system import sound
from system import idle

def run(oled, buttons, duration_ms=None):
    
    # -----Remember when this screensaver started------
    start_time = time.ticks_ms()

    x = 20
    y = 20

    dx = 2
    dy = 2

    BALL_SIZE = 6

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

        # Draw simple safe ball
        oled.fill_rect(x + 1, y + 1, 4, 4, 1)
        oled.pixel(x + 2, y, 1)
        oled.pixel(x + 3, y, 1)
        oled.pixel(x + 2, y + 5, 1)
        oled.pixel(x + 3, y + 5, 1)
        oled.pixel(x, y + 2, 1)
        oled.pixel(x, y + 3, 1)
        oled.pixel(x + 5, y + 2, 1)
        oled.pixel(x + 5, y + 3, 1)

        oled.show()

        x += dx
        y += dy

        if x <= 0 or x >= 128 - BALL_SIZE:
            dx = -dx
            sound.play_tone(600, 40)

        if y <= 0 or y >= 64 - BALL_SIZE:
            dy = -dy
            sound.play_tone(600, 40)                     

        time.sleep(0.04)
        
        # Optional runtime limit.
        # This is NOT the inactivity timer.
        # Inactivity is handled in system/idle.py.
        # This only says: "stop this saver after duration_ms".
        if duration_ms is not None:
            if time.ticks_diff(time.ticks_ms(), start_time) > duration_ms:
                return "timeout"