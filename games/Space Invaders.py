# games/Space Invaders.py
# Vertical Space Invaders for pic-o-pocket
#
# Adapted from games by Fanis

LANDSCAPE = False

# Virtual screen: 64 wide x 128 tall (portrait)
# draw_pixel() rotates onto the physical 128x64 display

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

class Particle:
    def __init__(self, x, y):
        self.x = x
        self.y = y
        self.vx = random.uniform(-1.5, 1.5)
        self.vy = random.uniform(-1.5, 1.5)
        self.life = random.randint(10, 20)

    def update(self):
        self.x += self.vx
        self.y += self.vy
        self.life -= 1

    def is_alive(self):
        return self.life > 0


# === Configurable Parameters ===
enemy_size             = 4
enemy_columns          = 8
enemy_rows             = 5
movement_y             = 3       # vertical movement step in pixels
movedown_interval_time = 1500    # ms
next_wave_time         = 50      # ms reduction per wave
reset_movedown_interval_time = movedown_interval_time + next_wave_time

# Virtual screen dimensions (portrait)
WIDTH  = 64
HEIGHT = 128

minimum_movedown_time = 200

# Module-level display/button handles — set by run()
_oled    = None
_buttons = None

# Game state globals
ship_x              = WIDTH  // 2
ship_y              = HEIGHT - 8
bullets             = []
particles           = []
enemies             = []
enemy_dir           = 1
last_shot_time      = 0
last_move_down_time = 0
level               = 0
score               = 0 #reset score  
game_over           = False


# ==============================
# Drawing helpers
# Rotates virtual 64x128 portrait onto physical 128x64 landscape
# ==============================

def draw_pixel(x, y, color=1):
    if 0 <= x < WIDTH and 0 <= y < HEIGHT:
        _oled.pixel(y, 63 - x, color)

def draw_rect(x, y, w, h, color=1):
    for dx in range(w):
        for dy in range(h):
            draw_pixel(x + dx, y + dy, color)

def draw_enemy(x, y):
    shape = [
        " 1 1 ",
        "11111",
        "1 1 1",
        " 1 1 ",
        "1   1"
    ]
    for row_idx, row in enumerate(shape):
        for col_idx, pixel in enumerate(row):
            if pixel == "1":
                draw_pixel(x + col_idx, y + row_idx)

def draw_ship():
    draw_pixel(ship_x + 3, ship_y)
    draw_pixel(ship_x + 2, ship_y + 1)
    draw_pixel(ship_x + 3, ship_y + 1)
    draw_pixel(ship_x + 4, ship_y + 1)
    draw_pixel(ship_x + 1, ship_y + 2)
    draw_pixel(ship_x + 2, ship_y + 2)
    draw_pixel(ship_x + 3, ship_y + 2)
    draw_pixel(ship_x + 4, ship_y + 2)
    draw_pixel(ship_x + 5, ship_y + 2)
    draw_pixel(ship_x,     ship_y + 3)
    draw_pixel(ship_x + 1, ship_y + 3)
    draw_pixel(ship_x + 2, ship_y + 3)
    draw_pixel(ship_x + 3, ship_y + 3)
    draw_pixel(ship_x + 4, ship_y + 3)
    draw_pixel(ship_x + 5, ship_y + 3)
    draw_pixel(ship_x + 6, ship_y + 3)
    draw_pixel(ship_x + 2, ship_y + 4)
    draw_pixel(ship_x + 3, ship_y + 4)
    draw_pixel(ship_x + 4, ship_y + 4)

def draw_bullets():
    for b in bullets:
        draw_pixel(b[0], b[1])

def draw_enemies():
    for e in enemies:
        draw_enemy(e[0], e[1])


# ==============================
# Game logic
# ==============================

def update_bullets():
    global bullets
    new_bullets = []
    for b in bullets:
        b[1] -= 4
        if b[1] > 0:
            new_bullets.append(b)
    bullets = new_bullets

def check_collisions():
    global bullets, enemies, score
    new_bullets = []
    for b in bullets:
        hit = False
        for e in enemies:
            if e[0] <= b[0] <= e[0] + enemy_size and e[1] <= b[1] <= e[1] + enemy_size:
                enemies.remove(e)
                score += 1
                sound.play_tone(500, 20)
                for _ in range(10):
                    particles.append(Particle(e[0] + enemy_size // 2, e[1] + enemy_size // 2))
                hit = True
                break
        if not hit:
            new_bullets.append(b)
    bullets = new_bullets

def update_enemies():
    global enemy_dir, game_over, last_move_down_time

    now = time.ticks_ms()

    move_down = False
    for e in enemies:
        e[0] += enemy_dir
        if e[0] <= 0 or e[0] >= WIDTH - enemy_size:
            enemy_dir *= -1
            move_down = True
            break

    if time.ticks_diff(now, last_move_down_time) >= movedown_interval_time:
        for e in enemies:
            e[1] += movement_y
            if e[1] + enemy_size >= HEIGHT:
                game_over = True
                break
        last_move_down_time = now

def spawn_enemies():
    global enemies, movedown_interval_time
    enemies = []
    spacing_x = (WIDTH - (enemy_columns * 5)) // (enemy_columns + 1)
    spacing_y = 6
    for row in range(enemy_rows):
        for col in range(enemy_columns):
            x = spacing_x + col * (enemy_size + spacing_x)
            y = 10 + row * (enemy_size + spacing_y)
            enemies.append([x, y])
    movedown_interval_time = max(minimum_movedown_time, movedown_interval_time - next_wave_time)

def update_particles():
    global particles
    new_particles = []
    for p in particles:
        p.update()
        if p.is_alive():
            draw_pixel(int(p.x), int(p.y))
            new_particles.append(p)
    particles = new_particles

def show_game_over():
    import system.scores as scores

    scores.check_and_save("Space Invaders", score, _oled, _buttons, LANDSCAPE)
    idle.reset_timer()

    # Draw into a 64×128 portrait canvas, then rotate 90° CW onto the
    # 128×64 landscape display so the text reads upright in portrait hold.
    VIRT_W, VIRT_H = 64, 128
    buf    = bytearray(VIRT_W * VIRT_H // 8)
    canvas = _fb.FrameBuffer(buf, VIRT_W, VIRT_H, _fb.MONO_VLSB)

    canvas.fill(0)
    canvas.text("GAME",          16,  10, 1)
    canvas.text("OVER",          16,  24, 1)
    canvas.text("Score",         12,  50, 1)
    canvas.text(str(score),      28,  62, 1)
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
    global ship_x, ship_y, bullets, particles, enemies
    global enemy_dir, last_shot_time, last_move_down_time
    global level, score, game_over, movedown_interval_time

    _oled    = oled
    _buttons = buttons

    while True:  # outer loop handles restarts
        ship_x    = WIDTH  // 2
        ship_y    = HEIGHT - 8
        bullets   = []
        particles = []
        enemies   = []
        enemy_dir = 1
        last_shot_time = time.ticks_ms()
        level     = 0
        score     = 0
        game_over = False
        movedown_interval_time = reset_movedown_interval_time
        spawn_enemies()
        last_move_down_time = time.ticks_ms()
        down_held_since = 0

        while True:  # inner game loop

            if game_over:
                action = show_game_over()
                if action == "menu":
                    return
                break  # restart — outer loop reinitializes

            # Hold DOWN for 1 s to quit to menu
            if _buttons.down():
                if down_held_since == 0:
                    down_held_since = time.ticks_ms()
                elif time.ticks_diff(time.ticks_ms(), down_held_since) >= 1000:
                    while _buttons.down():
                        time.sleep(0.01)
                    action = show_game_over()
                    if action == "menu":
                        return
                    break
            else:
                down_held_since = 0

            # Input
            if _buttons.left():
                ship_x = max(0, ship_x - 2)
            if _buttons.right():
                ship_x = min(WIDTH - 7, ship_x + 2)
            if _buttons.up() and time.ticks_diff(time.ticks_ms(), last_shot_time) > 300:
                bullets.append([ship_x + 3, ship_y])
                last_shot_time = time.ticks_ms()

            # Update
            update_bullets()
            check_collisions()
            update_enemies()
            if not enemies:
                level += 1
                score += 20
                sound.play_blocking(sound.LEVEL_UP)
                spawn_enemies()

            sound.update()
            idle.temp_tick(oled)
            idle.clock_tick(oled, buttons)

            # Draw
            _oled.fill(0)
            update_particles()
            draw_ship()
            draw_bullets()
            draw_enemies()
            if down_held_since != 0:
                for dx, dy in _Q_CCW:
                    _oled.pixel(120 + dx, 54 + dy, 1)
            _oled.show()

            time.sleep(0.05)
