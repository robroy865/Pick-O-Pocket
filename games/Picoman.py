# games/Picoman.py
# Pac-Man style game for pic-o-pocket
#
# Virtual screen: 64 wide x 128 tall (portrait)
# draw_pixel() / draw_rect() rotate onto the physical 128x64 display
#
# Controls:
#   UP/DOWN/LEFT/RIGHT = movement
#   DOWN (hold)        = exit to menu

LANDSCAPE = False

import time
import random
from system import sound
from system import idle
import system.scores as scores

# ==============================
# Virtual screen
# ==============================

WIDTH  = 64
HEIGHT = 128

_oled    = None
_buttons = None

def draw_pixel(x, y, color=1):
    if 0 <= x < WIDTH and 0 <= y < HEIGHT:
        _oled.pixel(y, 63 - x, color)

def draw_rect(x, y, w, h, color=1):
    for dx in range(w):
        for dy in range(h):
            draw_pixel(x + dx, y + dy, color)

def fill_screen(color=0):
    _oled.fill(color)

def show():
    _oled.show()


# ==============================
# Constants
# ==============================

CELL = 8      # pixels per tile
COLS = 8      # track columns
ROWS = 14     # track rows
MARGIN = 0    # px x-offset to centre the grid
MAZE_OFFSET_Y = 8   # additional y-offset to leave room for HUD

PLAYER_SPEED         = 3   # normal pixels per frame
PLAYER_SPEED_BOOSTED = 4   # pixels per frame during power-up

GHOST_SPEED          = 1   # pixels per frame start value
GHOST_SPEED_MAX      = 6
GHOST_CHASE_CHANCE   = 0.66
GHOST_RESPAWN_MS     = 2000

MOUTH_ANIM_MS = 500
EDIBLE_MS     = 5000
GHOST_FLASH_MS       = 1500  # warn this many ms before edible expires
GHOST_FLASH_INTERVAL = 250   # ms per half-blink — 3 full cycles in 1500 ms

SHOW_TRACK = False   # set True to show track lines

# ==============================
# Maze
# ==============================
# 1 = track with dot   2 = power pellet   0 = open space   R = wall

MAZE = [
    "RRRRRRRR",
    "R211112R",
    "R1RRRR1R",
    "R111111R",
    "R1RRRR1R",
    "R111111R",
    "R1R00R1R",
    "11R00R11",
    "R1RRRR1R",
    "R111111R",
    "R11RR11R",
    "R1RRRR1R",
    "R211112R",
    "RRRRRRRR",
]

def _ch(col, row):
    if row < 0 or row >= ROWS or col < 0 or col >= COLS:
        return '0'
    return MAZE[row][col]

def _is_wall(col, row):
    return _ch(col, row) not in ('1', '2', '0')

def draw_maze():
    for row in range(ROWS):
        for col in range(COLS):
            ch = _ch(col, row)
            x   = MARGIN + col * CELL
            y   = MARGIN + MAZE_OFFSET_Y + row * CELL
            mid = CELL // 2

            if ch == '1' and SHOW_TRACK:
                arm_up    = _ch(col, row - 1) == '1'
                arm_down  = _ch(col, row + 1) == '1'
                arm_left  = _ch(col - 1, row) == '1'
                arm_right = _ch(col + 1, row) == '1'

                vy0 = 0    if arm_up   else mid
                vy1 = CELL if arm_down else mid + 1
                if arm_up or arm_down:
                    for i in range(vy0, vy1):
                        draw_pixel(x + mid, y + i)

                hx0 = 0    if arm_left  else mid
                hx1 = CELL if arm_right else mid + 1
                if arm_left or arm_right:
                    for i in range(hx0, hx1):
                        draw_pixel(x + i, y + mid)

                draw_pixel(x + mid, y + mid)

            elif ch == 'R':
                arm_up    = _ch(col, row - 1) == 'R'
                arm_down  = _ch(col, row + 1) == 'R'
                arm_left  = _ch(col - 1, row) == 'R'
                arm_right = _ch(col + 1, row) == 'R'

                vy0 = 0    if arm_up   else mid
                vy1 = CELL if arm_down else mid + 1
                if arm_up or arm_down:
                    for i in range(vy0, vy1):
                        draw_pixel(x + mid,     y + i)
                        draw_pixel(x + mid + 1, y + i)

                hx0 = 0    if arm_left  else mid
                hx1 = CELL if arm_right else mid + 1
                if arm_left or arm_right:
                    for i in range(hx0, hx1):
                        draw_pixel(x + i, y + mid)
                        draw_pixel(x + i, y + mid + 1)

                draw_pixel(x + mid,     y + mid)
                draw_pixel(x + mid + 1, y + mid)
                draw_pixel(x + mid,     y + mid + 1)
                draw_pixel(x + mid + 1, y + mid + 1)


def draw_dots(dots, pellets):
    for (col, row) in dots:
        cx = MARGIN + col * CELL + CELL // 2
        cy = MARGIN + MAZE_OFFSET_Y + row * CELL + CELL // 2
        draw_pixel(cx, cy)

    for (col, row) in pellets:
        cx = MARGIN + col * CELL + CELL // 2
        cy = MARGIN + MAZE_OFFSET_Y + row * CELL + CELL // 2
        fill_circle(cx, cy, 1)


# ==============================
# Character sprites
# ==============================

PLAYER_START_X = MARGIN + 3 * CELL + CELL // 2
PLAYER_START_Y = MARGIN + MAZE_OFFSET_Y + 9 * CELL + CELL // 2

def draw_circle(cx, cy, r):
    x, y, err = r, 0, 0
    while x >= y:
        draw_pixel(cx + x, cy + y)
        draw_pixel(cx - x, cy + y)
        draw_pixel(cx + x, cy - y)
        draw_pixel(cx - x, cy - y)
        draw_pixel(cx + y, cy + x)
        draw_pixel(cx - y, cy + x)
        draw_pixel(cx + y, cy - x)
        draw_pixel(cx - y, cy - x)
        y   += 1
        err += 2 * y + 1
        if 2 * (err - x) + 1 > 0:
            x   -= 1
            err += 1 - 2 * x

def fill_circle(cx, cy, r):
    for dy in range(-r, r + 1):
        dx = int((r * r - dy * dy) ** 0.5)
        for px in range(cx - dx, cx + dx + 1):
            draw_pixel(px, cy + dy)

CHAR_RIGHT = [
    " 111 ",
    "1111 ",
    "11   ",
    "1111 ",
    " 111 ",
]
CHAR_LEFT = [
    " 111 ",
    " 1111",
    "   11",
    " 1111",
    " 111 ",
]
CHAR_UP = [
    "     ",
    "1   1",
    "11 11",
    "11111",
    " 111 ",
]
CHAR_DOWN = [
    " 111 ",
    "11111",
    "11 11",
    "1   1",
    "     ",
]
CHAR_CLOSED = [
    " 111 ",
    "11111",
    "11111",
    "11111",
    " 111 ",
]

_DIR_TO_SHAPE = {
    ( 1,  0): CHAR_RIGHT,
    (-1,  0): CHAR_LEFT,
    ( 0, -1): CHAR_UP,
    ( 0,  1): CHAR_DOWN,
}

def draw_player(x, y, direction=(1, 0), mouth_open=True, color=1):
    shape = _DIR_TO_SHAPE.get(direction, CHAR_RIGHT) if mouth_open else CHAR_CLOSED
    ox = x - 2
    oy = y - 2
    for ry, row in enumerate(shape):
        for rx, px in enumerate(row):
            if px == "1":
                draw_pixel(ox + rx, oy + ry, color)


# ==============================
# HUD
# ==============================

HEART = [
    " 1 1 ",
    "11111",
    "11111",
    " 111 ",
    "  1  ",
]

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

def draw_hud(lives, score):
    for i in range(lives):
        ox = 2 + i * 7
        for ry, row in enumerate(HEART):
            for rx, px in enumerate(row):
                if px == "1":
                    draw_pixel(ox + rx, ry)

    digits = str(score)
    sx = WIDTH - 2 - len(digits) * 4
    for i, ch in enumerate(digits):
        d = _DIGITS[int(ch)]
        ox = sx + i * 4
        for ry, row in enumerate(d):
            for rx, px in enumerate(row):
                if px == "1":
                    draw_pixel(ox + rx, ry)


# ==============================
# Ghosts
# ==============================

GHOST_SHAPE = [
    " 111 ",
    "11111",
    "1 1 1",
    "11111",
    "1 1 1",
]

GHOST_SHAPE_EDIBLE = [
    " 111 ",
    "1   1",
    "11 11",
    "1   1",
    "1 1 1",
]

def draw_ghost(x, y, edible=False, color=1):
    shape = GHOST_SHAPE_EDIBLE if edible else GHOST_SHAPE
    ox = x - 2
    oy = y - 2
    for ry, row in enumerate(shape):
        for rx, px in enumerate(row):
            if px == "1":
                draw_pixel(ox + rx, oy + ry, color)


class _Ghost:
    def __init__(self, col, row):
        self.home_col = col
        self.home_row = row
        self.x = MARGIN + col * CELL + CELL // 2
        self.y = MARGIN + MAZE_OFFSET_Y + row * CELL + CELL // 2
        self.dir       = (0, 1)
        self.speed = GHOST_SPEED
        self.at_center = False   # True once we've chosen a direction this cell
        self.alive     = True
        self.edible    = False
        self.edible_until  = 0
        self.respawn_at    = 0
        self.flash_visible   = True  # used for pre-expiry warning blink
        self.last_flash_time = 0

    def _respawn(self):
        self.x = MARGIN + self.home_col * CELL + CELL // 2
        self.y = MARGIN + MAZE_OFFSET_Y + self.home_row * CELL + CELL // 2
        self.dir       = (0, 1)
        self.at_center = False
        self.alive     = True
        self.edible    = False
        self.flash_visible   = True
        self.last_flash_time = 0

    def update(self, player_col, player_row):
        if not self.alive:
            if time.ticks_diff(time.ticks_ms(), self.respawn_at) >= 0:
                self._respawn()
            return

        col   = (self.x - MARGIN) // CELL
        row   = (self.y - MARGIN - MAZE_OFFSET_Y) // CELL
        cx    = MARGIN + col * CELL + CELL // 2
        cy    = MARGIN + MAZE_OFFSET_Y + row * CELL + CELL // 2
        rel_x = (self.x - MARGIN) % CELL
        rel_y = (self.y - MARGIN - MAZE_OFFSET_Y) % CELL

        # Use tolerance of 1 so snap fires exactly once per cell regardless of speed
        near_col = abs(rel_x - CELL // 2) <= 1
        near_row = abs(rel_y - CELL // 2) <= 1

        if near_col and near_row and not self.at_center:
            # Arrived at cell centre — snap and pick next direction
            self.at_center = True
            self.x = cx
            self.y = cy

            dc, dr = self.dir

            # Valid exits: in-bounds, not a wall, not a U-turn (ghosts never wrap)
            valid_dirs = []
            for d in [(0, -1), (0, 1), (-1, 0), (1, 0)]:
                nc, nr = col + d[0], row + d[1]
                if 0 <= nc < COLS and 0 <= nr < ROWS and not _is_wall(nc, nr) and (d[0] != -dc or d[1] != -dr):
                    valid_dirs.append(d)

            # Dead-end: only option is reversing
            if not valid_dirs:
                if not _is_wall(col - dc, row - dr):
                    valid_dirs = [(-dc, -dr)]

            if valid_dirs:
                if len(valid_dirs) == 1:
                    # Corridor or forced turn — no choice needed
                    self.dir = valid_dirs[0]
                else:
                    # Intersection: apply AI
                    if random.random() < GHOST_CHASE_CHANCE:
                        dcol = player_col - col
                        drow = player_row - row
                        if self.edible:
                            dcol = -dcol
                            drow = -drow

                        if abs(dcol) >= abs(drow):
                            pref = (1 if dcol > 0 else -1, 0)
                            alt  = (0, 1 if drow > 0 else -1)
                        else:
                            pref = (0, 1 if drow > 0 else -1)
                            alt  = (1 if dcol > 0 else -1, 0)

                        if pref in valid_dirs:
                            self.dir = pref
                        elif alt in valid_dirs:
                            self.dir = alt
                        else:
                            self.dir = valid_dirs[int(random.random() * len(valid_dirs)) % len(valid_dirs)]
                    else:
                        self.dir = valid_dirs[int(random.random() * len(valid_dirs)) % len(valid_dirs)]

        elif not (near_col and near_row):
            # Left the centre zone — allow direction pick at the next centre
            self.at_center = False

        dc, dr = self.dir
        nx = self.x + dc * self.speed
        ny = self.y + dr * self.speed

        # Ghosts don't wrap: treat out-of-bounds the same as a wall
        next_oob = not (0 <= col + dc < COLS and 0 <= row + dr < ROWS)
        if _is_wall(col + dc, row + dr) or next_oob:
            if dc == 1:    nx = min(nx, cx)
            elif dc == -1: nx = max(nx, cx)
            if dr == 1:    ny = min(ny, cy)
            elif dr == -1: ny = max(ny, cy)
        else:
            nx = max(MARGIN, min(nx, MARGIN + COLS * CELL - 1))
            ny = max(MARGIN + MAZE_OFFSET_Y, min(ny, MARGIN + MAZE_OFFSET_Y + ROWS * CELL - 1))

        self.x = nx
        self.y = ny


# ==============================
# Game
# ==============================

class _Game:
    def __init__(self, oled, buttons, lives=3, score=0, level=0):
        global _oled, _buttons
        _oled    = oled
        _buttons = buttons

        self.score = score
        self.lives = lives
        self.player_x = PLAYER_START_X
        self.player_y = PLAYER_START_Y

        self.dir        = (0, 0)
        self.queued_dir = (0, 0)
        self.last_dir   = (1, 0)
        self.down_held_since = 0

        self.dots    = set()
        self.pellets = set()
        for row in range(ROWS):
            for col in range(COLS):
                ch = MAZE[row][col]
                if ch == '1':
                    self.dots.add((col, row))
                elif ch == '2':
                    self.pellets.add((col, row))

        self.invincible       = False
        self.invincible_until = 0
        self.speed_boost      = False

        self.pellet_flash    = True
        self.last_flash_time = time.ticks_ms()

        self.mouth_open      = True
        self.last_mouth_time = time.ticks_ms()

        self.ghosts = [_Ghost(3, 6), _Ghost(4, 6)]
        ghost_speed = min(GHOST_SPEED_MAX, GHOST_SPEED + level)
        for g in self.ghosts:
            g.speed = ghost_speed

    def _handle_input(self):
        if _buttons.up():      self.queued_dir = (0, -1)
        elif _buttons.down():  self.queued_dir = (0,  1)
        elif _buttons.left():  self.queued_dir = (-1, 0)
        elif _buttons.right(): self.queued_dir = ( 1, 0)

    def _try_move(self):
        dc, dr = self.dir
        qc, qr = self.queued_dir

        col   = (self.player_x - MARGIN) // CELL
        row   = (self.player_y - MARGIN - MAZE_OFFSET_Y) // CELL
        cx    = MARGIN + col * CELL + CELL // 2
        cy    = MARGIN + MAZE_OFFSET_Y + row * CELL + CELL // 2
        rel_x = (self.player_x - MARGIN) % CELL
        rel_y = (self.player_y - MARGIN - MAZE_OFFSET_Y) % CELL

        near_col = abs(rel_x - CELL // 2) <= PLAYER_SPEED
        near_row = abs(rel_y - CELL // 2) <= PLAYER_SPEED

        if (qc, qr) != (0, 0) and (self.dir == (0, 0) or (near_col and near_row)):
            if not _is_wall(col + qc, row + qr):
                self.player_x = cx
                self.player_y = cy
                self.dir = self.queued_dir
                if self.dir != (0, 0):
                    self.last_dir = self.dir
                dc, dr = self.dir
            self.queued_dir = (0, 0)

        if dc == 0 and dr == 0:
            return

        speed = PLAYER_SPEED_BOOSTED if self.speed_boost else PLAYER_SPEED
        nx = self.player_x + dc * speed
        ny = self.player_y + dr * speed

        if _is_wall(col + dc, row + dr):
            if dc == 1:    nx = min(nx, cx)
            elif dc == -1: nx = max(nx, cx)
            if dr == 1:    ny = min(ny, cy)
            elif dr == -1: ny = max(ny, cy)
            if nx == cx and ny == cy:
                self.dir = (0, 0)
        else:
            left_open  = not _is_wall(0, row)
            right_open = not _is_wall(COLS - 1, row)
            if left_open and right_open:
                if nx < MARGIN:
                    nx = MARGIN + (COLS - 1) * CELL
                elif nx >= MARGIN + COLS * CELL:
                    nx = MARGIN
            else:
                nx = max(MARGIN, min(nx, MARGIN + COLS * CELL - 1))
            ny = max(MARGIN + MAZE_OFFSET_Y, min(ny, MARGIN + MAZE_OFFSET_Y + ROWS * CELL - 1))

        self.player_x = nx
        self.player_y = ny

    def _check_dot_eat(self):
        col = (self.player_x - MARGIN) // CELL
        row = (self.player_y - MARGIN - MAZE_OFFSET_Y) // CELL

        if (col, row) in self.dots:
            self.dots.discard((col, row))
            self.score += 10
            sound.play_tone(880, 30)

        elif (col, row) in self.pellets:
            self.pellets.discard((col, row))
            self.score += 50
            self.invincible       = True
            self.invincible_until = time.ticks_ms() + EDIBLE_MS

            for g in self.ghosts:
                g.edible       = True
                g.edible_until = time.ticks_ms() + EDIBLE_MS

            self.speed_boost = True

            # Draw static background once, then flash only player + ghosts
            fill_screen(0)
            draw_hud(self.lives, self.score)
            draw_maze()
            draw_dots(self.dots, self.pellets)
            show()

            for _ in range(3):
                draw_player(self.player_x, self.player_y, self.last_dir, self.mouth_open)
                for g in self.ghosts:
                    if g.alive:
                        draw_ghost(g.x, g.y, True)
                show()
                time.sleep(0.1)
                draw_player(self.player_x, self.player_y, self.last_dir, self.mouth_open, color=0)
                for g in self.ghosts:
                    if g.alive:
                        draw_ghost(g.x, g.y, True, color=0)
                show()
                time.sleep(0.1)

            sound.play_jing(sound.POWERUP)

    def _tick_invincible(self):
        if self.invincible:
            if time.ticks_diff(time.ticks_ms(), self.invincible_until) >= 0:
                self.invincible = False

        now = time.ticks_ms()
        for g in self.ghosts:
            if g.edible:
                remaining = time.ticks_diff(g.edible_until, now)
                if 0 < remaining <= GHOST_FLASH_MS:
                    # Flash 3 times as a warning — toggle shape every GHOST_FLASH_INTERVAL ms
                    if time.ticks_diff(now, g.last_flash_time) >= GHOST_FLASH_INTERVAL:
                        g.flash_visible   = not g.flash_visible
                        g.last_flash_time = now
                else:
                    g.flash_visible = True

        reverted = False
        for g in self.ghosts:
            if g.edible and time.ticks_diff(time.ticks_ms(), g.edible_until) >= 0:
                g.edible          = False
                g.flash_visible   = True
                g.last_flash_time = 0
                if not reverted:
                    sound.play_jing(sound.GHOST_CHANGE)
                    reverted = True

        self.speed_boost = any(g.edible for g in self.ghosts)

    def update(self):
        self._handle_input()
        self._try_move()
        self._check_dot_eat()
        self._tick_invincible()

        if time.ticks_diff(time.ticks_ms(), self.last_flash_time) >= 500:
            self.pellet_flash    = not self.pellet_flash
            self.last_flash_time = time.ticks_ms()

        if time.ticks_diff(time.ticks_ms(), self.last_mouth_time) >= MOUTH_ANIM_MS:
            self.mouth_open      = not self.mouth_open
            self.last_mouth_time = time.ticks_ms()

        player_col = (self.player_x - MARGIN) // CELL
        player_row = (self.player_y - MARGIN - MAZE_OFFSET_Y) // CELL

        for g in self.ghosts:
            g.update(player_col, player_row)

        for g in self.ghosts:
            if not g.alive:
                continue
            gcol = (g.x - MARGIN) // CELL
            grow = (g.y - MARGIN - MAZE_OFFSET_Y) // CELL
            if gcol == player_col and grow == player_row:
                if g.edible:
                    g.edible     = False
                    g.alive      = False
                    g.respawn_at = time.ticks_ms() + GHOST_RESPAWN_MS
                    self.score  += 200
                    sound.play_tone(1047, 100)
                elif not self.invincible:
                    return "death"

        if not self.dots and not self.pellets:
            return "level_clear"

        if _buttons.down():
            if self.down_held_since == 0:
                self.down_held_since = time.ticks_ms()
            elif time.ticks_diff(time.ticks_ms(), self.down_held_since) >= 1000:
                while _buttons.down():
                    time.sleep(0.01)
                return "game_over"
        else:
            self.down_held_since = 0

        return None

    def render(self):
        fill_screen(0)
        draw_hud(self.lives, self.score)
        draw_maze()
        draw_dots(self.dots, self.pellets if self.pellet_flash else set())
        draw_player(
            self.player_x, self.player_y,
            self.dir if self.dir != (0, 0) else self.last_dir,
            self.mouth_open,
        )
        for g in self.ghosts:
            if g.alive:
                draw_ghost(g.x, g.y, g.edible and g.flash_visible)
        show()

    def game_over_screen(self):
        import framebuf
        scores.check_and_save("Picoman", self.score, _oled, _buttons, LANDSCAPE)
        idle.reset_timer()

        VIRT_W, VIRT_H = 64, 128
        buf    = bytearray(VIRT_W * VIRT_H // 8)
        canvas = framebuf.FrameBuffer(buf, VIRT_W, VIRT_H, framebuf.MONO_VLSB)

        canvas.fill(0)
        canvas.text("GAME",          16,  10, 1)
        canvas.text("OVER",          16,  24, 1)
        canvas.text("Score",         12,  50, 1)
        canvas.text(str(self.score), 28,  62, 1)
        canvas.text("Retry >",        4,  86, 1)
        canvas.text("< Menu",         8, 102, 1)

        def _render():
            renderbuf = _oled.renderbuf
            for i in range(len(renderbuf)):
                renderbuf[i] = 0
            DISP_W = 128
            for px in range(VIRT_W):
                page     = (63 - px) // 8
                bit_mask = 1 << ((63 - px) % 8)
                for cp in range(VIRT_H // 8):
                    cb = buf[px + cp * VIRT_W]
                    if cb:
                        for b in range(8):
                            if cb & (1 << b):
                                renderbuf[(cp * 8 + b) + page * DISP_W] |= bit_mask
            _oled.pages_to_update = (1 << _oled.pages) - 1
            _oled.show(True)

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
# Entry point
# ==============================

def run(oled, buttons):
    carry_lives = 3
    carry_score = 0
    carry_level = 0

    while True:
        
        game = _Game(oled, buttons, lives=carry_lives, score=carry_score, level=carry_level)
        next_lives = 3
        next_score = 0
        next_level = 0

        while True:
            result = game.update()
            game.render()
            sound.update()
            idle.temp_tick(oled)
            idle.clock_tick(oled, buttons)
            time.sleep_ms(16)

            if result == "game_over":
                action = game.game_over_screen()
                if action == "menu":
                    return
                break  # next_lives/score stay at defaults (3, 0)

            elif result == "death":
                game.lives -= 1
                sound.play_blocking(sound.GAME_OVER)
                if game.lives <= 0:
                    action = game.game_over_screen()
                    if action == "menu":
                        return
                    break
                else:
                    game.player_x  = PLAYER_START_X
                    game.player_y  = PLAYER_START_Y
                    game.dir       = (0, 0)
                    game.last_dir  = (1, 0)
                    game.ghosts    = [_Ghost(3, 6), _Ghost(4, 6)]
                    ghost_speed = min(GHOST_SPEED_MAX, GHOST_SPEED + carry_level)
                    for g in game.ghosts:
                        g.speed = ghost_speed
                    time.sleep(1.0)

            elif result == "level_clear":
                sound.play_blocking(sound.HIGH_SCORE)
                next_lives = min(3, game.lives + 1)
                next_score = game.score + 100
                next_level = carry_level + 1
                break

        carry_lives = next_lives
        carry_score = next_score
        carry_level = next_level
