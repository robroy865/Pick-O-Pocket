# games/Asteroids.py
# Asteroids for pic-o-pocket
#
# Virtual screen: 64 wide x 128 tall (portrait)
# draw_pixel()/draw_line() rotate onto the physical 128x64 display
#
# Controls:
#   LEFT/RIGHT     = rotate ship
#   UP             = thrust
#   DOWN (tap)     = fire (edge-triggered, no autofire)
#   Hold DOWN ~1s  = quit to menu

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
FP = 256  # fixed-point scale

_oled    = None
_buttons = None

# ==============================
# Drawing helpers — rotate virtual 64x128 portrait onto physical 128x64
# ==============================

def draw_pixel(x, y, color=1):
    x = int(x); y = int(y)
    if 0 <= x < W and 0 <= y < H:
        _oled.pixel(y, 63 - x, color)

def draw_line(x0, y0, x1, y1, color=1):
    x0, y0, x1, y1 = int(x0), int(y0), int(x1), int(y1)
    dx = abs(x1 - x0); sx = 1 if x1 >= x0 else -1
    dy = -abs(y1 - y0); sy = 1 if y1 >= y0 else -1
    err = dx + dy
    while True:
        draw_pixel(x0, y0, color)
        if x0 == x1 and y0 == y1:
            break
        e2 = 2 * err
        if e2 >= dy:
            err += dy; x0 += sx
        if e2 <= dx:
            err += dx; y0 += sy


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

def draw_hud(lives, score):
    # lives as small pips, top-left
    for i in range(lives):
        ox = 2 + i * 5
        draw_pixel(ox,     2); draw_pixel(ox + 1, 2)
        draw_pixel(ox,     3); draw_pixel(ox + 1, 3)

    # score, top-right
    digits = str(score)
    draw_number(W - 2 - len(digits) * 4, 2, score)


# ==============================
# Full-screen rotated text (wave banner / game over)
# Same 64x128 canvas -> 128x64 physical rotate trick used by the other
# portrait games (Tetris, Picoman, Space Invaders).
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

def show_wave_banner(wave):
    buf    = bytearray(W * H // 8)
    canvas = framebuf.FrameBuffer(buf, W, H, framebuf.MONO_VLSB)
    canvas.fill(0)
    canvas.text("WAVE",     16, 50, 1)
    canvas.text(str(wave),  28, 64, 1)
    _blit_rotated(buf)


def game_over_screen(score):
    scores.check_and_save("Asteroids", score, _oled, _buttons, LANDSCAPE)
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
# Ship / asteroid geometry
# ==============================

# 16-direction LUT (dx, dy) scaled by FP, for angle indices 0..15
# 0 = up, 4 = right, 8 = down, 12 = left
DIR = [
    (0,   -256),
    (98,  -236),
    (181, -181),
    (236, -98),
    (256, 0),
    (236, 98),
    (181, 181),
    (98,  236),
    (0,   256),
    (-98, 236),
    (-181,181),
    (-236,98),
    (-256,0),
    (-236,-98),
    (-181,-181),
    (-98, -236),
]

def wrap_fp(x_fp, max_px):
    max_fp = max_px * FP
    if x_fp < 0:
        x_fp += max_fp
    elif x_fp >= max_fp:
        x_fp -= max_fp
    return x_fp

def draw_ship(x, y, ang_idx, blink=False):
    if blink:
        return
    dx, dy = DIR[ang_idx]
    nx = x + (dx * 6) // FP
    ny = y + (dy * 6) // FP
    lx, ly = DIR[(ang_idx - 4) & 15]
    rx, ry = DIR[(ang_idx + 4) & 15]
    wx1 = x + (lx * 4) // FP
    wy1 = y + (ly * 4) // FP
    wx2 = x + (rx * 4) // FP
    wy2 = y + (ry * 4) // FP

    draw_line(nx, ny, wx1, wy1)
    draw_line(nx, ny, wx2, wy2)
    draw_line(wx1, wy1, wx2, wy2)

    # extra pixel poking past the nose so heading reads clearly at a glance
    tip_x = x + (dx * 8) // FP
    tip_y = y + (dy * 8) // FP
    draw_pixel(tip_x, tip_y)

def draw_asteroid(a):
    pts = a["pts"]
    s = a["s"]
    cx = a["x"] // FP
    cy = a["y"] // FP

    fx, fy = pts[0]
    first = (cx + (fx * s) // 4, cy + (fy * s) // 4)
    last  = first
    for px, py in pts[1:]:
        x = cx + (px * s) // 4
        y = cy + (py * s) // 4
        draw_line(last[0], last[1], x, y)
        last = (x, y)
    draw_line(last[0], last[1], first[0], first[1])

def rand_asteroid_shape():
    shapes = [
        [(-4,-1), (-2,-4), (1,-4), (4,-2), (3,2), (1,4), (-2,3), (-4,1)],
        [(-4,-2), (-1,-4), (2,-3), (4,-1), (3,3), (0,4), (-3,2), (-2,0)],
        [(-3,-4), (1,-4), (4,-1), (2,1), (4,4), (0,3), (-4,4), (-2,0)],
    ]
    return random.choice(shapes)

def spawn_asteroid(size, avoid_x, avoid_y):
    for _ in range(20):
        x = random.randint(0, W-1)
        y = random.randint(10, H-1)
        if (x-avoid_x)*(x-avoid_x) + (y-avoid_y)*(y-avoid_y) > (22*22):
            break
    ang = random.getrandbits(4) & 15
    dx, dy = DIR[ang]
    speed = random.randint(40, 90)
    vx = (dx * speed) // 256
    vy = (dy * speed) // 256
    return {
        "x": x * FP,
        "y": y * FP,
        "vx": vx,
        "vy": vy,
        "size": size,           # 3 big, 2 mid, 1 small
        "s": 12 if size == 3 else (8 if size == 2 else 5),
        "r2": (12 if size == 3 else (8 if size == 2 else 5))**2,
        "pts": rand_asteroid_shape(),
    }

def spawn_wave(n_big, shipx, shipy):
    ast = []
    for _ in range(n_big):
        ast.append(spawn_asteroid(3, shipx, shipy))
    return ast

def dist2(x0, y0, x1, y1):
    dx = x0 - x1
    dy = y0 - y1
    return dx*dx + dy*dy


# ==============================
# Entry point
# ==============================

def run(oled, buttons):
    global _oled, _buttons
    _oled    = oled
    _buttons = buttons

    while True:  # outer loop handles restarts without recursive calls
        score = 0
        lives = 3
        wave  = 1
        game_over = False

        ship_x = (W // 2) * FP
        ship_y = (H // 2) * FP
        ship_vx = 0
        ship_vy = 0
        ang = 0
        invuln_until = time.ticks_add(time.ticks_ms(), 1200)

        bullets   = []
        asteroids = spawn_wave(3, W // 2, H // 2)

        last_fire_ms     = 0
        down_held_since  = 0
        prev_down        = False

        while True:  # inner game loop

            if game_over:
                sound.play_blocking(sound.GAME_OVER)
                action = game_over_screen(score)
                if action == "menu":
                    return
                break  # restart — outer loop reinitializes

            now = time.ticks_ms()

            up    = buttons.up()
            down  = buttons.down()
            left  = buttons.left()
            right = buttons.right()

            # --- input ---
            if left:
                ang = (ang - 1) & 15
            if right:
                ang = (ang + 1) & 15

            thruststength = 20    

            if up:
                dx, dy = DIR[ang]
                ship_vx += (dx * thruststength) // 256
                ship_vy += (dy * thruststength) // 256

            # DOWN: hold ~1s = quit to menu; release before that = fire
            if down:
                if down_held_since == 0:
                    down_held_since = now
                elif time.ticks_diff(now, down_held_since) >= 1000:
                    while buttons.down():
                        time.sleep(0.01)
                    action = game_over_screen(score)
                    if action == "menu":
                        return
                    break  # restart — outer loop reinitializes
            else:
                if prev_down and time.ticks_diff(now, last_fire_ms) > 140:
                    dx, dy = DIR[ang]
                    bvx = ship_vx + (dx * 180) // 256
                    bvy = ship_vy + (dy * 180) // 256
                    bullets.append({
                        "x": ship_x + (dx * 7),
                        "y": ship_y + (dy * 7),
                        "vx": bvx,
                        "vy": bvy,
                        "ttl": 38,
                    })
                    last_fire_ms = now
                    sound.play_tone(1000, 15)
                down_held_since = 0
            prev_down = down

            # --- physics ---
            # mild friction to keep it controllable on tiny screen
            ship_vx = (ship_vx * 245) // 256
            ship_vy = (ship_vy * 245) // 256

            ship_x = wrap_fp(ship_x + ship_vx, W)
            ship_y = wrap_fp(ship_y + ship_vy, H)

            for a in asteroids:
                a["x"] = wrap_fp(a["x"] + a["vx"], W)
                a["y"] = wrap_fp(a["y"] + a["vy"], H)

            nb = []
            for b in bullets:
                b["x"] = wrap_fp(b["x"] + b["vx"], W)
                b["y"] = wrap_fp(b["y"] + b["vy"], H)
                b["ttl"] -= 1
                if b["ttl"] > 0:
                    nb.append(b)
            bullets = nb

            # --- collisions ---
            ship_px = ship_x // FP
            ship_py = ship_y // FP

            new_asteroids = []
            hit_any = False
            for a in asteroids:
                ax = a["x"] // FP
                ay = a["y"] // FP
                hit = False
                for b in bullets:
                    bx = b["x"] // FP
                    by = b["y"] // FP
                    if dist2(ax, ay, bx, by) <= a["r2"]:
                        b["ttl"] = 0
                        hit = True
                        hit_any = True
                        break
                if hit:
                    if a["size"] == 3:
                        score += 20
                        sound.play_tone(300, 30)
                    elif a["size"] == 2:
                        score += 50
                        sound.play_tone(450, 30)
                    else:
                        score += 100
                        sound.play_tone(650, 30)
                    if a["size"] > 1:
                        for _ in range(2):
                            na = spawn_asteroid(a["size"] - 1, ship_px, ship_py)
                            na["x"] = a["x"]
                            na["y"] = a["y"]
                            na["vx"] += random.randint(-35, 35)
                            na["vy"] += random.randint(-35, 35)
                            new_asteroids.append(na)
                else:
                    new_asteroids.append(a)

            if hit_any:
                bullets = [b for b in bullets if b["ttl"] > 0]

            asteroids = new_asteroids

            # ship vs asteroid (with invuln blink)
            if time.ticks_diff(now, invuln_until) >= 0:
                for a in asteroids:
                    ax = a["x"] // FP
                    ay = a["y"] // FP
                    if dist2(ax, ay, ship_px, ship_py) <= (a["s"] + 4) * (a["s"] + 4):
                        lives -= 1
                        sound.play_tone(150, 200)
                        for _ in range(2):
                            oled.invert(1); sound.update(); time.sleep_ms(60)
                            oled.invert(0); sound.update(); time.sleep_ms(60)

                        if lives <= 0:
                            game_over = True
                            break

                        ship_x = (W // 2) * FP
                        ship_y = (H // 2) * FP
                        ship_vx = 0
                        ship_vy = 0
                        ang = 0
                        bullets = []
                        invuln_until = time.ticks_add(now, 1800)
                        break

            if game_over:
                continue  # handled at top of next pass

            # next wave
            if not asteroids:
                wave += 1
                sound.play_blocking(sound.LEVEL_UP)
                show_wave_banner(wave)
                time.sleep(0.6)
                asteroids = spawn_wave(min(6, 2 + wave), ship_x // FP, ship_y // FP)
                invuln_until = time.ticks_add(time.ticks_ms(), 1200)

            # --- system checks ---
            sound.update()
            idle.temp_tick(oled)
            idle.clock_tick(oled, buttons)
            # ---------------------

            # --- draw ---
            oled.fill(0)

            for a in asteroids:
                draw_asteroid(a)

            for b in bullets:
                draw_pixel(b["x"] // FP, b["y"] // FP)

            blink = False
            if time.ticks_diff(now, invuln_until) < 0:
                blink = ((now // 120) & 1) == 0
            draw_ship(ship_px, ship_py, ang, blink=blink)

            draw_hud(lives, score)

            oled.show()
            time.sleep_ms(30)
