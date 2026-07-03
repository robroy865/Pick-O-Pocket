# games/Pong.py
# Pong for pic-o-pocket — landscape 128x64
#
# Left paddle is CPU-controlled; you play the right paddle.
#
# Controls:
#   UP/DOWN (held) = move your paddle
#   LEFT            = end the game immediately
#
# 3 missed returns also ends the game.

LANDSCAPE = True

import time
import random
from system import idle
import system.sound as sound
import system.scores as scores

WIDTH, HEIGHT = 128, 64

_oled    = None
_buttons = None

PADDLE_W, PADDLE_H = 3, 14
AI_X     = 6
PLAYER_X = WIDTH - 6 - PADDLE_W

BALL_SIZE = 4

AI_SPEED_START = 1.6
AI_SPEED_MAX   = 4.8
AI_SPEED_STEP  = 0.1

PLAYER_SPEED = 5

BALL_SPEED_START = 2
BALL_SPEED_STEP  = 0.15
BALL_SPEED_MAX   = 6.0

EDGE_DEFLECTION  = 2.5   # max |dy| added for an edge hit (vs. ~0 for dead centre)
EDGE_SPEED_BOOST = 1.5   # max extra speed added for an edge hit


# ==============================
# Drawing — landscape, drawn directly (no rotation needed)
# ==============================

def draw_paddle(x, y):
    _oled.fill_rect(x, int(y), PADDLE_W, PADDLE_H, 1)

def draw_ball(x, y):
    _oled.fill_rect(int(x), int(y), BALL_SIZE, BALL_SIZE, 1)

def draw_net():
    y = 0
    while y < HEIGHT:
        _oled.vline(WIDTH // 2, y, 3, 1)
        y += 6

def draw_hud(score, lives):
    _oled.text(str(score), 4, 2, 1)
    _oled.text("L:%d" % lives, WIDTH - 32, 2, 1)


def game_over_screen(score):
    scores.check_and_save("Pong", score, _oled, _buttons, LANDSCAPE)
    idle.reset_timer()

    def _render():
        _oled.fill(0)
        msg = "GAME OVER"
        _oled.text(msg, (WIDTH - len(msg) * 8) // 2, 14, 1)
        sc = "SCORE: " + str(score)
        _oled.text(sc, (WIDTH - len(sc) * 8) // 2, 30, 1)
        hint = "< menu   retry >"
        _oled.text(hint, (WIDTH - len(hint) * 8) // 2, 50, 1)
        _oled.show()

    _render()

    while _buttons.left() or _buttons.right():
        time.sleep(0.05)

    while True:
        if idle.system_tick(_oled, _buttons):
            _render()
        sound.update()
        if _buttons.right():
            return "restart"
        if _buttons.left():
            return "menu"
        time.sleep(0.05)


# ==============================
# Ball / AI helpers
# ==============================

def serve_ball(toward_player):
    x = WIDTH // 2 - BALL_SIZE // 2
    y = random.randint(10, HEIGHT - 10 - BALL_SIZE)
    dx = BALL_SPEED_START if toward_player else -BALL_SPEED_START
    dy = random.choice([-1, 1]) * (BALL_SPEED_START * 0.6)
    # base_speed is the gradual, edge-hit-independent speed for this rally —
    # it only grows via BALL_SPEED_STEP on a player return; edge hits add a
    # temporary boost on top of it, which a centre hit then resets away.
    return {"x": float(x), "y": float(y), "dx": dx, "dy": dy, "base_speed": BALL_SPEED_START}

def hit_offset(ball, paddle_y):
    """-1.0 (top edge) .. 0 (centre) .. +1.0 (bottom edge) of where the ball struck the paddle."""
    paddle_center = paddle_y + PADDLE_H / 2
    ball_center   = ball["y"] + BALL_SIZE / 2
    offset = (ball_center - paddle_center) / (PADDLE_H / 2)
    return max(-1.0, min(1.0, offset))

def update_ai(ai_y, ball, ai_speed):
    target = ball["y"] + BALL_SIZE / 2 - PADDLE_H / 2
    if ai_y < target:
        ai_y = min(ai_y + ai_speed, target)
    elif ai_y > target:
        ai_y = max(ai_y - ai_speed, target)
    return max(0, min(HEIGHT - PADDLE_H, ai_y))


# ==============================
# Entry point
# ==============================

def run(oled, buttons):
    global _oled, _buttons
    _oled    = oled
    _buttons = buttons

    while True:  # SESSION — fresh game; restarts here on retry
        score = 0
        lives = 3

        ai_y     = (HEIGHT - PADDLE_H) // 2
        player_y = (HEIGHT - PADDLE_H) // 2
        ai_speed = AI_SPEED_START

        ball = serve_ball(toward_player=random.choice([True, False]))

        while True:  # FRAME
            # LEFT: end the game immediately
            if buttons.left():
                while buttons.left():
                    time.sleep(0.01)
                action = game_over_screen(score)
                if action == "menu":
                    return
                break  # restart — SESSION loop reinitializes

            # player paddle movement
            if buttons.up():
                player_y = max(0, player_y - PLAYER_SPEED)
            if buttons.down():
                player_y = min(HEIGHT - PADDLE_H, player_y + PLAYER_SPEED)

            ai_y = update_ai(ai_y, ball, ai_speed)

            ball["x"] += ball["dx"]
            ball["y"] += ball["dy"]

            # bounce off top/bottom walls
            if ball["y"] <= 0 or ball["y"] >= HEIGHT - BALL_SIZE:
                ball["y"] = max(0, min(HEIGHT - BALL_SIZE, ball["y"]))
                ball["dy"] = -ball["dy"]
                sound.play_tone(600, 40)

            # bounce off AI paddle (left side) — hitting near the edge deflects
            # at a steeper angle and kicks the ball faster than a centre hit
            if ball["dx"] < 0 and ball["x"] <= AI_X + PADDLE_W and ball["x"] + BALL_SIZE >= AI_X:
                if ball["y"] + BALL_SIZE >= ai_y and ball["y"] <= ai_y + PADDLE_H:
                    ball["x"] = AI_X + PADDLE_W
                    offset = hit_offset(ball, ai_y)
                    ball["dy"] = offset * EDGE_DEFLECTION + (random.random() - 0.5) * 0.4
                    speed = min(BALL_SPEED_MAX, ball["base_speed"] + abs(offset) * EDGE_SPEED_BOOST)
                    ball["dx"] = speed
                    sound.play_tone(600, 40)

            # bounce off player paddle (right side) — same edge-deflection rule,
            # plus the normal per-rally speed-up on top
            if ball["dx"] > 0 and ball["x"] + BALL_SIZE >= PLAYER_X and ball["x"] <= PLAYER_X + PADDLE_W:
                if ball["y"] + BALL_SIZE >= player_y and ball["y"] <= player_y + PADDLE_H:
                    ball["x"] = PLAYER_X - BALL_SIZE
                    offset = hit_offset(ball, player_y)
                    ball["dy"] = offset * EDGE_DEFLECTION + (random.random() - 0.5) * 0.4
                    # gradual increase — unaffected by edge bursts, never reset by a centre hit
                    ball["base_speed"] = min(BALL_SPEED_MAX, ball["base_speed"] + BALL_SPEED_STEP)
                    speed = min(BALL_SPEED_MAX, ball["base_speed"] + abs(offset) * EDGE_SPEED_BOOST)
                    ball["dx"] = -speed
                    sound.play_tone(600, 40)

            died = False

            # ball passes the AI paddle — player scores
            if ball["x"] < -BALL_SIZE:
                score += 1
                sound.play_tone(900, 80)
                ai_speed = min(AI_SPEED_MAX, ai_speed + AI_SPEED_STEP)
                ball = serve_ball(toward_player=False)

            # ball passes the player paddle — player loses a life
            elif ball["x"] > WIDTH:
                lives -= 1
                sound.play_tone(200, 150)
                if lives <= 0:
                    died = True
                else:
                    ball = serve_ball(toward_player=True)

            if died:
                sound.play_blocking(sound.GAME_OVER)
                action = game_over_screen(score)
                if action == "menu":
                    return
                break  # restart — SESSION loop reinitializes

            # --- system checks ---
            sound.update()
            idle.temp_tick(oled)
            idle.clock_tick(oled, buttons)
            # ---------------------

            # --- draw ---
            oled.fill(0)
            draw_net()
            draw_paddle(AI_X, ai_y)
            draw_paddle(PLAYER_X, player_y)
            draw_ball(ball["x"], ball["y"])
            draw_hud(score, lives)
            oled.show()

            time.sleep_ms(20)
