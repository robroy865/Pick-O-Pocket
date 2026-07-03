# games/Donkey Kong.py
# Donkey Kong (barrels stage) for pic-o-pocket
#
# Virtual screen: 64 wide x 128 tall (portrait)
# draw_pixel()/draw_hline()/draw_vline()/draw_rect() rotate onto the
# physical 128x64 display
#
# Controls:
#   LEFT/RIGHT                 = move
#   UP (held)                  = climb up (on ladder)
#   DOWN (held)                = climb down (on ladder)
#   DOWN (tap)                 = jump (off ladder)
#   Hold DOWN ~1s (off ladder) = quit to menu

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

def draw_hud(lives, score, hammer_active):
    # lives as small pips, top-left
    for i in range(lives):
        ox = 2 + i * 5
        draw_pixel(ox,     2); draw_pixel(ox + 1, 2)
        draw_pixel(ox,     3); draw_pixel(ox + 1, 3)

    # score, top-right
    digits = str(score)
    draw_number(W - 2 - len(digits) * 4, 2, score)

    # hammer indicator, top-centre
    if hammer_active:
        draw_pixel(W // 2,     2)
        draw_pixel(W // 2 + 1, 2)
        draw_pixel(W // 2,     3)


# ==============================
# Full-screen rotated text (banners / game over)
# Same 64x128 canvas -> 128x64 physical rotate trick used by the other
# portrait games (Tetris, Picoman, Space Invaders, Asteroids).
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

def show_stage_clear():
    buf    = bytearray(W * H // 8)
    canvas = framebuf.FrameBuffer(buf, W, H, framebuf.MONO_VLSB)
    canvas.fill(0)
    canvas.text("STAGE",  12, 50, 1)
    canvas.text("CLEAR!",  8, 64, 1)
    _blit_rotated(buf)

def game_over_screen(score):
    scores.check_and_save("Donkey Kong", score, _oled, _buttons, LANDSCAPE)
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
# Geometry
# ==============================
PLATS = [24, 46, 68, 90, 112]
PLAT_THICK = 2
PLAT_DIR = [1, -1, 1, -1, 1]

LADDERS = [
    (12, PLATS[0], PLATS[1]),
    (44, PLATS[0], PLATS[1]),
    (20, PLATS[1], PLATS[2]),
    (52, PLATS[1], PLATS[2]),
    (10, PLATS[2], PLATS[3]),
    (38, PLATS[2], PLATS[3]),
    (26, PLATS[3], PLATS[4]),
    (54, PLATS[3], PLATS[4]),
]

DK_X, DK_Y = 5, PLATS[0] - 16
PAUL_X, PAUL_Y = 50, PLATS[0] - 16

PX_W, PX_H = 7, 9

def clamp(v, a, b):
    if v < a: return a
    if v > b: return b
    return v

def rects_overlap(ax, ay, aw, ah, bx, by, bw, bh):
    return (ax < bx + bw and ax + aw > bx and ay < by + bh and ay + ah > by)

def platform_index_for_feet(feet_y):
    best_i = None
    best_d = 999
    for i, py in enumerate(PLATS):
        d = abs(feet_y - py)
        if d < best_d:
            best_d = d
            best_i = i
    if best_d <= 2:
        return best_i
    return None

def ladder_at(px, py):
    cx = px + PX_W // 2
    for (lx, y_top, y_bot) in LADDERS:
        if abs(cx - lx) <= 3 and (py + PX_H) >= y_top and py <= y_bot:
            return (lx, y_top, y_bot)
    return None


# ==============================
# Sprites
# ==============================

def draw_mario(x, y, jumping=False, blink=False, hammer=False):
    if blink:
        return
    # hat
    draw_hline(x+1, y+0, 5, 1)
    draw_hline(x+0, y+1, 7, 1)
    # face
    draw_pixel(x+1, y+2, 1)
    draw_pixel(x+2, y+2, 1)
    draw_pixel(x+4, y+2, 1)
    draw_pixel(x+5, y+2, 1)
    draw_hline(x+2, y+3, 3, 1)
    # body
    draw_rect(x+2, y+4, 3, 3, 1)
    draw_pixel(x+1, y+5, 1)
    draw_pixel(x+5, y+5, 1)
    # feet
    draw_hline(x+1, y+8, 2, 1)
    draw_hline(x+4, y+8, 2, 1)
    if jumping:
        draw_pixel(x+3, y+7, 0)
    if hammer:
        draw_hline(x+7, y+2, 3, 1)
        draw_vline(x+9, y+2, 4, 1)

def draw_dk_side_profile():
    # Side profile DK (facing right): hunched back + face + forward arm
    x, y = DK_X, DK_Y
    # back hump
    draw_rect(x+3, y+3, 9, 3, 1)
    draw_rect(x+2, y+5, 11, 4, 1)
    # torso
    draw_rect(x+4, y+8, 9, 5, 1)
    # head (front)
    draw_rect(x+10, y+4, 5, 5, 1)
    # snout/jaw
    draw_rect(x+13, y+7, 3, 2, 1)
    # face carve
    draw_pixel(x+12, y+5, 0)
    draw_pixel(x+14, y+5, 0)
    draw_hline(x+12, y+6, 3, 0)
    draw_pixel(x+14, y+6, 0)
    draw_pixel(x+15, y+6, 1)
    # forward arm (throwing)
    draw_rect(x+12, y+10, 4, 3, 1)
    draw_rect(x+14, y+12, 2, 3, 1)
    # back arm
    draw_rect(x+2, y+9, 3, 4, 1)
    # legs/base
    draw_rect(x+5, y+13, 6, 2, 1)

    # belly hint (carve a little oval)
    draw_rect(x+7, y+10, 3, 2, 0)
    draw_pixel(x+6, y+11, 0)
    draw_pixel(x+10, y+11, 0)

def draw_pauline(x=PAUL_X, y=PAUL_Y):
    draw_rect(x+1, y+0, 8, 3, 1)
    draw_rect(x+0, y+2, 10, 2, 1)
    draw_pixel(x+0, y+4, 1)
    draw_pixel(x+9, y+4, 1)
    draw_rect(x+2, y+4, 6, 4, 1)
    draw_pixel(x+3, y+5, 0)
    draw_pixel(x+6, y+5, 0)
    draw_rect(x+3, y+8, 4, 6, 1)
    draw_hline(x+2, y+13, 6, 1)
    draw_pixel(x+2, y+9, 1)
    draw_pixel(x+7, y+9, 1)

def _blit7(x, y, rows):
    # rows: list[int] 7-bit each, MSB on left
    for yy in range(7):
        row = rows[yy]
        for xx in range(7):
            if (row >> (6-xx)) & 1:
                draw_pixel(x+xx, y+yy, 1)

def draw_barrel(bx, by, age=0):
    # Two animation frames: swap which band is solid to fake rotation
    frame = (age // 6) & 1

    base = [
        0b0011100,
        0b0111110,
        0b1111111,
        0b1110111,
        0b1111111,
        0b0111110,
        0b0011100,
    ]
    _blit7(bx, by, base)

    # Hollow center a bit so it reads like a barrel (keep rim)
    for yy in range(2, 5):
        for xx in range(2, 5):
            draw_pixel(bx+xx, by+yy, 0)

    # Bands (swap between rows to suggest roll)
    if frame == 0:
        draw_hline(bx+1, by+2, 5, 1)
        draw_hline(bx+1, by+4, 5, 1)
    else:
        draw_hline(bx+1, by+3, 5, 1)

    # Rivets
    draw_pixel(bx+2, by+1, 1)
    draw_pixel(bx+4, by+5, 1)

def draw_hammer(hx, hy):
    draw_hline(hx+0, hy+1, 5, 1)
    draw_hline(hx+0, hy+2, 5, 1)
    draw_vline(hx+4, hy+2, 5, 1)

def draw_platforms_and_ladders():
    for py in PLATS:
        draw_rect(0, py, W, PLAT_THICK, 1)
        for gx in range(0, W, 8):
            draw_pixel(gx+2, py+1, 0)
            draw_pixel(gx+6, py+1, 0)
    for (lx, y_top, y_bot) in LADDERS:
        draw_vline(lx-2, y_top, y_bot-y_top, 1)
        draw_vline(lx+2, y_top, y_bot-y_top, 1)
        yy = y_top + 2
        while yy < y_bot - 1:
            draw_hline(lx-1, yy, 3, 1)
            yy += 5


# ==============================
# Barrels
# ==============================
MAX_BARRELS = 5

def spawn_barrel():
    return {"x": DK_X + 15, "y": PLATS[0] - 7, "plat": 0, "state": "roll",
            "dir": PLAT_DIR[0], "vy": 2, "age": 0}

def barrel_roll_speed(level):
    # slower for longer
    return 1 if level < 7 else 2

def update_barrel(b, level):
    b["age"] += 1
    spd = barrel_roll_speed(level)
    if b["state"] == "roll":
        b["dir"] = PLAT_DIR[b["plat"]]
        b["x"] += b["dir"] * spd
        if b["dir"] == 1 and b["x"] >= W - 7:
            b["x"] = W - 7
            b["state"] = "fall" if b["plat"] < len(PLATS) - 1 else "exit"
        elif b["dir"] == -1 and b["x"] <= 0:
            b["x"] = 0
            b["state"] = "fall" if b["plat"] < len(PLATS) - 1 else "exit"

        # ladder drop (reduced chance)
        if b["plat"] < len(PLATS) - 1 and random.randint(0, 55) == 0:
            for (lx, y_top, y_bot) in LADDERS:
                if y_top == PLATS[b["plat"]] and abs((b["x"]+3) - lx) <= 2:
                    b["state"] = "fall"
                    break
    elif b["state"] == "fall":
        b["y"] += b["vy"]
        nxt = b["plat"] + 1
        if nxt < len(PLATS) and b["y"] + 7 >= PLATS[nxt]:
            b["plat"] = nxt
            b["y"] = PLATS[nxt] - 7
            b["state"] = "roll"
    else:
        b["x"] += b["dir"] * 3

def next_spawn_delay_ms(level):
    lo = 1600
    hi = 6200
    tighten = (level - 1) * 60
    lo = max(1200, lo - tighten)
    hi = max(lo + 600, hi - tighten)
    if random.randint(0, 11) == 0:
        return random.randint(hi, hi + 1200)
    return random.randint(lo, hi)

HAMMER_DURATION_MS = 7500
HAMMER_SCORE = 90

HAMMER_SPAWNS = [
    (6,  3),
    (52, 1),
]

# ==============================
# Physics
# ==============================
GRAV = 1
JUMP_V = -6


# ==============================
# Entry point
# ==============================

def run(oled, buttons):
    global _oled, _buttons
    _oled    = oled
    _buttons = buttons

    while True:  # SESSION — fresh game, score/lives/level reset here
        score = 0
        lives = 3
        level = 1
        end_session = False

        while True:  # STAGE — per-level reset; loops back here on stage clear,
                      # keeping score/lives/level from the session above
            px, py = 4, PLATS[-1] - PX_H
            vy = 0
            jumping = False
            climbing = False
            invuln_until = 0

            barrels = []
            next_spawn = time.ticks_add(time.ticks_ms(), 1400)

            hammer_active_until = 0
            hammers = []
            for hx, pi in HAMMER_SPAWNS:
                hammers.append({"x": hx, "y": PLATS[pi] - 7, "taken": False})

            prev_down       = False
            down_held_since = 0

            while True:  # FRAME
                now = time.ticks_ms()

                held_u = buttons.up()
                held_d = buttons.down()
                held_l = buttons.left()
                held_r = buttons.right()
                pd     = held_d and not prev_down

                vx = 0
                if held_l: vx = -2
                elif held_r: vx = 2

                lad = ladder_at(px, py)
                feet = py + PX_H
                pi = platform_index_for_feet(feet)

                # step off ladder to platform
                if lad and pi is not None and vx != 0 and not jumping:
                    climbing = False
                    vy = 0
                    py = PLATS[pi] - PX_H
                    lad = None

                if lad and (held_u or held_d) and not jumping:
                    climbing = True
                if climbing and not lad:
                    climbing = False

                # DOWN: jump (tap, off ladder)
                if pd and (not jumping) and (not climbing) and (lad is None):
                    if pi is not None:
                        jumping = True
                        vy = JUMP_V
                        sound.play_tone(500, 40)

                # DOWN: hold ~1s while off ladder = quit to menu
                if held_d and not climbing:
                    if down_held_since == 0:
                        down_held_since = now
                    elif time.ticks_diff(now, down_held_since) >= 1000:
                        while buttons.down():
                            time.sleep(0.01)
                        action = game_over_screen(score)
                        if action == "menu":
                            return
                        end_session = True
                        break  # restart — SESSION loop reinitializes
                else:
                    down_held_since = 0
                prev_down = held_d

                px = clamp(px + vx, 0, W - PX_W)

                if climbing and lad:
                    if vx == 0:
                        lx = lad[0]
                        if abs((px + PX_W//2) - lx) <= 3:
                            px = clamp(lx - PX_W//2, 0, W - PX_W)
                    if held_u and not held_d:
                        py -= 2
                    elif held_d and not held_u:
                        py += 2
                    py = clamp(py, lad[1]-PX_H, lad[2]-PX_H)
                    vy = 0
                    jumping = False
                else:
                    vy += GRAV
                    py += vy
                    feet = py + PX_H
                    landed = False
                    for pyy in PLATS:
                        if feet >= pyy and feet <= pyy + 4 and vy >= 0:
                            py = pyy - PX_H
                            vy = 0
                            jumping = False
                            landed = True
                            break
                    if not landed and py > H - PX_H:
                        py = H - PX_H
                        vy = 0
                        jumping = False

                # hammer pickup
                hammer_active = time.ticks_diff(now, hammer_active_until) < 0
                if not hammer_active:
                    for hm in hammers:
                        if (not hm["taken"]) and rects_overlap(px, py, PX_W, PX_H, hm["x"], hm["y"], 7, 7):
                            hm["taken"] = True
                            hammer_active_until = time.ticks_add(now, HAMMER_DURATION_MS)
                            sound.play_jing(sound.POWERUP)
                            break
                hammer_active = time.ticks_diff(now, hammer_active_until) < 0

                # barrel spawn control (pause near goal)
                on_top = (pi == 0 and py <= PLATS[0] - PX_H + 1)
                near_goal = on_top and (px >= 40)
                allow_spawn = not near_goal

                if allow_spawn and time.ticks_diff(now, next_spawn) >= 0:
                    if len(barrels) < MAX_BARRELS and random.randint(0, 11) != 0:  # ~92% spawn
                        barrels.append(spawn_barrel())
                    next_spawn = time.ticks_add(now, next_spawn_delay_ms(level))
                elif not allow_spawn:
                    next_spawn = time.ticks_add(now, 750)

                # update barrels
                nb = []
                for b in barrels:
                    update_barrel(b, level)
                    if b["state"] == "exit" and (b["x"] < -10 or b["x"] > W + 10):
                        continue
                    if b["age"] > 1700:
                        continue
                    if b["y"] > H + 10:
                        continue
                    nb.append(b)
                barrels = nb

                # hammer smash
                if hammer_active:
                    killed = []
                    for idx, b in enumerate(barrels):
                        if b["state"] != "exit" and rects_overlap(px, py, PX_W, PX_H, b["x"], b["y"], 7, 7):
                            killed.append(idx)
                    if killed:
                        for idx in reversed(killed):
                            barrels.pop(idx)
                        score += HAMMER_SCORE * len(killed)
                        sound.play_tone(700, 30)

                # collisions (only if no hammer)
                died = False
                if (not hammer_active) and time.ticks_diff(now, invuln_until) >= 0:
                    for b in barrels:
                        if b["state"] != "exit" and rects_overlap(px, py, PX_W, PX_H, b["x"], b["y"], 7, 7):
                            lives -= 1
                            sound.play_tone(150, 200)
                            for _ in range(2):
                                oled.invert(1); sound.update(); time.sleep_ms(70)
                                oled.invert(0); sound.update(); time.sleep_ms(70)
                            if lives <= 0:
                                died = True
                                break
                            px, py = 4, PLATS[-1] - PX_H
                            vy = 0
                            jumping = False
                            climbing = False
                            invuln_until = time.ticks_add(now, 1600)
                            break

                if died:
                    sound.play_blocking(sound.GAME_OVER)
                    action = game_over_screen(score)
                    if action == "menu":
                        return
                    end_session = True
                    break  # restart — SESSION loop reinitializes

                # win
                if rects_overlap(px, py, PX_W, PX_H, PAUL_X, PAUL_Y, 10, 14):
                    score += 200
                    level += 1
                    sound.play_blocking(sound.LEVEL_UP)
                    show_stage_clear()
                    time.sleep(0.8)
                    break  # next stage — STAGE loop reinitializes, score/lives/level kept

                # --- system checks ---
                sound.update()
                idle.temp_tick(oled)
                idle.clock_tick(oled, buttons)
                # ---------------------

                # --- draw ---
                oled.fill(0)

                draw_platforms_and_ladders()
                draw_dk_side_profile()
                draw_pauline()

                for hm in hammers:
                    if not hm["taken"]:
                        draw_hammer(hm["x"], hm["y"])

                for b in barrels:
                    if b["state"] != "exit":
                        draw_barrel(b["x"], b["y"], b["age"])

                blink = False
                if time.ticks_diff(now, invuln_until) < 0:
                    blink = ((now // 120) & 1) == 0
                draw_mario(px, py, jumping=jumping, blink=blink, hammer=hammer_active)

                draw_hud(lives, score, hammer_active)

                oled.show()
                time.sleep_ms(20)

            if end_session:
                break  # back to SESSION loop — fresh score/lives/level
