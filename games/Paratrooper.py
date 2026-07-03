# games/Paratrooper.py
# Paratrooper for pic-o-pocket — landscape 128x64
#
# Helicopters fly across the screen dropping paratroopers.
# Rotate the gun with LEFT/RIGHT, shoot with UP.
# 4 troopers landed on either side of the gun = game over.
#
# Controls:
#   LEFT/RIGHT  = start the barrel sweeping that way — it keeps sweeping on
#                 its own until you fire, hit the arc limit, or press the
#                 other direction
#   UP          = fire (stops the sweep, rate limited)
#   Hold DOWN ~1s = quit to menu

LANDSCAPE = True

import time
import math
import random
from system import idle
import system.sound as sound

# ==============================
# Constants
# ==============================

WIDTH  = 128
HEIGHT = 64

GUN_X    = WIDTH // 2
GROUND_Y = 57
SCORE_Y  = 59   # top row of the tiny HUD digits, sized to match Picoman's

MAX_LANDED = 4

# Turret geometry — half scale
PEDESTAL_W = 7
PEDESTAL_H = 5
MOUNT_W    = 4
MOUNT_H    = 3
PEDESTAL_TOP    = GROUND_Y - PEDESTAL_H
MOUNT_TOP       = PEDESTAL_TOP - MOUNT_H
BARREL_LEN      = 5
BARREL_PIVOT_Y  = MOUNT_TOP

ANGLE_MIN    = math.radians(10)    # 80 deg right of vertical
ANGLE_MAX    = math.radians(170)   # 80 deg left of vertical
ROTATE_STEP  = math.radians(4)

# Bullets
BULLET_SPEED     = 4.0
FIRE_COOLDOWN_MS = 250

# Helicopters — all fly on a single line near the top
HELI_W  = 9
HELI_H  = 5
HELI_Y  = 4

HELI_SPEED_START = 0.6
HELI_SPEED_MAX   = 0.8
HELI_SPEED_STEP  = 0.1
MAX_HELIS_CAP    = 2

DROP_INTERVAL_START = 8000   # ms
DROP_INTERVAL_MIN   = 4000   # ms
DROP_INTERVAL_STEP  = 100    # ms

DIFFICULTY_INTERVAL_MS = 20000

# Troopers
SOLDIER_W = 4
SOLDIER_H = 5
CHUTE_W   = 9
CHUTE_H   = 8

FALL_SPEED     = 0.4
PLUMMET_SPEED  = 2.0

DEATH_MARKER_MS = 400   # how long the skull flashes at a death
HELI_BLAST_MS   = 200   # how long a downed helicopter's spark flashes
HELI_BLAST_R    = 4     # max spark radius — smaller than the cannon's blast (radius 12)

# ==============================
# Sprites
# ==============================

MOUNT = [
    " 11 ",
    "1111",
    "1111",
]

SOLDIER = [
    " 11 ",
    "1111",
    " 11 ",
    "1  1",
    "1  1",
]

CHUTE = [
    "  11111  ",
    " 1111111 ",
    "111111111",
    "111111111",
    "1       1",
    " 1     1 ",
    "  1   1  ",
    "   1 1   ",
]

SKULL = [
    " 111 ",
    "11111",
    "1 1 1",
    "11111",
    " 1 1 ",
]

# Tiny 3x5 digit font — same size as the score HUD in Picoman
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


def _blit(sprite, x, y):
    for ry, row in enumerate(sprite):
        for rx, ch in enumerate(row):
            if ch == "1":
                _oled.pixel(x + rx, y + ry, 1)


# ==============================
# Module-level state
# (reset on every new game)
# ==============================

_oled    = None
_buttons = None

gun_angle  = math.pi / 2
rotate_dir = 0   # 0 = stopped, 1 = sweeping left (CCW), -1 = sweeping right (CW)

bullets       = []
helicopters   = []
troopers      = []
death_markers = []
heli_blasts   = []

landed_left  = []   # x positions of troopers landed left of the gun
landed_right = []   # x positions of troopers landed right of the gun

score = 0

heli_speed       = HELI_SPEED_START
max_helis        = 1
drop_interval_ms = DROP_INTERVAL_START

next_heli_spawn      = 0
last_difficulty_time = 0
last_shot_time       = 0


# ==============================
# Drawing helpers
# ==============================

def _barrel_tip():
    tip_x = GUN_X + math.cos(gun_angle) * BARREL_LEN
    tip_y = BARREL_PIVOT_Y - math.sin(gun_angle) * BARREL_LEN
    return tip_x, tip_y


def _draw_ground():
    _oled.hline(0, GROUND_Y, WIDTH, 1)


def _draw_turret():
    _oled.fill_rect(GUN_X - PEDESTAL_W // 2, PEDESTAL_TOP, PEDESTAL_W, PEDESTAL_H, 1)
    _blit(MOUNT, GUN_X - MOUNT_W // 2, MOUNT_TOP)
    tip_x, tip_y = _barrel_tip()
    _oled.line(GUN_X, MOUNT_TOP, int(tip_x), int(tip_y), 1)


def _draw_heli(x, y, direction):
    x = int(x)
    _oled.hline(x, y, HELI_W, 1)
    _oled.vline(x + HELI_W // 2, y, 2, 1)
    _oled.fill_rect(x + 2, y + 2, HELI_W - 4, 2, 1)
    tail_x = x - 3 if direction == 1 else x + HELI_W
    _oled.hline(tail_x, y + 2, 3, 1)
    _oled.hline(x + 1, y + 4, HELI_W - 2, 1)


def _draw_helicopters():
    for h in helicopters:
        _draw_heli(h["x"], h["y"], h["dir"])


def _draw_troopers():
    for t in troopers:
        if t["state"] == "falling":
            _blit(CHUTE, int(t["x"]) - 2, int(t["y"]) - CHUTE_H)
        _blit(SOLDIER, int(t["x"]), int(t["y"]))


def _draw_landed(left_xs, right_xs):
    # Landed troopers stand exactly where they touched down — no slotting
    # them into place next to the gun until the march sequence fires.
    for x in left_xs:
        _blit(SOLDIER, int(x), GROUND_Y - SOLDIER_H)
    for x in right_xs:
        _blit(SOLDIER, int(x), GROUND_Y - SOLDIER_H)


def _draw_bullets():
    for b in bullets:
        _oled.pixel(int(b["x"]), int(b["y"]), 1)


def _draw_death_markers():
    for m in death_markers:
        _blit(SKULL, int(m["x"]), int(m["y"]))


def _draw_heli_blasts():
    now = time.ticks_ms()
    for e in heli_blasts:
        frac   = max(0, time.ticks_diff(e["expire"], now)) / HELI_BLAST_MS
        radius = 1 + HELI_BLAST_R * frac
        for _ in range(6):
            ang = random.uniform(0, 2 * math.pi)
            r   = random.uniform(0, radius)
            _oled.pixel(int(e["x"] + math.cos(ang) * r), int(e["y"] + math.sin(ang) * r), 1)


def _draw_hud():
    digits = str(score)
    x = WIDTH - 2 - len(digits) * 4
    for i, ch in enumerate(digits):
        _blit(_DIGITS[int(ch)], x + i * 4, SCORE_Y)


def _draw_all():
    _oled.fill(0)
    _draw_ground()
    _draw_turret()
    _draw_landed(landed_left, landed_right)
    _draw_helicopters()
    _draw_troopers()
    _draw_bullets()
    _draw_death_markers()
    _draw_heli_blasts()
    _draw_hud()
    _oled.show()


# ==============================
# Update helpers
# ==============================

def _update_gun():
    # A tap of LEFT/RIGHT starts the barrel sweeping that way; it keeps
    # sweeping on its own every frame until _fire_bullet's caller stops it,
    # it hits an arc limit (below), or the other direction is pressed.
    global gun_angle, rotate_dir

    if _buttons.left():
        rotate_dir = 1
    if _buttons.right():
        rotate_dir = -1

    if rotate_dir != 0:
        gun_angle += rotate_dir * ROTATE_STEP
        if gun_angle >= ANGLE_MAX:
            gun_angle  = ANGLE_MAX
            rotate_dir = 0
        elif gun_angle <= ANGLE_MIN:
            gun_angle  = ANGLE_MIN
            rotate_dir = 0


def _spawn_death(x, y):
    death_markers.append({
        "x": x,
        "y": y,
        "expire": time.ticks_add(time.ticks_ms(), DEATH_MARKER_MS),
    })


def _update_death_markers():
    global death_markers
    now = time.ticks_ms()
    death_markers = [m for m in death_markers if time.ticks_diff(m["expire"], now) > 0]


def _spawn_heli_blast(x, y):
    heli_blasts.append({
        "x": x,
        "y": y,
        "expire": time.ticks_add(time.ticks_ms(), HELI_BLAST_MS),
    })


def _update_heli_blasts():
    global heli_blasts
    now = time.ticks_ms()
    heli_blasts = [e for e in heli_blasts if time.ticks_diff(e["expire"], now) > 0]


def _fire_bullet():
    tip_x, tip_y = _barrel_tip()
    bullets.append({
        "x":  tip_x,
        "y":  tip_y,
        "dx": math.cos(gun_angle) * BULLET_SPEED,
        "dy": -math.sin(gun_angle) * BULLET_SPEED,
    })
    sound.play_tone(950, 15)


def _update_bullets():
    global bullets, score
    survivors = []
    for b in bullets:
        b["x"] += b["dx"]
        b["y"] += b["dy"]

        if b["x"] < 0 or b["x"] >= WIDTH or b["y"] < 0 or b["y"] >= HEIGHT:
            continue

        hit = False

        for h in helicopters:
            if h["x"] <= b["x"] <= h["x"] + HELI_W and h["y"] <= b["y"] <= h["y"] + HELI_H:
                helicopters.remove(h)
                _spawn_heli_blast(h["x"] + HELI_W // 2, h["y"] + HELI_H // 2)
                score += 2
                sound.play_jing([(600, 40), (400, 40), (250, 60)])
                hit = True
                break

        if hit:
            continue

        for t in troopers:
            if t["state"] == "falling":
                chute_x = t["x"] - 2
                chute_y = t["y"] - CHUTE_H
                if chute_x <= b["x"] <= chute_x + CHUTE_W and chute_y <= b["y"] < t["y"]:
                    t["state"] = "plummeting"
                    sound.play_tone(700, 25)
                    hit = True
                    break

            if t["x"] <= b["x"] <= t["x"] + SOLDIER_W and t["y"] <= b["y"] <= t["y"] + SOLDIER_H:
                troopers.remove(t)
                _spawn_death(t["x"], t["y"])
                score += 1
                sound.play_tone(500, 40)
                hit = True
                break

        if hit:
            continue

        survivors.append(b)

    bullets = survivors


def _spawn_helicopter():
    direction = random.choice([1, -1])
    x = -HELI_W if direction == 1 else WIDTH
    helicopters.append({
        "x": float(x),
        "y": HELI_Y,
        "dir": direction,
        "next_drop": time.ticks_add(time.ticks_ms(), random.randint(800, 1800)),
    })


def _update_helicopters():
    global helicopters, next_heli_spawn
    now = time.ticks_ms()
    survivors = []

    for h in helicopters:
        h["x"] += h["dir"] * heli_speed

        if -HELI_W <= h["x"] <= WIDTH:
            if time.ticks_diff(now, h["next_drop"]) >= 0:
                troopers.append({
                    "x": h["x"] + HELI_W // 2 - SOLDIER_W // 2,
                    "y": float(h["y"] + HELI_H),
                    "state": "falling",
                })
                h["next_drop"] = time.ticks_add(now, drop_interval_ms + random.randint(-300, 300))
            survivors.append(h)

    helicopters = survivors

    if len(helicopters) < max_helis and time.ticks_diff(now, next_heli_spawn) >= 0:
        _spawn_helicopter()
        next_heli_spawn = time.ticks_add(now, random.randint(1500, 3000))


def _resolve_landing_x(x, existing, push_dir):
    # Nudge a new landing spot away from the gun, one trooper-width at a
    # time, until it no longer overlaps anyone already standing there.
    while any(abs(x - ex) < SOLDIER_W for ex in existing):
        x += push_dir * (SOLDIER_W + 1)
    return x


def _update_troopers():
    global troopers, score
    survivors = []

    for t in troopers:
        t["y"] += FALL_SPEED if t["state"] == "falling" else PLUMMET_SPEED

        if t["y"] + SOLDIER_H >= GROUND_Y:
            if t["state"] == "falling":
                if t["x"] < GUN_X:
                    landed_left.append(_resolve_landing_x(t["x"], landed_left, -1))
                else:
                    landed_right.append(_resolve_landing_x(t["x"], landed_right, 1))
                sound.play_tone(150, 50)
            else:
                _spawn_death(t["x"], t["y"])
                score += 1
                sound.play_tone(300, 40)
            continue

        survivors.append(t)

    troopers = survivors


def _check_plummet_collisions():
    # A plummeting (chute-less) trooper kills any falling trooper it passes
    # through in mid-air — and dies itself in the impact.
    global troopers
    dead_ids = set()
    plummeting = [t for t in troopers if t["state"] == "plummeting"]
    falling    = [t for t in troopers if t["state"] == "falling"]

    for p in plummeting:
        if id(p) in dead_ids:
            continue
        for t in falling:
            if id(t) in dead_ids:
                continue
            if abs(t["x"] - p["x"]) < SOLDIER_W and abs(t["y"] - p["y"]) < SOLDIER_H:
                dead_ids.add(id(p))
                dead_ids.add(id(t))
                _spawn_death(p["x"], p["y"])
                _spawn_death(t["x"], t["y"])
                sound.play_tone(200, 40)
                break

    if dead_ids:
        troopers = [t for t in troopers if id(t) not in dead_ids]


def _update_difficulty():
    global heli_speed, max_helis, drop_interval_ms, last_difficulty_time
    now = time.ticks_ms()
    if time.ticks_diff(now, last_difficulty_time) >= DIFFICULTY_INTERVAL_MS:
        last_difficulty_time = now
        heli_speed = min(HELI_SPEED_MAX, heli_speed + HELI_SPEED_STEP)
        drop_interval_ms = max(DROP_INTERVAL_MIN, drop_interval_ms - DROP_INTERVAL_STEP)
        if max_helis < MAX_HELIS_CAP:
            max_helis += 1


# ==============================
# Game-over sequence
# ==============================

def _play_game_over_sequence(side):
    start_positions = list(landed_left) if side == "left" else list(landed_right)

    target_x = GUN_X - SOLDIER_W // 2
    STEPS = 10

    # March phase — everything else on screen stays visible (frozen), only
    # the side that just hit 4 troopers animates toward the gun, starting
    # from wherever each of them actually landed. Nothing is actually
    # cleared away until the explosion below.
    for step in range(1, STEPS + 1):
        _oled.fill(0)
        _draw_ground()
        _draw_turret()
        _draw_helicopters()
        _draw_troopers()
        _draw_bullets()
        _draw_death_markers()
        _draw_heli_blasts()

        if side == "left":
            _draw_landed([], landed_right)
        else:
            _draw_landed(landed_left, [])

        for x0 in start_positions:
            nx = x0 + (target_x - x0) * step / STEPS
            _blit(SOLDIER, int(nx), GROUND_Y - SOLDIER_H)

        _draw_hud()
        _oled.show()
        sound.update()
        time.sleep(0.05)

    blast_cx = GUN_X
    blast_cy = GROUND_Y - PEDESTAL_H // 2

    for radius in (3, 6, 9, 12):
        _oled.fill(0)
        _draw_ground()
        for _ in range(20):
            ang = random.uniform(0, 2 * math.pi)
            r   = random.uniform(0, radius)
            px  = blast_cx + int(math.cos(ang) * r)
            py  = blast_cy + int(math.sin(ang) * r)
            _oled.pixel(px, py, 1)
        _oled.show()
        sound.play_tone(120, 60)
        sound.update()
        time.sleep(0.07)

    _oled.fill(0)
    _draw_ground()
    _oled.show()


# ==============================
# Game-over screen
# Plain landscape text — no portrait rotation
# ==============================

def _draw_game_over_screen():
    _oled.fill(0)

    msg = "GAME OVER"
    _oled.text(msg, (WIDTH - len(msg) * 8) // 2, 14, 1)

    sc = "SCORE: " + str(score)
    _oled.text(sc, (WIDTH - len(sc) * 8) // 2, 30, 1)

    hint = "< menu   retry >"
    _oled.text(hint, (WIDTH - len(hint) * 8) // 2, 50, 1)
    _oled.show()


def _show_game_over():
    import system.scores as scores

    scores.check_and_save("Paratrooper", score, _oled, _buttons, LANDSCAPE)
    idle.reset_timer()

    _draw_game_over_screen()

    while _buttons.left() or _buttons.right():
        time.sleep(0.05)

    while True:
        if idle.system_tick(_oled, _buttons):
            _draw_game_over_screen()
        if _buttons.right():
            return "restart"
        if _buttons.left():
            return "menu"
        time.sleep(0.05)


# ==============================
# Entry point
# ==============================

def run(oled, buttons):
    global _oled, _buttons
    global gun_angle, rotate_dir, bullets, helicopters, troopers
    global landed_left, landed_right, score, death_markers, heli_blasts
    global heli_speed, max_helis, drop_interval_ms
    global next_heli_spawn, last_difficulty_time, last_shot_time

    _oled    = oled
    _buttons = buttons

    while True:   # outer restart loop

        gun_angle     = math.pi / 2
        rotate_dir    = 0
        bullets       = []
        helicopters   = []
        troopers      = []
        death_markers = []
        heli_blasts   = []
        landed_left   = []
        landed_right  = []
        score         = 0

        heli_speed       = HELI_SPEED_START
        max_helis        = 1
        drop_interval_ms = DROP_INTERVAL_START

        now = time.ticks_ms()
        next_heli_spawn      = now
        last_difficulty_time = now
        last_shot_time       = now
        down_held_since      = 0

        while True:   # inner game loop

            # Hold DOWN ~1s to quit
            if _buttons.down():
                if down_held_since == 0:
                    down_held_since = time.ticks_ms()
                elif time.ticks_diff(time.ticks_ms(), down_held_since) >= 1000:
                    while _buttons.down():
                        time.sleep(0.01)
                    action = _show_game_over()
                    if action == "menu":
                        return
                    break   # restart — outer loop resets state
            else:
                down_held_since = 0

            # --- update ---
            now = time.ticks_ms()
            if _buttons.up():
                rotate_dir = 0
                if time.ticks_diff(now, last_shot_time) >= FIRE_COOLDOWN_MS:
                    _fire_bullet()
                    last_shot_time = now

            _update_gun()

            _update_bullets()
            _update_helicopters()
            _update_troopers()
            _check_plummet_collisions()
            _update_death_markers()
            _update_heli_blasts()
            _update_difficulty()

            side = None
            if len(landed_left) >= MAX_LANDED:
                side = "left"
            elif len(landed_right) >= MAX_LANDED:
                side = "right"

            if side:
                _play_game_over_sequence(side)
                action = _show_game_over()
                if action == "menu":
                    return
                break   # restart — outer loop resets state

            # --- draw ---
            sound.update()
            idle.temp_tick(_oled)
            idle.clock_tick(_oled, _buttons)
            _draw_all()
            time.sleep(0.03)
