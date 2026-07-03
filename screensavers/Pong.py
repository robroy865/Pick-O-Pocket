# screensavers/Pong.py
# Self-playing Pong screensaver — same layout as games/Pong.py, no HUD,
# both paddles run by simple AI, same bounce sound as the ball screensaver.
#
# Speed starts at the same gentle pace every rally, then ramps up on every
# paddle bounce up to BALL_SPEED_MAX — a miss re-serves and resets the pace.

import time
import random
from system import sound
from system import idle

WIDTH, HEIGHT = 128, 64

PADDLE_W, PADDLE_H = 3, 14
LEFT_X  = 6
RIGHT_X = WIDTH - 6 - PADDLE_W

BALL_SIZE = 4

BALL_SPEED_START = 1.6
BALL_SPEED_STEP  = 0.6    # how much faster per paddle bounce
BALL_SPEED_MAX   = 20     # tune this — the game's own cap is 8

PADDLE_SPEED_START = 3
PADDLE_SPEED_STEP  = 0.6
PADDLE_SPEED_MAX   = 17    # paddles ramp too, slower than the ball so a miss still happens eventually


def _draw_paddle(oled, x, y):
    oled.fill_rect(x, int(y), PADDLE_W, PADDLE_H, 1)

def _draw_ball(oled, x, y):
    oled.fill_rect(int(x), int(y), BALL_SIZE, BALL_SIZE, 1)

def _serve_ball():
    x = WIDTH // 2 - BALL_SIZE // 2
    y = random.randint(10, HEIGHT - 10 - BALL_SIZE)
    sign_x = random.choice([-1, 1])
    sign_y = random.choice([-1, 1])
    return {
        "x": float(x), "y": float(y),
        "dx": sign_x * BALL_SPEED_START,
        "dy": sign_y * BALL_SPEED_START * 0.6,
        "speed": BALL_SPEED_START,
    }

def _bump_speed(ball):
    ball["speed"] = min(BALL_SPEED_MAX, ball["speed"] + BALL_SPEED_STEP)
    sign_x = 1 if ball["dx"] >= 0 else -1
    sign_y = 1 if ball["dy"] >= 0 else -1
    ball["dx"] = sign_x * ball["speed"]
    ball["dy"] = sign_y * ball["speed"] * 0.6

def _chase(paddle_y, target_y, paddle_speed):
    if paddle_y < target_y:
        paddle_y = min(paddle_y + paddle_speed, target_y)
    elif paddle_y > target_y:
        paddle_y = max(paddle_y - paddle_speed, target_y)
    return max(0, min(HEIGHT - PADDLE_H, paddle_y))


def run(oled, buttons, duration_ms=None):

    # -----Remember when this screensaver started------
    start_time = time.ticks_ms()

    left_y  = (HEIGHT - PADDLE_H) // 2
    right_y = (HEIGHT - PADDLE_H) // 2
    paddle_speed = PADDLE_SPEED_START
    ball = _serve_ball()

    while True:  # <------------------------WHILE LOOP START HERE ---------------------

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

        target = ball["y"] + BALL_SIZE / 2 - PADDLE_H / 2
        left_y  = _chase(left_y, target, paddle_speed)
        right_y = _chase(right_y, target, paddle_speed)

        ball["x"] += ball["dx"]
        ball["y"] += ball["dy"]

        if ball["y"] <= 0 or ball["y"] >= HEIGHT - BALL_SIZE:
            ball["y"] = max(0, min(HEIGHT - BALL_SIZE, ball["y"]))
            ball["dy"] = -ball["dy"]
            sound.play_tone(600, 40)

        if ball["dx"] < 0 and ball["x"] <= LEFT_X + PADDLE_W and ball["x"] + BALL_SIZE >= LEFT_X:
            if ball["y"] + BALL_SIZE >= left_y and ball["y"] <= left_y + PADDLE_H:
                ball["x"] = LEFT_X + PADDLE_W
                ball["dx"] = -ball["dx"]
                _bump_speed(ball)
                paddle_speed = min(PADDLE_SPEED_MAX, paddle_speed + PADDLE_SPEED_STEP)
                sound.play_tone(600, 40)

        if ball["dx"] > 0 and ball["x"] + BALL_SIZE >= RIGHT_X and ball["x"] <= RIGHT_X + PADDLE_W:
            if ball["y"] + BALL_SIZE >= right_y and ball["y"] <= right_y + PADDLE_H:
                ball["x"] = RIGHT_X - BALL_SIZE
                ball["dx"] = -ball["dx"]
                _bump_speed(ball)
                paddle_speed = min(PADDLE_SPEED_MAX, paddle_speed + PADDLE_SPEED_STEP)
                sound.play_tone(600, 40)

        # missed shots just re-serve — this is ambient, not a game.
        # Resets the pace back to BALL_SPEED_START for the next rally.
        if ball["x"] < -BALL_SIZE or ball["x"] > WIDTH:
            ball = _serve_ball()
            paddle_speed = PADDLE_SPEED_START

        oled.fill(0)
        _draw_paddle(oled, LEFT_X, left_y)
        _draw_paddle(oled, RIGHT_X, right_y)
        _draw_ball(oled, ball["x"], ball["y"])
        oled.show()

        time.sleep(0.02)

        # Optional runtime limit.
        # This is NOT the inactivity timer.
        # Inactivity is handled in system/idle.py.
        # This only says: "stop this saver after duration_ms".
        if duration_ms is not None:
            if time.ticks_diff(time.ticks_ms(), start_time) > duration_ms:
                return "timeout"
