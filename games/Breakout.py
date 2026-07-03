# games/Breakout.py
# Breakout for pic-o-pocket
#
# Virtual screen: 64 wide x 128 tall (portrait)
# draw_pixel()/draw_hline()/draw_vline()/draw_rect() rotate onto the
# physical 128x64 display
#
# Controls:
#   LEFT/RIGHT (held) = move paddle
#   Hold DOWN ~1s     = quit to menu
#
# Powerups:
#   A handful of bricks each level are drawn solid (vs. the plain outlined
#   ones) and carry a random, no-repeat-per-level powerup from
#   POWERUP_TYPES. Breaking one applies it immediately via POWERUP_EFFECTS.
#   Any future addition to POWERUP_TYPES without a matching handler falls
#   back to _apply_stub() automatically.
#
# Timed effects live in a small "slot" dict (see set_effect/tick_effects):
# each effect *type* (paddle size, ball speed, ...) owns one slot, so two
# effects of different kinds can be active together, but two effects of
# the same kind (e.g. large + small paddle) simply replace one another.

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

# ---- Paddle ----
PADDLE_W, PADDLE_H = 10, 3
PADDLE_Y            = H - 10
PADDLE_SPEED        = 5
PADDLE_EFFECT_MS    = 8000
LARGE_PADDLE_MULT   = 2.0
SMALL_PADDLE_MULT   = 0.5

# ---- Ball ----
BALL_SIZE             = 4
BALL_SPEED_BASE       = 4   # tune this for difficulty
BALL_SPEED_LEVEL_STEP = 0.5   # small bump on clearing a level
BALL_SPEED_MAX        = 4.0

EDGE_DEFLECTION  = 2.5   # max |dy| added for an edge hit (vs. ~0 for dead centre)
EDGE_SPEED_BOOST = 1.5   # max extra speed added for an edge hit

# ---- Bricks ----
COLS   = 6
ROWS   = 15
BRICK_W, BRICK_H = 9, 4
GAP_X, GAP_Y     = 1, 1
GRID_TOP         = 12   # leaves room for the HUD above
GRID_LEFT        = (W - (COLS * BRICK_W + (COLS - 1) * GAP_X)) // 2   # centred

POWERUP_START_COUNT = 8
POWERUP_MIN_COUNT   = 2

# Every type below participates in random no-repeat selection right away.
# Only the ones with a matching entry in POWERUP_EFFECTS actually do
# anything yet — the rest fall through to _apply_stub().
POWERUP_TYPES = [
    "extra_life",
    "split_ball",
    "multiball",
    "bomb_ball",
    "speed_up",
    "slow_down",
    "large_paddle",
    "small_paddle",
    "power_ball",
]


# ==============================
# Drawing helpers — rotate virtual 64x128 portrait onto physical 128x64
# ==============================

def draw_pixel(x, y, color=1):
    x = int(x); y = int(y)
    if 0 <= x < W and 0 <= y < H:
        _oled.pixel(y, 63 - x, color)

# Rotation here is just a coordinate swap, so any axis-aligned rect in
# virtual space maps to an axis-aligned rect in physical space — hand the
# whole thing to the display driver's fill_rect() (one fast C call) instead
# of looping pixel-by-pixel in Python. That loop was the actual bottleneck
# once brick counts went up; this is the fix.
def draw_rect(x, y, w, h, color=1):
    x = int(x); y = int(y); w = int(w); h = int(h)
    _oled.fill_rect(y, 63 - x - w + 1, h, w, color)

def draw_hline(x, y, length, color=1):
    draw_rect(x, y, length, 1, color)

def draw_vline(x, y, length, color=1):
    draw_rect(x, y, 1, length, color)

def draw_rect_outline(x, y, w, h, color=1):
    draw_hline(x, y, w, color)
    draw_hline(x, y + h - 1, w, color)
    draw_vline(x, y, h, color)
    draw_vline(x + w - 1, y, h, color)


# Tiny 3x5 digit font for the HUD (oled.text isn't rotation-aware, so the
# score/lives/level have to be drawn pixel-by-pixel like the rest of the scene)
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

def draw_scene(bricks, paddle_x, paddle_w, balls, lives, score):
    _oled.fill(0)
    draw_bricks(bricks)
    draw_rect(paddle_x, PADDLE_Y, paddle_w, PADDLE_H, 1)
    blink_on = (time.ticks_ms() // 150) % 2 == 0
    for ball in balls:
        if ball.get("bomb") and not blink_on:
            continue  # bomb_ball flashes until it goes off on the next brick
        draw_rect(int(ball["x"]), int(ball["y"]), BALL_SIZE, BALL_SIZE, 1)
    draw_hud(lives, score)

def draw_hud(lives, score):
    for i in range(lives):
        ox = 2 + i * 5
        draw_pixel(ox,     2); draw_pixel(ox + 1, 2)
        draw_pixel(ox,     3); draw_pixel(ox + 1, 3)

    digits = str(score)
    draw_number(W - 2 - len(digits) * 4, 2, score)


# ==============================
# Full-screen rotated text (banners / game over)
# Same 64x128 canvas -> 128x64 physical rotate trick used by the other
# portrait games (Tetris, Picoman, Space Invaders, Asteroids, Donkey Kong,
# Galaga, Frogger, Race).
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

def _wrap8(text, max_chars=8):
    words = text.split(" ")
    lines = []
    line = ""
    for w in words:
        if not w:
            continue
        if len(w) > max_chars:
            if line:
                lines.append(line)
                line = ""
            for i in range(0, len(w), max_chars):
                lines.append(w[i:i + max_chars])
            continue
        trial = w if not line else (line + " " + w)
        if len(trial) <= max_chars:
            line = trial
        else:
            if line:
                lines.append(line)
            line = w
    if line:
        lines.append(line)
    return lines

def show_powerup_flash(name, bricks, paddle_x, paddle_w, balls, lives, score):
    label = name.replace("_", " ").upper()
    lines = _wrap8(label)

    line_h = 10
    pad_x, pad_y = 4, 4
    text_w = max(len(t) for t in lines) * 8
    text_h = len(lines) * line_h
    box_w = min(W, text_w + pad_x * 2)
    box_h = text_h + pad_y * 2
    box_x = max(0, (W - box_w) // 2)
    box_y = max(0, (H - box_h) // 2)

    # Render the text onto a scratch canvas first, then copy only its lit
    # pixels onto the live screen — the black box underneath (drawn fresh
    # each time, after the game scene) is what actually guarantees contrast.
    buf    = bytearray(W * H // 8)
    canvas = framebuf.FrameBuffer(buf, W, H, framebuf.MONO_VLSB)
    canvas.fill(0)
    for i, t in enumerate(lines):
        tx = box_x + (box_w - len(t) * 8) // 2
        canvas.text(t, tx, box_y + pad_y + i * line_h, 1)

    draw_scene(bricks, paddle_x, paddle_w, balls, lives, score)
    draw_rect(box_x, box_y, box_w, box_h, 0)            # black box, opaque
    draw_rect_outline(box_x, box_y, box_w, box_h, 1)    # white border
    for vy in range(box_y, box_y + box_h):
        for vx in range(box_x, box_x + box_w):
            if canvas.pixel(vx, vy):
                draw_pixel(vx, vy, 1)
    _oled.show()

def show_banner(lines):
    buf    = bytearray(W * H // 8)
    canvas = framebuf.FrameBuffer(buf, W, H, framebuf.MONO_VLSB)
    canvas.fill(0)
    line_h  = 14
    total_h = len(lines) * line_h
    y = max(0, (H - total_h) // 2)
    for i, t in enumerate(lines):
        x = max(0, (W - len(t) * 8) // 2)
        canvas.text(t, x, y + i * line_h, 1)
    _blit_rotated(buf)

def game_over_screen(score):
    scores.check_and_save("Breakout", score, _oled, _buttons, LANDSCAPE)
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
# Bricks
# ==============================

def _sample(population, k):
    """random.sample() isn't available in MicroPython — pick k unique items
    via a partial Fisher-Yates shuffle instead."""
    pool = list(population)
    k = min(k, len(pool))
    for i in range(k):
        j = random.randint(i, len(pool) - 1)
        pool[i], pool[j] = pool[j], pool[i]
    return pool[:k]

def brick_rect(col, row):
    x = GRID_LEFT + col * (BRICK_W + GAP_X)
    y = GRID_TOP + row * (BRICK_H + GAP_Y)
    return x, y

def build_level(level):
    bricks = []
    for row in range(ROWS):
        for col in range(COLS):
            x, y = brick_rect(col, row)
            bricks.append({"col": col, "row": row, "x": x, "y": y, "alive": True, "power": None})

    n_power = max(POWERUP_MIN_COUNT, POWERUP_START_COUNT - (level - 1))
    n_power = min(n_power, len(bricks))
    carriers = _sample(bricks, n_power)
    types = _sample(POWERUP_TYPES, min(n_power, len(POWERUP_TYPES)))
    for brick, ptype in zip(carriers, types):
        brick["power"] = ptype

    return bricks

def draw_bricks(bricks):
    for b in bricks:
        if not b["alive"]:
            continue
        if b["power"]:
            draw_rect(b["x"], b["y"], BRICK_W, BRICK_H, 1)
        else:
            draw_rect_outline(b["x"], b["y"], BRICK_W, BRICK_H, 1)

BOMB_RADIUS = 1  # cells in each direction -> up to a 3x3 block centred on the hit brick
BOMB_JINGLE = [(500, 40), (350, 40), (220, 90)]

def bomb_explode(bricks, center_col, center_row):
    cleared = 0
    for b in bricks:
        if not b["alive"]:
            continue
        if abs(b["col"] - center_col) <= BOMB_RADIUS and abs(b["row"] - center_row) <= BOMB_RADIUS:
            b["alive"] = False
            cleared += 1
    return cleared


# ==============================
# Paddle / ball helpers
# ==============================

def hit_offset(ball, paddle_x, paddle_w):
    """-1.0 (left edge) .. 0 (centre) .. +1.0 (right edge) of where the ball struck the paddle."""
    paddle_center = paddle_x + paddle_w / 2
    ball_center    = ball["x"] + BALL_SIZE / 2
    offset = (ball_center - paddle_center) / (paddle_w / 2)
    return max(-1.0, min(1.0, offset))

def spawn_ball(speed):
    x = W // 2 - BALL_SIZE // 2
    y = PADDLE_Y - BALL_SIZE - 2
    return {
        "x": float(x), "y": float(y),
        "dx": random.choice([-1, 1]) * speed * 0.6,
        "dy": -speed,
        "base_speed": speed,
        "bomb": False,
    }

def clone_ball(ball):
    """Used by split_ball/multiball — mirrors the trajectory so clones
    diverge instead of overlapping exactly."""
    dx = -ball["dx"]
    if dx == 0:
        dx = random.choice([-1, 1]) * ball["base_speed"] * 0.5
    return {
        "x": ball["x"], "y": ball["y"],
        "dx": dx,
        "dy": ball["dy"] + (random.random() - 0.5) * 0.6,
        "base_speed": ball["base_speed"],
        "bomb": False,
    }


# ==============================
# Timed effect slots
# Each slot name owns at most one active effect; setting a slot replaces
# whatever was there. Different slots run independently/simultaneously.
# ==============================

def set_effect(effects, slot, value, duration_ms):
    effects[slot] = {"value": value, "expire": time.ticks_add(time.ticks_ms(), duration_ms)}

def tick_effects(effects):
    now = time.ticks_ms()
    for slot in list(effects.keys()):
        if time.ticks_diff(effects[slot]["expire"], now) <= 0:
            del effects[slot]

def effect_value(effects, slot, default=None):
    eff = effects.get(slot)
    return eff["value"] if eff else default


# ==============================
# Powerups
# ==============================

EXTRA_LIFE_CAP   = 9
SPLIT_BALL_COUNT = 2
MULTIBALL_COUNT  = 10
SPEED_EFFECT_MS  = 5000
SPEED_UP_MULT    = 2.0
SLOW_DOWN_MULT   = 0.5
POWER_BALL_MS    = 5000

# Each handler takes a `ctx` dict: {"effects": ..., "balls": ..., "lives": ...}.
# "effects"/"balls" are mutated in place; "lives" is a plain int so the
# caller re-reads ctx["lives"] afterwards to pick up any change.

def _apply_extra_life(ctx):
    ctx["lives"] = min(EXTRA_LIFE_CAP, ctx["lives"] + 1)
    sound.play_jing(sound.HIGH_SCORE)

def _apply_split_ball(ctx):
    balls = ctx["balls"]
    while len(balls) < SPLIT_BALL_COUNT and balls:
        balls.append(clone_ball(balls[0]))
    sound.play_jing(sound.POWERUP)

def _apply_multiball(ctx):
    balls = ctx["balls"]
    while len(balls) < MULTIBALL_COUNT and balls:
        balls.append(clone_ball(random.choice(balls)))
    sound.play_jing(sound.POWERUP)

def _apply_bomb_ball(ctx):
    for ball in ctx["balls"]:
        ball["bomb"] = True
    sound.play_jing(sound.POWERUP)

def _apply_speed_up(ctx):
    set_effect(ctx["effects"], "ball_speed", SPEED_UP_MULT, SPEED_EFFECT_MS)
    sound.play_jing(sound.POWERUP)

def _apply_slow_down(ctx):
    set_effect(ctx["effects"], "ball_speed", SLOW_DOWN_MULT, SPEED_EFFECT_MS)
    sound.play_jing(sound.POWERUP)

def _apply_large_paddle(ctx):
    set_effect(ctx["effects"], "paddle_size", "large", PADDLE_EFFECT_MS)
    sound.play_jing(sound.POWERUP)

def _apply_small_paddle(ctx):
    set_effect(ctx["effects"], "paddle_size", "small", PADDLE_EFFECT_MS)
    sound.play_jing(sound.POWERUP)

def _apply_power_ball(ctx):
    set_effect(ctx["effects"], "power_ball", True, POWER_BALL_MS)
    sound.play_jing(sound.POWERUP)

def _apply_stub(name, ctx):
    # Fallback for any future POWERUP_TYPES entry added without a handler yet.
    sound.play_jing(sound.POWERUP)

POWERUP_EFFECTS = {
    "extra_life":   _apply_extra_life,
    "split_ball":   _apply_split_ball,
    "multiball":    _apply_multiball,
    "bomb_ball":    _apply_bomb_ball,
    "speed_up":     _apply_speed_up,
    "slow_down":    _apply_slow_down,
    "large_paddle": _apply_large_paddle,
    "small_paddle": _apply_small_paddle,
    "power_ball":   _apply_power_ball,
}

def trigger_powerup(name, ctx):
    fn = POWERUP_EFFECTS.get(name)
    if fn:
        fn(ctx)
    else:
        _apply_stub(name, ctx)

def current_paddle_w(effects):
    size = effect_value(effects, "paddle_size")
    if size == "large":
        return int(PADDLE_W * LARGE_PADDLE_MULT)
    if size == "small":
        return int(PADDLE_W * SMALL_PADDLE_MULT)
    return PADDLE_W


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
        level = 1
        level_ball_speed = BALL_SPEED_BASE
        end_session = False

        while True:  # LEVEL — rebuilds the brick grid each level, keeps score/lives
            bricks  = build_level(level)
            effects = {}
            paddle_x = (W - PADDLE_W) // 2
            balls = [spawn_ball(level_ball_speed)]
            down_held_since = 0

            while True:  # FRAME
                now = time.ticks_ms()
                held_d = buttons.down()

                # DOWN: hold ~1s = quit to menu
                if held_d:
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

                tick_effects(effects)
                paddle_w = current_paddle_w(effects)
                paddle_x = max(0, min(W - paddle_w, paddle_x))

                # paddle movement
                if buttons.left():
                    paddle_x = max(0, paddle_x - PADDLE_SPEED)
                if buttons.right():
                    paddle_x = min(W - paddle_w, paddle_x + PADDLE_SPEED)

                # --- balls ---
                speed_mult = effect_value(effects, "ball_speed", 1.0)
                power_through = effect_value(effects, "power_ball")
                for ball in balls:
                    ball["x"] += ball["dx"] * speed_mult
                    ball["y"] += ball["dy"] * speed_mult

                    # walls
                    if ball["x"] <= 0 or ball["x"] >= W - BALL_SIZE:
                        ball["x"] = max(0, min(W - BALL_SIZE, ball["x"]))
                        ball["dx"] = -ball["dx"]
                        sound.play_tone(800, 40)
                    if ball["y"] <= 0:
                        ball["y"] = 0
                        ball["dy"] = -ball["dy"]
                        sound.play_tone(800, 40)

                    # paddle (edge deflection — same rule as Pong: centre hit
                    # reverts to base_speed, edge hits deflect harder + faster)
                    if ball["dy"] > 0 and ball["y"] + BALL_SIZE >= PADDLE_Y and ball["y"] <= PADDLE_Y + PADDLE_H:
                        if ball["x"] + BALL_SIZE >= paddle_x and ball["x"] <= paddle_x + paddle_w:
                            ball["y"] = PADDLE_Y - BALL_SIZE
                            offset = hit_offset(ball, paddle_x, paddle_w)
                            ball["dx"] = offset * EDGE_DEFLECTION + (random.random() - 0.5) * 0.4
                            speed = min(BALL_SPEED_MAX, ball["base_speed"] + abs(offset) * EDGE_SPEED_BOOST)
                            ball["dy"] = -speed
                            sound.play_tone(800, 40)

                    # bricks — compare overlap depth on each axis to pick the bounce axis
                    for b in bricks:
                        if not b["alive"]:
                            continue
                        if (ball["x"] < b["x"] + BRICK_W and ball["x"] + BALL_SIZE > b["x"]
                                and ball["y"] < b["y"] + BRICK_H and ball["y"] + BALL_SIZE > b["y"]):
                            b["alive"] = False
                            score += 10

                            if power_through:
                                # power_ball — drills straight through, no bounce
                                sound.play_tone(300 + b["row"] * 15, 25)
                            else:
                                ball_cx = ball["x"] + BALL_SIZE / 2
                                ball_cy = ball["y"] + BALL_SIZE / 2
                                brick_cx = b["x"] + BRICK_W / 2
                                brick_cy = b["y"] + BRICK_H / 2
                                overlap_x = (BALL_SIZE + BRICK_W) / 2 - abs(ball_cx - brick_cx)
                                overlap_y = (BALL_SIZE + BRICK_H) / 2 - abs(ball_cy - brick_cy)
                                if overlap_x < overlap_y:
                                    ball["dx"] = -ball["dx"]
                                else:
                                    ball["dy"] = -ball["dy"]

                                if ball.get("bomb"):
                                    score += bomb_explode(bricks, b["col"], b["row"]) * 10
                                    ball["bomb"] = False
                                    sound.play_jing(BOMB_JINGLE)
                                else:
                                    sound.play_tone(300 + b["row"] * 15, 25)

                            if b["power"]:
                                ctx = {"effects": effects, "balls": balls, "lives": lives}
                                trigger_powerup(b["power"], ctx)
                                lives = ctx["lives"]
                                paddle_w = current_paddle_w(effects)
                                show_powerup_flash(b["power"], bricks, paddle_x, paddle_w, balls, lives, score)
                                time.sleep_ms(300)
                            break

                balls = [ball for ball in balls if ball["y"] <= H]

                if not balls:
                    lives -= 1
                    sound.play_tone(150, 200)
                    if lives <= 0:
                        sound.play_blocking(sound.GAME_OVER)
                        action = game_over_screen(score)
                        if action == "menu":
                            return
                        end_session = True
                        break  # restart — SESSION loop reinitializes
                    balls = [spawn_ball(level_ball_speed)]

                # level clear
                if all(not b["alive"] for b in bricks):
                    level += 1
                    level_ball_speed = min(BALL_SPEED_MAX, level_ball_speed + BALL_SPEED_LEVEL_STEP)
                    sound.play_blocking(sound.LEVEL_UP)
                    show_banner(["LEVEL %d" % level])
                    time.sleep(0.8)
                    break  # next level — LEVEL loop reinitializes, score/lives kept

                # --- system checks ---
                sound.update()
                idle.temp_tick(oled)
                idle.clock_tick(oled, buttons)
                # ---------------------

                # --- draw ---
                draw_scene(bricks, paddle_x, paddle_w, balls, lives, score)
                oled.show()

                time.sleep_ms(15)

            if end_session:
                break  # back to SESSION loop — fresh score/lives/level
