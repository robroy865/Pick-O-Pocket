# games/Frogger.py
# Vertical Frogger for pic-o-pocket
#
# Virtual screen: 64 wide x 128 tall (portrait)
# draw_pixel()/draw_hline()/draw_vline()/draw_rect() rotate onto the
# physical 128x64 display
#
# Controls:
#   UP/DOWN/LEFT/RIGHT (tap) = hop one tile
#   Hold DOWN ~1s            = quit to menu

LANDSCAPE = False

import time
import random
import framebuf
from system import idle
import system.sound as sound
import system.scores as scores

# ==============================
# Virtual screen / game constants (portrait world)
# ==============================
WIDTH  = 64
HEIGHT = 128

TILE = 8
COLS = WIDTH // TILE   # 8
ROWS = HEIGHT // TILE  # 16

FROG_W = 6
FROG_H = 6

ROW_GOALS = 0
ROW_HUD   = 14
ROW_START = 15

GOAL_COLS = [1, 3, 5]  # 3 goals across

_oled    = None
_buttons = None

# ==============================
# Drawing helpers — rotate virtual 64x128 portrait onto physical 128x64
# ==============================

def draw_pixel(x, y, color=1):
    x = int(x); y = int(y)
    if 0 <= x < WIDTH and 0 <= y < HEIGHT:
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

def draw_rect_outline(x, y, w, h, color=1):
    draw_hline(x, y, w, color)
    draw_hline(x, y + h - 1, w, color)
    draw_vline(x, y, h, color)
    draw_vline(x + w - 1, y, h, color)


# Tiny 3x5 digit font for the HUD (oled.text isn't rotation-aware, so the
# lives counter has to be drawn pixel-by-pixel like the rest of the scene)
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
# Full-screen rotated text (banners / game over)
# Same 64x128 canvas -> 128x64 physical rotate trick used by the other
# portrait games (Tetris, Picoman, Space Invaders, Asteroids, Donkey Kong, Galaga).
# ==============================

def _blit_rotated(buf):
    renderbuf = _oled.renderbuf
    for i in range(len(renderbuf)):
        renderbuf[i] = 0
    DISP_W = 128
    for px in range(WIDTH):
        page     = (63 - px) // 8
        bit_mask = 1 << ((63 - px) % 8)
        for cp in range(HEIGHT // 8):
            cb = buf[px + cp * WIDTH]
            if cb:
                for b in range(8):
                    if cb & (1 << b):
                        renderbuf[(cp * 8 + b) + page * DISP_W] |= bit_mask
    _oled.pages_to_update = (1 << _oled.pages) - 1
    _oled.show(True)

def show_banner(lines):
    buf    = bytearray(WIDTH * HEIGHT // 8)
    canvas = framebuf.FrameBuffer(buf, WIDTH, HEIGHT, framebuf.MONO_VLSB)
    canvas.fill(0)
    line_h  = 14
    total_h = len(lines) * line_h
    y = max(0, (HEIGHT - total_h) // 2)
    for i, t in enumerate(lines):
        x = max(0, (WIDTH - len(t) * 8) // 2)
        canvas.text(t, x, y + i * line_h, 1)
    _blit_rotated(buf)

def game_over_screen(score):
    scores.check_and_save("Frogger", score, _oled, _buttons, LANDSCAPE)
    idle.reset_timer()

    buf    = bytearray(WIDTH * HEIGHT // 8)
    canvas = framebuf.FrameBuffer(buf, WIDTH, HEIGHT, framebuf.MONO_VLSB)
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
# Lane generation
# ==============================
def make_lane(ltype, row, dir=1, speed_px=1, period_ms=200,
              obj_min=2, obj_max=3, w_choices=(14, 18, 22),
              gap_min=10, gap_max=18):
    lane = {
        "type": ltype,
        "row": row,
        "dir": dir,
        "speed": speed_px,
        "period": period_ms,
        "last": time.ticks_ms(),
        "objs": []
    }
    if ltype in ("road", "river"):
        x = random.randint(0, 10)
        count = random.randint(obj_min, obj_max)
        for _ in range(count):
            w = random.choice(w_choices)
            lane["objs"].append([x, w])
            x += w + random.randint(gap_min, gap_max)
        lane["objs"].append([x, random.choice(w_choices)])
    return lane

def build_level(level):
    s = 1 + (level // 3)
    s = min(s, 3)

    lanes = {}
    lanes[ROW_GOALS] = make_lane("safe", ROW_GOALS)

    # River (logs)
    lanes[1] = make_lane("river", 1, dir=+1, speed_px=s, period_ms=max(120, 220 - level*6), w_choices=(12, 14, 16), gap_min=12, gap_max=22)
    lanes[2] = make_lane("river", 2, dir=-1, speed_px=s, period_ms=max(110, 210 - level*6), w_choices=(14, 16, 18), gap_min=12, gap_max=22)
    lanes[3] = make_lane("river", 3, dir=+1, speed_px=s, period_ms=max(100, 200 - level*6), w_choices=(12, 14, 18), gap_min=12, gap_max=22)

    lanes[4] = make_lane("safe", 4)

    # Road (cars)
    lanes[5] = make_lane("road", 5, dir=-1, speed_px=s, period_ms=max(115, 210 - level*6), w_choices=(10, 12, 14), gap_min=10, gap_max=18)
    lanes[6] = make_lane("road", 6, dir=+1, speed_px=s, period_ms=max(110, 205 - level*6), w_choices=(12, 14, 16), gap_min=10, gap_max=18)

    lanes[7] = make_lane("safe", 7)

    lanes[8] = make_lane("road", 8, dir=-1, speed_px=s, period_ms=max(105, 200 - level*6), w_choices=(10, 12, 14), gap_min=10, gap_max=18)
    lanes[9] = make_lane("road", 9, dir=+1, speed_px=s, period_ms=max(95,  180 - level*6), w_choices=(12, 14, 16), gap_min=12, gap_max=22)

    lanes[10] = make_lane("safe", 10)

    lanes[11] = make_lane("road", 11, dir=-1, speed_px=s, period_ms=max(105, 200 - level*6), w_choices=(10, 12, 14), gap_min=12, gap_max=22)
    lanes[12] = make_lane("safe", 12)
    lanes[13] = make_lane("road", 13, dir=+1, speed_px=s, period_ms=max(110, 210 - level*6), w_choices=(12, 14, 16), gap_min=12, gap_max=22)

    lanes[ROW_HUD] = make_lane("safe", ROW_HUD)
    lanes[ROW_START] = make_lane("safe", ROW_START)
    return lanes


# ==============================
# Helpers / collision
# ==============================
def clamp(v, lo, hi):
    if v < lo: return lo
    if v > hi: return hi
    return v

def rects_overlap(ax, ay, aw, ah, bx, by, bw, bh):
    return (ax < bx + bw and ax + aw > bx and ay < by + bh and ay + ah > by)

def frog_pixel_pos(frog_col, frog_row):
    x = frog_col * TILE + (TILE - FROG_W) // 2
    y = frog_row * TILE + (TILE - FROG_H) // 2
    return x, y


# ==============================
# Drawing
# ==============================
def draw_frog(x, y):
    draw_rect(x, y, FROG_W, FROG_H, 1)
    draw_pixel(x + 1, y + 1, 0)
    draw_pixel(x + FROG_W - 2, y + 1, 0)

def draw_game(lanes, frog_col, frog_row, goals_filled, lives):
    _oled.fill(0)

    # Goals row underline
    draw_hline(0, TILE - 1, WIDTH, 1)
    for i, gc in enumerate(GOAL_COLS):
        gx = gc * TILE
        draw_rect_outline(gx + 1, 1, TILE - 2, TILE - 2, 1)
        if goals_filled[i]:
            draw_rect(gx + 2, 2, TILE - 4, TILE - 4, 1)

    # Lanes
    for row, lane in lanes.items():
        if row in (ROW_GOALS, ROW_HUD, ROW_START):
            continue

        y = row * TILE

        if lane["type"] == "river":
            for x in range(0, WIDTH, 4):
                draw_pixel(x, y + TILE - 2, 1)

        if lane["type"] in ("road", "river"):
            for ox, ow in lane["objs"]:
                x = int(ox) % (WIDTH + 40) - 40
                if lane["type"] == "road":
                    draw_rect(x, y + 2, ow, TILE - 4, 1)
                else:
                    draw_rect_outline(x, y + 2, ow, TILE - 4, 1)
                    draw_hline(x + 2, y + 4, max(0, ow - 4), 1)

    # HUD line: lives + score
    hud_y = ROW_HUD * TILE + 1
    draw_hline(0, hud_y - 1, WIDTH, 1)
    for i in range(lives):
        ox = 1 + i * 4
        draw_pixel(ox,     hud_y + 1); draw_pixel(ox + 1, hud_y + 1)
        draw_pixel(ox,     hud_y + 2); draw_pixel(ox + 1, hud_y + 2)

    # Frog
    fx, fy = frog_pixel_pos(frog_col, frog_row)
    draw_frog(fx, fy)

    _oled.show()


# ==============================
# Gameplay logic
# ==============================
def reset_frog():
    return (COLS // 2, ROW_START)

def frog_die_anim():
    sound.play_tone(150, 250)
    for _ in range(2):
        _oled.invert(1); sound.update(); time.sleep_ms(80)
        _oled.invert(0); sound.update(); time.sleep_ms(80)

def _find_log_under_frog(river_lane, frog_col):
    frog_center = frog_col * TILE + TILE // 2
    for ox, ow in river_lane["objs"]:
        x = int(ox) % (WIDTH + 40) - 40
        left = x
        right = x + ow
        if frog_center >= left and frog_center <= right:
            return (left, right)
    return None

def move_lanes(lanes, frog_col, frog_row):
    """
    Returns (carry_dx_px, drowned, log_bounds)
    log_bounds is (left,right) for the log the frog is currently on (if on a river row).
    """
    drowned = False
    carry_dx = 0
    log_bounds = None

    # Advance due lanes
    for row, lane in lanes.items():
        if lane["type"] not in ("road", "river"):
            continue

        now = time.ticks_ms()
        if time.ticks_diff(now, lane["last"]) < lane["period"]:
            continue

        lane["last"] = now
        for obj in lane["objs"]:
            obj[0] += lane["dir"] * lane["speed"]

        if lane["type"] == "river" and row == frog_row:
            carry_dx = lane["dir"] * lane["speed"]

    # Evaluate log overlap every tick
    lane = lanes.get(frog_row)
    if lane and lane["type"] == "river":
        log_bounds = _find_log_under_frog(lane, frog_col)
        if not log_bounds:
            drowned = True

    return carry_dx, drowned, log_bounds

def check_road_collision(lane, frog_col, frog_row):
    fx, fy = frog_pixel_pos(frog_col, frog_row)
    y = frog_row * TILE
    for ox, ow in lane["objs"]:
        x = int(ox) % (WIDTH + 40) - 40
        if rects_overlap(fx, fy, FROG_W, FROG_H, x, y + 2, ow, TILE - 4):
            return True
    return False


# ==============================
# Entry point
# ==============================

def run(oled, buttons):
    global _oled, _buttons
    _oled    = oled
    _buttons = buttons

    while True:  # SESSION — fresh game; restarts here on retry
        level = 1
        score = 0
        lives = 3

        lanes = build_level(level)
        frog_col, frog_row = reset_frog()
        best_row = frog_row
        goals_filled = [False, False, False]

        prev_u = prev_d = prev_l = prev_r = False
        down_held_since = 0

        show_banner(["LEVEL %d" % level, "", "GET READY"])
        time.sleep(0.8)

        quit_to_menu = False

        while True:  # FRAME
            held_u = buttons.up()
            held_d = buttons.down()
            held_l = buttons.left()
            held_r = buttons.right()

            pressed_u = held_u and not prev_u
            pressed_d = held_d and not prev_d
            pressed_l = held_l and not prev_l
            pressed_r = held_r and not prev_r

            # DOWN: hold ~1s = quit to menu; otherwise a tap hops down
            now = time.ticks_ms()
            if held_d:
                if down_held_since == 0:
                    down_held_since = now
                elif time.ticks_diff(now, down_held_since) >= 1000:
                    while buttons.down():
                        time.sleep(0.01)
                    quit_to_menu = True
                    break  # FRAME — handled after the loop
            else:
                down_held_since = 0

            prev_u, prev_d, prev_l, prev_r = held_u, held_d, held_l, held_r

            carry_dx_px, drowned, log_bounds = move_lanes(lanes, frog_col, frog_row)

            died = False
            if drowned:
                lives -= 1
                frog_die_anim()
                died = True

            if not died:
                # Sticky log carry: clamp frog center inside the log (and apply carry if row advanced this tick)
                lane_here = lanes.get(frog_row)
                if lane_here and lane_here["type"] == "river" and log_bounds:
                    left, right = log_bounds
                    frog_center = frog_col * TILE + TILE // 2
                    frog_center += carry_dx_px

                    margin = 2
                    if frog_center < left + margin:
                        frog_center = left + margin
                    if frog_center > right - margin:
                        frog_center = right - margin

                    frog_col = clamp(int(frog_center // TILE), 0, COLS - 1)

                # Input — tap-only hop, one direction per frame (priority: up, down, left, right)
                dx = dy = 0
                if pressed_u: dy = -1
                elif pressed_d: dy = +1
                elif pressed_l: dx = -1
                elif pressed_r: dx = +1

                if dx or dy:
                    frog_col = clamp(frog_col + dx, 0, COLS - 1)
                    frog_row = clamp(frog_row + dy, 0, ROW_START)
                    sound.play_tone(700, 15)
                    if frog_row < best_row:
                        score += 10
                        best_row = frog_row

                # Goal row
                if frog_row == ROW_GOALS:
                    if frog_col in GOAL_COLS:
                        idx = GOAL_COLS.index(frog_col)
                        if not goals_filled[idx]:
                            goals_filled[idx] = True
                            score += 200
                            sound.play_jing(sound.CONFIRM)
                            frog_col, frog_row = reset_frog()
                            best_row = frog_row

                            if all(goals_filled):
                                level += 1
                                goals_filled = [False, False, False]
                                lanes = build_level(level)
                                sound.play_blocking(sound.LEVEL_UP)
                                show_banner(["LEVEL %d" % level, "", "GET READY"])
                                time.sleep(0.8)
                        else:
                            lives -= 1
                            frog_die_anim()
                            died = True
                    else:
                        lives -= 1
                        frog_die_anim()
                        died = True

            if not died:
                # Road collision checks
                lane = lanes.get(frog_row)
                if lane and lane["type"] == "road":
                    if check_road_collision(lane, frog_col, frog_row):
                        lives -= 1
                        frog_die_anim()
                        died = True

            if died:
                if lives <= 0:
                    break  # FRAME — game over, handled after the loop
                frog_col, frog_row = reset_frog()
                best_row = frog_row

            # --- system checks ---
            sound.update()
            idle.temp_tick(oled)
            idle.clock_tick(oled, buttons)
            # ---------------------

            draw_game(lanes, frog_col, frog_row, goals_filled, lives)
            time.sleep_ms(20)

        if quit_to_menu:
            action = game_over_screen(score)
        else:
            sound.play_blocking(sound.GAME_OVER)
            action = game_over_screen(score)

        if action == "menu":
            return
        # "restart" — SESSION loop reinitializes
