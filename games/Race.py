# games/Race.py
# Race for pic-o-pocket
#
# Virtual screen: 64 wide x 128 tall (portrait)
# draw_pixel()/draw_hline()/draw_vline()/draw_rect() rotate onto the
# physical 128x64 display
#
# Car sits fixed near the bottom of the (vertical) travel axis; obstacles
# fall from the top toward it. Score ticks up as obstacles spawn, and the
# pace (spawn rate + obstacle speed) ramps up every 60s.
#
# Controls:
#   LEFT/RIGHT (held) = dodge sideways
#   Hold DOWN ~1s     = quit to menu

LANDSCAPE = False

import time
import random
import framebuf
from system import idle
import system.sound as sound
import system.scores as scores

# ==============================
# Virtual screen (portrait)
# ==============================
W, H = 64, 128

_oled    = None
_buttons = None

PLAYER_W, PLAYER_H = 7, 5   # dodge-axis size, travel-axis size
PLAYER_Y = 118              # fixed near the bottom of the travel axis

LANE_THICK = 2

BASE_SPEED          = 2
MIN_SPAWN_INTERVAL  = 5
MAX_MAXSPEED        = 40
DIFFICULTY_STEP_MS  = 20000


# ==============================
# Drawing helpers — rotate virtual 64x128 portrait onto physical 128x64
# ==============================

def draw_pixel(x, y, color=1):
    x = int(x); y = int(y)
    if 0 <= x < W and 0 <= y < H:
        _oled.pixel(y, 63 - x, color)

def draw_hline(x, y, length, color=1):
    for i in range(length):
        draw_pixel(x + i, y, color)

def draw_vline(x, y, length, color=1):
    for i in range(length):
        draw_pixel(x, y + i, color)

def draw_rect(x, y, w, h, color=1):
    for dy in range(h):
        draw_hline(x, y + dy, w, color)


# Tiny 3x5 digit font for the HUD score (oled.text isn't rotation-aware,
# so the score has to be drawn pixel-by-pixel like the rest of the scene)
_DIGITS = [
    ["111", "101", "101", "101", "111"],  # 0
    ["010", "110", "010", "010", "111"],  # 1
    ["111", "001", "111", "100", "111"],  # 2
    ["111", "001", "111", "001", "111"],  # 3
    ["101", "101", "111", "001", "001"],  # 4
    ["111", "100", "111", "001", "111"],  # 5
    ["111", "100", "111", "101", "111"],  # 6
    ["111", "001", "001", "001", "001"],  # 7
    ["111", "101", "111", "101", "111"],  # 8
    ["111", "101", "111", "001", "111"],  # 9
]

def draw_number(x, y, n):
    s = str(n)
    for i, ch in enumerate(s):
        d = _DIGITS[int(ch)]
        ox = x + i * 4
        for ry, row in enumerate(d):
            for rx, px in enumerate(row):
                if px == "1":
                    draw_pixel(ox + rx, y + ry)


# ==============================
# Sprites — drawn transposed (travel axis vertical, dodge axis horizontal)
# ==============================

def draw_car(x, y):
    draw_rect(x + 2, y, 3, 5, 1)
    draw_pixel(x,     y,     1)
    draw_pixel(x,     y + 4, 1)
    draw_pixel(x + 6, y,     1)
    draw_pixel(x + 6, y + 4, 1)

def draw_obstacle_car(x, y):
    draw_rect(x + 2, y, 3, 5, 1)
    draw_pixel(x,     y,     1)
    draw_pixel(x,     y + 4, 1)
    draw_pixel(x + 6, y,     1)
    draw_pixel(x + 6, y + 4, 1)

def draw_lanes():
    draw_rect(0, 0, LANE_THICK, H, 1)               # left lane
    draw_rect(W - LANE_THICK, 0, LANE_THICK, H, 1)   # right lane

def draw_hud(score):
    draw_number(LANE_THICK + 2, 2, score)


# ==============================
# Full-screen rotated text (game over)
# Same 64x128 canvas -> 128x64 physical rotate trick used by the other
# portrait games (Tetris, Picoman, Space Invaders, Asteroids, Donkey Kong, Galaga, Frogger).
# ==============================

def _blit_rotated(buf):
    renderbuf = _oled.renderbuf
    for i in range(len(renderbuf)):
        renderbuf[i] = 0
    DISP_W = 128
    for px in range(W):
        page     = (63 - px) // 8
        bit_mask = 1 << ((63 - px) % 8)
        for cp in range(H // 8):
            cb = buf[px + cp * W]
            if cb:
                for b in range(8):
                    if cb & (1 << b):
                        renderbuf[(cp * 8 + b) + page * DISP_W] |= bit_mask
    _oled.pages_to_update = (1 << _oled.pages) - 1
    _oled.show(True)

def game_over_screen(score):
    scores.check_and_save("Race", score, _oled, _buttons, LANDSCAPE)
    idle.reset_timer()

    buf    = bytearray(W * H // 8)
    canvas = framebuf.FrameBuffer(buf, W, H, framebuf.MONO_VLSB)
    canvas.fill(0)
    canvas.text("GAME",          16,  10, 1)
    canvas.text("OVER",          16,  24, 1)
    canvas.text("Score",         12,  50, 1)
    canvas.text(str(score),      28,  62, 1)
    canvas.text("Retry >",        4,  86, 1)
    canvas.text("< Menu",         8, 102, 1)

    def _render():
        _blit_rotated(buf)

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
# Obstacles
# ==============================

def spawn_obstacle(obstacles, maxspeed):
    x = random.randint(0, W - LANE_THICK * 2 - 10) + LANE_THICK
    speed = BASE_SPEED + random.randint(0, max(0, maxspeed - 1))
    obstacles.append({"x": x, "y": 0, "w": 7, "h": 5, "speed": speed})

def update_obstacles(obstacles, player_x):
    hit = False
    for obs in obstacles:
        obs["y"] += obs["speed"]
        if (PLAYER_Y < obs["y"] + obs["h"] and PLAYER_Y + PLAYER_H > obs["y"]):
            if (player_x < obs["x"] + obs["w"] and player_x + PLAYER_W > obs["x"]):
                hit = True
    obstacles[:] = [o for o in obstacles if o["y"] < 120]
    return hit


# ==============================
# Entry point
# ==============================

def run(oled, buttons):
    global _oled, _buttons
    _oled    = oled
    _buttons = buttons

    while True:  # SESSION — fresh game; restarts here on retry
        score = 0
        player_x = W // 2
        obstacles = []
        spawn_timer = 0
        spawn_interval = 20
        maxspeed = 1
        last_decrease_time = time.ticks_ms()
        down_held_since = 0

        while True:  # FRAME
            now = time.ticks_ms()
            held_d = buttons.down()

            # DOWN: hold ~1s = quit to menu (UP/DOWN otherwise unused in-game)
            if held_d:
                if down_held_since == 0:
                    down_held_since = now
                elif time.ticks_diff(now, down_held_since) >= 1000:
                    while buttons.down():
                        time.sleep(0.01)
                    action = game_over_screen(score)
                    if action == "menu":
                        return
                    break  # restart — SESSION loop reinitializes
            else:
                down_held_since = 0

            # movement — dodge sideways
            if buttons.right() and player_x < (W - LANE_THICK - PLAYER_W):
                player_x += 2
            if buttons.left() and player_x > LANE_THICK:
                player_x -= 2

            if update_obstacles(obstacles, player_x):
                sound.play_tone(150, 200)
                for _ in range(2):
                    oled.invert(1); sound.update(); time.sleep_ms(70)
                    oled.invert(0); sound.update(); time.sleep_ms(70)
                sound.play_blocking(sound.GAME_OVER)
                action = game_over_screen(score)
                if action == "menu":
                    return
                break  # restart — SESSION loop reinitializes

            spawn_timer += 1
            if spawn_timer >= spawn_interval:
                score += 1
                spawn_obstacle(obstacles, maxspeed)
                spawn_timer = 0

            # difficulty ramp — every 60s, spawn faster + obstacles speed up
            if time.ticks_diff(now, last_decrease_time) >= DIFFICULTY_STEP_MS:
                if spawn_interval > MIN_SPAWN_INTERVAL:
                    spawn_interval -= 1
                if maxspeed < MAX_MAXSPEED:
                    maxspeed += 1
                sound.play_jing(sound.LEVEL_UP)
                last_decrease_time = now

            # --- system checks ---
            sound.update()
            idle.temp_tick(oled)
            idle.clock_tick(oled, buttons)
            # ---------------------

            # --- draw ---
            oled.fill(0)
            draw_lanes()
            draw_car(player_x, PLAYER_Y)
            for obs in obstacles:
                draw_obstacle_car(obs["x"], obs["y"])
            draw_hud(score)
            oled.show()

            time.sleep_ms(50)
