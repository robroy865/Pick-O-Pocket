# games/Snake.py
# Snake for pic-o-pocket

LANDSCAPE = False

import time
import random
import framebuf as _fb
from system import idle
import system.sound as sound

# Pre-build 90° CCW rotated "q" pixel offsets once at load time
def _make_rotated_q():
    buf = bytearray(8)
    f   = _fb.FrameBuffer(buf, 8, 8, _fb.MONO_VLSB)
    f.text("q", 0, 0, 1)
    return [(sy, 7 - sx) for sx in range(8) for sy in range(8) if f.pixel(sx, sy)]

_Q_CCW = _make_rotated_q()

# ==============================
# Constants
# ==============================

WIDTH, HEIGHT = 128, 64
GRID_SIZE     = 5
COLS          = WIDTH  // GRID_SIZE   # 25
ROWS          = HEIGHT // GRID_SIZE   # 12

INITIAL_DELAY = 150   # ms per snake tick
DELAY_STEP    = 5     # ms removed per apple eaten
MIN_DELAY     = 40    # fastest tick

# Module-level display/button handles — set by run()
_oled    = None
_buttons = None

# Game state globals
snake      = []
direction  = (1, 0)
food       = (0, 0)
game_over  = False
step_delay = INITIAL_DELAY


# ==============================
# Drawing
# ==============================

def _draw_circle(x0, y0, r):
    for dy in range(-r, r + 1):
        for dx in range(-r, r + 1):
            if dx*dx + dy*dy <= r*r:
                _oled.pixel(x0 + dx, y0 + dy, 1)

_APPLE = [
    "00110",
    "01111",
    "11111",
    "01111",
    "00110",
]

def _draw_apple(x, y):
    px, py = x * GRID_SIZE, y * GRID_SIZE
    for j, row in enumerate(_APPLE):
        for i, cell in enumerate(row):
            if cell == "1" and 0 <= px + i < WIDTH and 0 <= py + j < HEIGHT:
                _oled.pixel(px + i, py + j, 1)

def _draw_snake():
    for i, seg in enumerate(snake):
        x, y = seg
        px, py = x * GRID_SIZE, y * GRID_SIZE
        if i == 0:
            _oled.fill_rect(px, py, GRID_SIZE, GRID_SIZE, 1)
            _oled.pixel(px + 1, py + 1, 0)
            _oled.pixel(px + 2, py + 1, 0)
        elif i == len(snake) - 1:
            _draw_circle(px + GRID_SIZE // 2, py + GRID_SIZE // 2, GRID_SIZE // 2 - 1)
        else:
            if i % 2 == 0:
                _oled.fill_rect(px, py, GRID_SIZE, GRID_SIZE, 1)
            else:
                _oled.rect(px, py, GRID_SIZE, GRID_SIZE, 1)

def _draw(quit_hint=False):
    _oled.fill(0)
    _draw_snake()
    _draw_apple(*food)
    if quit_hint:
        for dx, dy in _Q_CCW:
            _oled.pixel(120 + dx, 54 + dy, 1)
    _oled.show()


# ==============================
# Game logic
# ==============================

def _wrap(pos):
    x, y = pos
    return (x % COLS, y % ROWS)

def _check_buttons():
    global direction
    if _buttons.right() and direction != (0, 1):
        direction = (0, -1)
    elif _buttons.left() and direction != (0, -1):
        direction = (0, 1)
    elif _buttons.down() and direction != (-1, 0):
        direction = (1, 0)
    elif _buttons.up() and direction != (1, 0):
        direction = (-1, 0)

def _update_snake():
    global food, game_over, step_delay
    head_x, head_y = snake[0]
    dx, dy = direction
    new_head = _wrap((head_x + dx, head_y + dy))

    if new_head in snake:
        game_over = True
        return

    snake.insert(0, new_head)

    if new_head == food:
        while True:
            food = (random.randint(0, COLS - 1), random.randint(0, ROWS - 1))
            if food not in snake:
                break
        step_delay = max(MIN_DELAY, step_delay - DELAY_STEP)
        sound.play_tone(880, 40)
    else:
        snake.pop()

def _init_game():
    global snake, direction, food, game_over, step_delay
    start_x   = COLS // 2
    start_y   = ROWS // 2
    snake     = [(start_x, start_y), (start_x - 1, start_y), (start_x - 2, start_y)]
    direction = (1, 0)
    food      = (random.randint(0, COLS - 1), random.randint(0, ROWS - 1))
    game_over  = False
    step_delay = INITIAL_DELAY


# ==============================
# Game over screen
# ==============================

def _show_game_over(score):
    import system.scores as scores

    scores.check_and_save("Snake", score, _oled, _buttons, LANDSCAPE)
    best = scores.get_high("Snake")
    idle.reset_timer()

    VIRT_W, VIRT_H = 64, 128
    buf    = bytearray(VIRT_W * VIRT_H // 8)
    canvas = _fb.FrameBuffer(buf, VIRT_W, VIRT_H, _fb.MONO_VLSB)

    score_s = str(score)
    best_s  = str(best)

    canvas.fill(0)
    canvas.text("GAME",                                     16,   8, 1)
    canvas.text("OVER",                                     16,  20, 1)
    canvas.text("Score",                                    12,  38, 1)
    canvas.text(score_s, (64 - len(score_s) * 8) // 2,     50, 1)
    canvas.text("Best",                                     16,  66, 1)
    canvas.text(best_s,  (64 - len(best_s)  * 8) // 2,     78, 1)
    canvas.text("Retry >",                                   4,  94, 1)
    canvas.text("< Menu",                                    8, 108, 1)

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

    _oled    = oled
    _buttons = buttons

    while True:
        _init_game()
        last_tick       = time.ticks_ms()
        down_held_since = 0

        while not game_over:
            _check_buttons()
            sound.update()
            idle.temp_tick(oled)
            idle.clock_tick(oled, buttons)

            # Hold DOWN 1s → quit to game over screen; show 'q' hint while holding
            if _buttons.down():
                if down_held_since == 0:
                    down_held_since = time.ticks_ms()
                elif time.ticks_diff(time.ticks_ms(), down_held_since) >= 1000:
                    while _buttons.down():
                        time.sleep(0.01)
                    break
            else:
                down_held_since = 0

            now = time.ticks_ms()
            if time.ticks_diff(now, last_tick) >= step_delay:
                _update_snake()
                last_tick = now

            _draw(quit_hint=(down_held_since != 0))
            time.sleep_ms(10)

        score  = len(snake) - 3
        action = _show_game_over(score)
        if action == "menu":
            return
