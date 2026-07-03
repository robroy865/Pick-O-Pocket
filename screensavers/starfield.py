# screensavers/starfield.py
# Classic starfield screensaver
# Stars move from the centre toward the outside,
# giving a "flying into the screen" effect.

import time
import random
from system import sound
from system import idle

# Star movement speed
MIN_SPEED = 5
MAX_SPEED = 5.002

def new_star():
    # Each star has:
    # dx, dy = direction from centre
    # distance = current distance from centre
    # speed = outward speed

    dx = random.uniform(-1, 1)
    dy = random.uniform(-0.6, 0.6)

    # Avoid stars that barely move
    if -0.1 < dx < 0.1:
        dx = 0.2

    if -0.1 < dy < 0.1:
        dy = 0.1

    return [
        dx,
        dy,
        random.randint(1, 8),
        random.uniform(MIN_SPEED, MAX_SPEED)
    ]


def run(oled, buttons, duration_ms=None):

    start_time = time.ticks_ms()

    CENTER_X = 64
    CENTER_Y = 32
    
    #change number of stars here 
    STAR_COUNT = 16

    stars = []

    for i in range(STAR_COUNT):
        stars.append(new_star())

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

        for star in stars:

            dx = star[0]
            dy = star[1]
            distance = star[2]
            speed = star[3]

            screen_x = int(CENTER_X + dx * distance)
            screen_y = int(CENTER_Y + dy * distance)

            if 0 <= screen_x < 128 and 0 <= screen_y < 64:

                oled.pixel(screen_x, screen_y, 1)

                # Longer/brighter stars near the edge
                if distance > 35 and screen_x < 127:
                    oled.pixel(screen_x + 1, screen_y, 1)

            star[2] += speed

            if (
                screen_x < 0
                or screen_x >= 128
                or screen_y < 0
                or screen_y >= 64
            ):
                new = new_star()
                star[0] = new[0]
                star[1] = new[1]
                star[2] = new[2]
                star[3] = new[3]

        oled.show()

        time.sleep(0.05)

        # Optional runtime limit.
        # This is NOT the inactivity timer.
        if duration_ms is not None:
            if time.ticks_diff(time.ticks_ms(), start_time) > duration_ms:
                return "timeout"