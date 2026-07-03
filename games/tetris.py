# games/Tetris.py
# Tetris for pic-o-pocket
#
# Adapted from games by Fanis
#
# Orientation: pieces fall left→right across the 128px axis.
# x = falling axis (0..GRID_COLS-1), y = vertical axis (0..GRID_ROWS-1)
# Controls:  LEFT/RIGHT = move piece up/down the screen
#            UP         = rotate piece
#            DOWN       = soft-drop (faster fall)

LANDSCAPE = False

import time
import random
from system import sound
from system import idle

# ==============================
# Constants
# ==============================

SEGMENT_SIZE = 7                      # pixel size of one grid cell
GRID_COLS    = 128 // SEGMENT_SIZE    # 18 — falling axis
GRID_ROWS    = 64  // SEGMENT_SIZE    # 9  — vertical axis

INITIAL_DELAY     = 400   # ms between gravity ticks at game start
DELAY_STEP        = 20    # ms removed per speed-up event
MIN_DELAY         = 40    # fastest possible gravity tick
SPEED_UP_INTERVAL = 50000 # ms between automatic speed increases
MOVE_DELAY        = 150   # ms between repeated moves while button held

# All 7 standard tetrominoes (rows = y-slices of the piece)
TETROMINOS = [
    [[1, 1, 1, 1]],           # I
    [[1, 1], [1, 1]],         # O
    [[0, 1, 0], [1, 1, 1]],   # T
    [[1, 0, 0], [1, 1, 1]],   # J
    [[0, 0, 1], [1, 1, 1]],   # L
    [[1, 1, 0], [0, 1, 1]],   # S
    [[0, 1, 1], [1, 1, 0]],   # Z
]


# ==============================
# Helpers
# ==============================

def _rotate(shape):
    # Clockwise 90-degree rotation via transpose + row-reverse
    return [list(row) for row in zip(*shape[::-1])]


# ==============================
# Block
# ==============================

class _Block:
    def __init__(self):
        self.shape = TETROMINOS[random.randint(0, len(TETROMINOS) - 1)]
        self.x = 0
        # Centre the piece vertically on spawn
        self.y = GRID_ROWS // 2 - len(self.shape[0]) // 2

    def rotate(self):
        self.shape = _rotate(self.shape)

    def cells(self):
        # Returns absolute (x, y) grid coords for every filled cell
        return [(self.x + i, self.y + j)
                for i, row in enumerate(self.shape)
                for j, val in enumerate(row) if val]


# ==============================
# Game
# ==============================

class _Game:
    def __init__(self, oled, buttons):
        self.oled    = oled
        self.buttons = buttons
        self.grid    = [[0] * GRID_ROWS for _ in range(GRID_COLS)]
        self.block   = _Block()
        self.score   = 0
        self.delay   = INITIAL_DELAY

        now = time.ticks_ms()
        self.last_tick    = now
        self.last_speedup = now
        self.last_move    = now

        # Previous-frame button states for edge detection
        self.prev_left   = False
        self.prev_right  = False
        self.prev_rotate = False

    def _can_move(self, dx, dy):
        for x, y in self.block.cells():
            nx, ny = x + dx, y + dy
            if nx < 0 or nx >= GRID_COLS or ny < 0 or ny >= GRID_ROWS:
                return False
            if self.grid[nx][ny]:
                return False
        return True

    def _lock(self):
        # Freeze the current block into the grid and spawn the next one
        sound.play_tone(280, 80)  # piece lock thud
        for x, y in self.block.cells():
            self.grid[x][y] = 1
        self.score += 1     
        self.block = _Block()

    def _clear_lines(self):
        # A "line" here is a full column (x-slice) because pieces fall sideways
        full = [i for i in range(GRID_COLS)
                if all(self.grid[i][j] for j in range(GRID_ROWS))]
        if not full:
            return
        self._blast(full)
        for col in full:
            for j in range(GRID_ROWS):
                self.grid[col][j] = 0
            # Shift all columns to the right of the cleared one down by one
            for i in range(col, 0, -1):
                self.grid[i] = self.grid[i - 1][:]
            self.grid[0] = [0] * GRID_ROWS

    def _blast(self, cols):
        sound.play_jing(sound.LINE_CLEAR)
        for _ in range(3):
            for col in cols:
                self.oled.fill_rect(col * SEGMENT_SIZE, 0,
                                    SEGMENT_SIZE, 64, 1)
            self.oled.show()
            sound.update()
            time.sleep(0.05)
            for col in cols:
                self.oled.fill_rect(col * SEGMENT_SIZE, 0,
                                    SEGMENT_SIZE, 64, 0)
            self.oled.show()
            sound.update()
            time.sleep(0.05)

    def update(self):
        now = time.ticks_ms()

        # Increase speed periodically
        if time.ticks_diff(now, self.last_speedup) >= SPEED_UP_INTERVAL:
            self.delay        = max(MIN_DELAY, self.delay - DELAY_STEP)
            self.last_speedup = now

        # Gravity tick — DOWN button halves the delay (soft-drop)
        tick_delay = 40 if self.buttons.down() else self.delay
        if time.ticks_diff(now, self.last_tick) >= tick_delay:
            if self._can_move(1, 0):
                self.block.x += 1
            else:
                self._lock()
                self._clear_lines()
                if not self._can_move(0, 0):
                    return "game_over"
            self.last_tick = now

        now   = time.ticks_ms()
        left  = self.buttons.left()
        right = self.buttons.right()

        # LEFT moves piece toward higher y (down on screen)
        # On fresh press or after hold delay
        if not self.prev_left and left:
            if self._can_move(0, 1):
                self.block.y += 1
                self.last_move = now
        elif left and time.ticks_diff(now, self.last_move) >= MOVE_DELAY:
            if self._can_move(0, 1):
                self.block.y += 1
                self.last_move = now

        # RIGHT moves piece toward lower y (up on screen)
        if not self.prev_right and right:
            if self._can_move(0, -1):
                self.block.y -= 1
                self.last_move = now
        elif right and time.ticks_diff(now, self.last_move) >= MOVE_DELAY:
            if self._can_move(0, -1):
                self.block.y -= 1
                self.last_move = now

        self.prev_left  = left
        self.prev_right = right

        # UP rotates; if the rotated position is invalid, undo (3 more rotations)
        up = self.buttons.up()
        if not self.prev_rotate and up:
            self.block.rotate()
            if not self._can_move(0, 0):
                for _ in range(3):
                    self.block.rotate()
        self.prev_rotate = up

        return None

    def render(self):
        oled = self.oled
        oled.fill(0)
        for x in range(GRID_COLS):
            for y in range(GRID_ROWS):
                if self.grid[x][y]:
                    oled.rect(x * SEGMENT_SIZE, y * SEGMENT_SIZE,
                               SEGMENT_SIZE, SEGMENT_SIZE, 1)
        for x, y in self.block.cells():
            oled.rect(x * SEGMENT_SIZE, y * SEGMENT_SIZE,
                       SEGMENT_SIZE, SEGMENT_SIZE, 1)
        oled.show()

    def game_over_screen(self):
        import framebuf
        import system.scores as scores

        scores.check_and_save("Tetris", self.score, self.oled, self.buttons, LANDSCAPE)
        idle.reset_timer()

        # Draw into a 64×128 portrait canvas, then rotate 90° CW onto the
        # 128×64 landscape display so the text reads upright in portrait hold.
        # The hardware flip (DEFAULT_ROTATION=180) is left untouched so
        # screensavers and the menu continue to display correctly.
        # With flip=True: buffer(bx, by) → physical(127-bx, 63-by).
        # To land canvas(px, py) at physical(127-py, px) we write to buffer(py, 63-px).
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
            renderbuf = self.oled.renderbuf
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
            self.oled.pages_to_update = (1 << self.oled.pages) - 1
            self.oled.show(True)

        _render()

        # Drain any buttons still held from the game ending
        while self.buttons.left() or self.buttons.right():
            time.sleep(0.05)

        while True:
            if idle.system_tick(self.oled, self.buttons):
                _render()
            if self.buttons.right():
                return "restart"
            if self.buttons.left():
                return "menu"
            time.sleep(0.05)


# ==============================
# Entry point
# ==============================

def run(oled, buttons):
    # Outer loop handles restarts without recursive calls
    while True:
        game = _Game(oled, buttons)

        while True:
            result = game.update()
            game.render()
            sound.update()
            idle.temp_tick(oled)
            idle.clock_tick(oled, buttons)
            time.sleep_ms(10)

            if result == "game_over":
                action = game.game_over_screen()
                if action == "menu":
                    return
                break   # "restart" — outer loop creates a fresh _Game
