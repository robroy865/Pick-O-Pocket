# games/Galaga.py
# Galaga-lite for pic-o-pocket
#
# Challenge Stage every 3rd level (no enemy bullets, scripted swoops, bonus
# for a perfect clear). Boss "capture-lite" beam costs a life but grants a
# temporary double-shot on your next life.
#
# Virtual screen: 64 wide x 128 tall (portrait)
# draw_pixel()/draw_hline()/draw_vline()/draw_rect() rotate onto the
# physical 128x64 display
#
# Controls:
#   LEFT/RIGHT     = move ship (hold)
#   UP (tap)       = fire
#   DOWN (tap)     = bomb (clears bullets + cancels divers)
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

_oled    = None
_buttons = None

def clamp(v, lo, hi):
    if v < lo: return lo
    if v > hi: return hi
    return v

def aabb(ax, ay, aw, ah, bx, by, bw, bh):
    return (ax < bx + bw and ax + aw > bx and ay < by + bh and ay + ah > by)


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


# Tiny 3x5 digit font for the HUD (oled.text isn't rotation-aware, so the
# score has to be drawn pixel-by-pixel like the rest of the scene)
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

def draw_hud(lives, bombs, double_shot, score):
    # lives as small pips, top-left
    for i in range(lives):
        ox = 2 + i * 5
        draw_pixel(ox,     2); draw_pixel(ox + 1, 2)
        draw_pixel(ox,     3); draw_pixel(ox + 1, 3)

    # bombs as small pips, row below lives
    for i in range(bombs):
        ox = 2 + i * 5
        draw_pixel(ox,     6); draw_pixel(ox + 1, 6)

    # double-shot indicator
    if double_shot:
        draw_pixel(W // 2,     2)
        draw_pixel(W // 2 + 1, 2)
        draw_pixel(W // 2,     3)

    # score, top-right
    digits = str(score)
    draw_number(W - 2 - len(digits) * 4, 2, score)


# ==============================
# Full-screen rotated text (banners / game over)
# Same 64x128 canvas -> 128x64 physical rotate trick used by the other
# portrait games (Tetris, Picoman, Space Invaders, Asteroids, Donkey Kong).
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
    scores.check_and_save("Galaga", score, _oled, _buttons, LANDSCAPE)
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
# Sprites (9x7 enemies, bug-like)
# ==============================
SHIP_W, SHIP_H = 9, 7
EN_W, EN_H = 9, 7
PB_W, PB_H = 1, 4  # player bullet
EB_W, EB_H = 1, 3  # enemy bullet

def draw_ship(x, y):
    draw_rect(x + 3, y, 3, 2, 1)
    draw_rect(x + 1, y + 2, 7, 3, 1)
    draw_rect(x, y + 5, 9, 2, 1)
    draw_pixel(x + 2, y + 6, 0)
    draw_pixel(x + 6, y + 6, 0)

def _draw_sprite_9x7(x, y, rows):
    for ry in range(7):
        bits = rows[ry]
        for rx in range(9):
            if bits & (1 << (8 - rx)):
                draw_pixel(x + rx, y + ry, 1)

BEE_A = [
    0b001111100,
    0b011000110,
    0b111101111,
    0b011111110,
    0b001011100,
    0b010111010,
    0b100000001,
]
BEE_B = [
    0b001111100,
    0b110000011,
    0b111101111,
    0b011111110,
    0b010111010,
    0b001011100,
    0b100000001,
]
BOSS_A = [
    0b011111110,
    0b111000111,
    0b111111111,
    0b011111110,
    0b110111011,
    0b110000011,
    0b010000010,
]
BOSS_B = [
    0b011111110,
    0b111000111,
    0b111111111,
    0b011111110,
    0b110000011,
    0b110111011,
    0b010000010,
]

def draw_enemy(x, y, etype, anim_phase):
    if etype == 1:
        rows = BOSS_B if anim_phase else BOSS_A
    else:
        rows = BEE_B if anim_phase else BEE_A
    _draw_sprite_9x7(x, y, rows)

def draw_player_bullet(x, y):
    draw_vline(x, y, PB_H, 1)

def draw_enemy_bullet(x, y):
    draw_vline(x, y, EB_H, 1)

def draw_beam(x_center, y_top, y_bottom):
    # thin "tractor beam" look
    draw_vline(x_center, y_top, max(1, y_bottom - y_top), 1)
    draw_vline(x_center - 1, y_top + 3, max(1, y_bottom - y_top - 6), 1)


# ==============================
# Formation layout
# ==============================
PLAY_TOP = 12
SHIP_Y = H - SHIP_H - 3

FORMATION_COLS = 6
FORMATION_ROWS = 3
SP_X = 2
SP_Y = 8

FORM_W = FORMATION_COLS * EN_W + (FORMATION_COLS - 1) * SP_X
FORM_H = FORMATION_ROWS * EN_H + (FORMATION_ROWS - 1) * SP_Y

def make_wave(level):
    enemies = []
    for r in range(FORMATION_ROWS):
        for c in range(FORMATION_COLS):
            etype = 0
            hp = 1
            if level >= 3 and r == 0 and (c % 2 == 0):
                etype = 1
                hp = 2
            enemies.append({
                "r": r, "c": c,
                "alive": True,
                "type": etype,
                "hp": hp,
                "state": "form",    # form | dive | return | beam
                "x": 0, "y": 0,
                "vx": 0, "vy": 0,
                "home_x": 0, "home_y": 0,
                "phase": random.randint(0, 255),
                "next_shot": time.ticks_ms() + random.randint(400, 1200),
                "beam_t": 0,        # beam timer
                "script": 0,        # used by challenge stage patterns
            })
    return enemies

def compute_home(form_x, form_y, e):
    x = form_x + e["c"] * (EN_W + SP_X)
    y = form_y + e["r"] * (EN_H + SP_Y)
    return x, y


# ==============================
# Behaviors
# ==============================
def max_divers(level):
    if level <= 2: return 1
    if level <= 5: return 2
    return 3

def dive_interval_ms(level):
    return max(750, 1700 - level * 120)

def form_step_ms(level):
    return max(70, 130 - level * 5)

def pick_diver(enemies):
    cands = [e for e in enemies if e["alive"] and e["state"] == "form"]
    if not cands:
        return None
    cands.sort(key=lambda z: z["r"])
    pool = cands[:min(10, len(cands))]
    return random.choice(pool)

def start_dive(e, ship_x):
    e["state"] = "dive"
    target_x = ship_x + SHIP_W // 2
    dx = target_x - (e["home_x"] + EN_W // 2)
    vx = clamp(dx // 10, -3, 3)
    if vx == 0 and dx != 0:
        vx = 1 if dx > 0 else -1
    e["vx"] = vx
    e["vy"] = 2
    e["beam_t"] = 0

def step_diver(e, tick, level):
    wob = ((tick + e["phase"]) & 31)
    if wob < 8:
        e["x"] += e["vx"] + 1
    elif wob < 16:
        e["x"] += e["vx"]
    elif wob < 24:
        e["x"] += e["vx"] - 1
    else:
        e["x"] += e["vx"]

    e["y"] += e["vy"] + (1 if level >= 6 else 0)

    if e["x"] < -3:
        e["x"] = -3
        e["vx"] = abs(e["vx"])
    elif e["x"] > W - EN_W + 3:
        e["x"] = W - EN_W + 3
        e["vx"] = -abs(e["vx"])

    if e["y"] >= H - 26:
        e["state"] = "return"

def step_return(e):
    hx, hy = e["home_x"], e["home_y"]
    dx = hx - e["x"]
    dy = hy - e["y"]

    if dx > 0: e["x"] += 1
    elif dx < 0: e["x"] -= 1

    if dy > 0: e["y"] += 2
    elif dy < 0: e["y"] -= 2

    if abs(dx) <= 1 and abs(dy) <= 2:
        e["x"] = hx
        e["y"] = hy
        e["state"] = "form"

# Enemy shooting tuning
def enemy_shot_interval_ms(level, etype, diving):
    base = 1400 if not diving else 900
    if etype == 1:
        base -= 220
    base -= level * 40
    return max(350, base)

def can_enemy_shoot(e, ship_x):
    ex = int(e["x"]) + EN_W // 2
    px = ship_x + SHIP_W // 2
    dx = abs(px - ex)
    if e["state"] == "form":
        return dx <= 4
    return dx <= 10


# ==============================
# Challenge Stage
# ==============================
def is_challenge_stage(level):
    return (level % 3) == 0

def init_challenge(enemies):
    # Give each enemy a scripted phase offset so they "take turns" swooping.
    order = 0
    for e in enemies:
        if not e["alive"]:
            continue
        e["script"] = order
        order += 1

def challenge_should_launch(e, t_ms):
    # Launch in staggered groups, every ~350ms start another enemy
    launch_at = e["script"] * 350
    return t_ms >= launch_at and e["state"] == "form"

def step_challenge_dive(e, tick):
    # tighter "show off" swoop pattern, always returns
    wob = ((tick + e["phase"]) & 31)
    if wob < 8:
        e["x"] += 2
    elif wob < 16:
        e["x"] += 1
    elif wob < 24:
        e["x"] -= 1
    else:
        e["x"] -= 2
    e["y"] += 2
    if e["y"] >= H - 22:
        e["state"] = "return"


# ==============================
# Entry point
# ==============================

def run(oled, buttons):
    global _oled, _buttons
    _oled    = oled
    _buttons = buttons

    while True:  # SESSION — fresh game; restarts here on retry
        score = 0
        level = 1
        lives = 3
        bombs = 2

        # capture-lite powerup: if True, next life has double-shot until you die again
        double_shot = False

        def bullets_cap():
            return 4 if double_shot else 2

        ship_x = (W - SHIP_W) // 2
        player_bullets = []
        enemy_bullets = []

        enemies = make_wave(level)

        form_x = (W - FORM_W) // 2
        form_y = PLAY_TOP
        dir_x = 1

        prev_up = False
        prev_down = False
        down_held_since = 0

        last_lr = time.ticks_ms()
        last_form = time.ticks_ms()
        last_dive = time.ticks_ms()
        last_anim = time.ticks_ms()
        anim_phase = 0
        tick = 0
        invuln_until = 0

        def lr_cd():
            return 45

        show_banner(["READY", "", "TAP UP", "TO FIRE"])
        time.sleep(0.6)

        challenge = False
        challenge_start_ms = 0

        quit_to_menu = False

        while True:  # FRAME
            now = time.ticks_ms()
            tick = (tick + 1) & 0xFFFF

            if time.ticks_diff(now, last_anim) > 160:
                last_anim = now
                anim_phase ^= 1

            held_up   = buttons.up()
            held_down = buttons.down()
            held_l    = buttons.left()
            held_r    = buttons.right()

            pressed_up   = held_up and not prev_up
            pressed_down = held_down and not prev_down

            # ship move
            if time.ticks_diff(now, last_lr) > lr_cd():
                if held_l:
                    ship_x -= 2
                    last_lr = now
                elif held_r:
                    ship_x += 2
                    last_lr = now
            ship_x = clamp(ship_x, 0, W - SHIP_W)

            # fire (tap) - double-shot if powerup
            if pressed_up:
                if len(player_bullets) < bullets_cap():
                    cx = ship_x + SHIP_W // 2
                    if double_shot:
                        player_bullets.append({"x": cx - 2, "y": SHIP_Y - 2})
                        if len(player_bullets) < bullets_cap():
                            player_bullets.append({"x": cx + 2, "y": SHIP_Y - 2})
                    else:
                        player_bullets.append({"x": cx, "y": SHIP_Y - 2})
                    sound.play_tone(1000, 12)

            # bomb (tap)
            if pressed_down and bombs > 0:
                bombs -= 1
                player_bullets.clear()
                enemy_bullets.clear()
                for e in enemies:
                    if e["alive"] and e["state"] in ("dive", "return", "beam"):
                        e["state"] = "form"
                        e["x"], e["y"] = e["home_x"], e["home_y"]
                        e["beam_t"] = 0
                sound.play_jing(sound.POWERUP)
                for _ in range(2):
                    oled.invert(1); sound.update(); time.sleep_ms(60)
                    oled.invert(0); sound.update(); time.sleep_ms(60)

            # DOWN: hold ~1s = quit to menu
            if held_down:
                if down_held_since == 0:
                    down_held_since = now
                elif time.ticks_diff(now, down_held_since) >= 1000:
                    while buttons.down():
                        time.sleep(0.01)
                    quit_to_menu = True
                    break  # FRAME — handled after the loop
            else:
                down_held_since = 0

            prev_up   = held_up
            prev_down = held_down

            # formation hover
            if time.ticks_diff(now, last_form) > form_step_ms(level):
                last_form = now
                form_x += dir_x
                if form_x < 0:
                    form_x = 0
                    dir_x = 1
                elif form_x > (W - FORM_W):
                    form_x = (W - FORM_W)
                    dir_x = -1

            # update homes + snap form enemies
            for e in enemies:
                if not e["alive"]:
                    continue
                hx, hy = compute_home(form_x, form_y, e)
                e["home_x"], e["home_y"] = hx, hy
                if e["state"] == "form":
                    e["x"], e["y"] = hx, hy

            # enter challenge stage
            if (not challenge) and is_challenge_stage(level):
                challenge = True
                challenge_start_ms = now
                init_challenge(enemies)
                player_bullets.clear()
                enemy_bullets.clear()
                sound.play_blocking(sound.POWERUP)
                show_banner(["CHALLNG", "STAGE", "", "BONUS!"])
                time.sleep(0.55)

            # start dives
            if challenge:
                tms = time.ticks_diff(now, challenge_start_ms)
                for e in enemies:
                    if not e["alive"]:
                        continue
                    if challenge_should_launch(e, tms):
                        e["state"] = "dive"
                        e["x"], e["y"] = e["home_x"], e["home_y"]
            else:
                diving_now = 0
                for e in enemies:
                    if e["alive"] and e["state"] in ("dive", "return", "beam"):
                        diving_now += 1

                if diving_now < max_divers(level) and time.ticks_diff(now, last_dive) > dive_interval_ms(level):
                    last_dive = now
                    diver = pick_diver(enemies)
                    if diver:
                        start_dive(diver, ship_x)

            # move bullets
            i = 0
            while i < len(player_bullets):
                b = player_bullets[i]
                b["y"] -= 3
                if b["y"] < 0:
                    player_bullets.pop(i)
                else:
                    i += 1

            j = 0
            while j < len(enemy_bullets):
                b = enemy_bullets[j]
                b["y"] += 2 + (1 if level >= 7 else 0)
                if b["y"] > H:
                    enemy_bullets.pop(j)
                else:
                    j += 1

            # move enemies (divers/return/beam)
            for e in enemies:
                if not e["alive"]:
                    continue

                if challenge:
                    if e["state"] == "dive":
                        step_challenge_dive(e, tick)
                    elif e["state"] == "return":
                        step_return(e)
                else:
                    if e["state"] == "dive":
                        # boss capture-lite: sometimes switch to beam when aligned near bottom
                        if e["type"] == 1 and e["beam_t"] == 0:
                            if int(e["y"]) > 68 and int(e["y"]) < 92:
                                ex = int(e["x"]) + EN_W // 2
                                px = ship_x + SHIP_W // 2
                                if abs(px - ex) <= 3 and (random.getrandbits(3) == 0):
                                    e["state"] = "beam"
                                    e["beam_t"] = 18  # frames
                        if e["state"] == "dive":
                            step_diver(e, tick, level)

                    elif e["state"] == "beam":
                        e["beam_t"] -= 1
                        if e["beam_t"] <= 0:
                            e["beam_t"] = 0
                            e["state"] = "return"
                    elif e["state"] == "return":
                        step_return(e)

            # enemy shooting (disabled during challenge)
            if (not challenge):
                if len(enemy_bullets) < 4 + (level // 3):
                    for e in enemies:
                        if not e["alive"]:
                            continue
                        if e["state"] == "beam":
                            continue
                        if time.ticks_diff(now, e["next_shot"]) >= 0:
                            diving = (e["state"] != "form")
                            if can_enemy_shoot(e, ship_x):
                                enemy_bullets.append({
                                    "x": int(e["x"]) + EN_W // 2,
                                    "y": int(e["y"]) + EN_H
                                })
                            e["next_shot"] = time.ticks_add(
                                now,
                                enemy_shot_interval_ms(level, e["type"], diving) + random.randint(0, 250)
                            )

            # player bullets hit enemies
            bi = 0
            while bi < len(player_bullets):
                b = player_bullets[bi]
                hit = False
                for e in enemies:
                    if not e["alive"]:
                        continue
                    if aabb(b["x"], b["y"], PB_W, PB_H, int(e["x"]), int(e["y"]), EN_W, EN_H):
                        player_bullets.pop(bi)
                        e["hp"] -= 1
                        if e["hp"] <= 0:
                            e["alive"] = False
                            score += 25 if e["type"] == 1 else 10
                            sound.play_tone(250 if e["type"] == 1 else 450, 30)
                        else:
                            score += 5
                            sound.play_tone(500, 15)
                        hit = True
                        break
                if not hit:
                    bi += 1

            # capture-lite beam hits player (boss only)
            life_lost = False
            if (not challenge) and (time.ticks_diff(invuln_until, now) < 0):
                captured = False
                for e in enemies:
                    if not e["alive"]:
                        continue
                    if e["state"] == "beam" and e["beam_t"] > 0:
                        bx = int(e["x"]) + EN_W // 2
                        if bx >= ship_x and bx <= ship_x + SHIP_W - 1:
                            if int(e["y"]) + EN_H < SHIP_Y + SHIP_H:
                                captured = True
                                break
                if captured:
                    lives -= 1
                    # grant double-shot for the next life
                    double_shot = True
                    life_lost = True

            # enemy bullets hit player
            if (not life_lost) and time.ticks_diff(invuln_until, now) < 0:
                k = 0
                while k < len(enemy_bullets):
                    ebull = enemy_bullets[k]
                    if aabb(ship_x, SHIP_Y, SHIP_W, SHIP_H, ebull["x"], ebull["y"], EB_W, EB_H):
                        enemy_bullets.pop(k)
                        lives -= 1
                        double_shot = False
                        life_lost = True
                        break
                    else:
                        k += 1

            # enemy collides with player
            if (not life_lost) and time.ticks_diff(invuln_until, now) < 0:
                for e in enemies:
                    if not e["alive"]:
                        continue
                    if e["state"] in ("dive", "return", "beam"):
                        if aabb(ship_x, SHIP_Y, SHIP_W, SHIP_H, int(e["x"]), int(e["y"]), EN_W, EN_H):
                            lives -= 1
                            double_shot = False
                            life_lost = True
                            break

            if life_lost:
                player_bullets.clear()
                enemy_bullets.clear()
                for ee in enemies:
                    if ee["alive"]:
                        ee["state"] = "form"
                        ee["x"], ee["y"] = ee["home_x"], ee["home_y"]
                        ee["beam_t"] = 0
                sound.play_tone(150, 200)
                for _ in range(2):
                    oled.invert(1); sound.update(); time.sleep_ms(70)
                    oled.invert(0); sound.update(); time.sleep_ms(70)
                invuln_until = time.ticks_add(now, 1200)
                ship_x = (W - SHIP_W) // 2

            if lives <= 0:
                break  # FRAME — death, handled after the loop

            # end of challenge stage
            if challenge:
                if all((not e["alive"]) for e in enemies):
                    score += 200 + level * 30
                    sound.play_blocking(sound.HIGH_SCORE)
                    show_banner(["PERFECT", "BONUS", "+%d" % (200 + level * 30)])
                    time.sleep(0.7)
                    challenge = False
                    level += 1
                    if bombs < 3:
                        bombs += 1
                    enemies = make_wave(level)
                    player_bullets.clear()
                    enemy_bullets.clear()
                    form_x = (W - FORM_W) // 2
                    dir_x = 1
                    show_banner(["LEVEL", str(level), "", "GO!"])
                    time.sleep(0.6)
                    continue

                # timeout after ~12 seconds even if not cleared
                if time.ticks_diff(now, challenge_start_ms) > 12000:
                    challenge = False
                    level += 1
                    if bombs < 3:
                        bombs += 1
                    enemies = make_wave(level)
                    player_bullets.clear()
                    enemy_bullets.clear()
                    form_x = (W - FORM_W) // 2
                    dir_x = 1
                    show_banner(["LEVEL", str(level), "", "GO!"])
                    time.sleep(0.6)
                    continue

            # normal wave clear
            if (not challenge) and all((not e["alive"]) for e in enemies):
                level += 1
                if bombs < 3:
                    bombs += 1
                sound.play_blocking(sound.LEVEL_UP)
                enemies = make_wave(level)
                player_bullets.clear()
                enemy_bullets.clear()
                form_x = (W - FORM_W) // 2
                dir_x = 1
                show_banner(["LEVEL", str(level), "", "GO!"])
                time.sleep(0.6)

            # --- system checks ---
            sound.update()
            idle.temp_tick(oled)
            idle.clock_tick(oled, buttons)
            # ---------------------

            # --- draw ---
            oled.fill(0)
            draw_hline(0, 9, W, 1)

            for e in enemies:
                if not e["alive"]:
                    continue
                draw_enemy(int(e["x"]), int(e["y"]), e["type"], anim_phase)
                if e["state"] == "beam" and e["beam_t"] > 0:
                    bx = int(e["x"]) + EN_W // 2
                    draw_beam(bx, int(e["y"]) + EN_H, SHIP_Y + SHIP_H)

            for b in player_bullets:
                draw_player_bullet(b["x"], b["y"])

            if not challenge:
                for b in enemy_bullets:
                    draw_enemy_bullet(b["x"], b["y"])

            if time.ticks_diff(invuln_until, now) < 0 or (tick & 2) == 0:
                draw_ship(ship_x, SHIP_Y)

            draw_hud(lives, bombs, double_shot, score)

            oled.show()
            time.sleep_ms(16)

        if quit_to_menu:
            action = game_over_screen(score)
        else:
            sound.play_blocking(sound.GAME_OVER)
            action = game_over_screen(score)

        if action == "menu":
            return
        # "restart" — SESSION loop reinitializes
