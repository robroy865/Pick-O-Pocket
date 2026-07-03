# screensavers/Eyes.py
# pic-o-pocket eyes screensaver
#
# 10 objects per state, in order:
#   l_sclera  (dx, dy)
#   r_sclera  (dx, dy)
#   l_pupil   (dx, dy)
#   r_pupil   (dx, dy)
#   l_brow    (dx, dy)
#   r_brow    (dx, dy)
#   l_lid_top (rows, tilt)
#   r_lid_top (rows, tilt)
#   l_lid_bot (rows, tilt)
#   r_lid_bot (rows, tilt)
#
# TILT CONVENTION — nose-positive, same value works for both eyes:
#   tilt > 0 : nose side drops/raises more
#   tilt < 0 : cheek side drops/raises more
#   The draw functions automatically mirror for right eye.
#
# BROW TILT — same convention:
#   tilt > 0 : nose end of brow up
#   tilt < 0 : cheek end of brow up
#
# Draw order: scleras → pupils → brows → lids

import time
import random
from system import idle

# ============================================================
# GEOMETRY
# ============================================================

EW  = 29
EH  = 23
BW  = 23
BG  = 5
PR  = 6

L_SCLERA_X = 38
R_SCLERA_X = 90
SCLERA_Y   = 35
L_PUPIL_X  = 38
R_PUPIL_X  = 90
PUPIL_Y    = 35
L_BROW_X   = 38
R_BROW_X   = 90


# ============================================================
# SHAPE TABLES
# ============================================================

_SR = (
    (2,25),(1,27),(1,27),
    (0,29),(0,29),(0,29),(0,29),(0,29),(0,29),(0,29),
    (0,29),(0,29),(0,29),(0,29),(0,29),(0,29),(0,29),
    (0,29),(0,29),(0,29),
    (1,27),(1,27),(2,25),
)

_PR = (
    (-6, 0,1),(-5,-3,7),(-4,-4,9),
    (-3,-5,11),(-2,-5,11),(-1,-5,11),(0,-6,13),
    (1,-5,11),(2,-5,11),(3,-5,11),
    (4,-4,9),(5,-3,7),(6,0,1),
)


# ============================================================
# BROW
# side: -1=left eye (nose=right end)  +1=right eye (nose=left end)
# tilt > 0: nose end up   tilt < 0: cheek end up
# For left eye  (side=-1): nose=right end, so tilt>0 means right end up = inner up
# For right eye (side=+1): nose=left end,  so tilt>0 means left end up
#   — achieved by flipping tilt sign for right eye
# ============================================================

def _brow_scanlines(tilt, side):
    # Mirror horizontally for right eye by reversing the column index.
    # This gives a true horizontal mirror so nose-positive tilt
    # produces the same shape on both sides.
    runs = {}
    for i in range(BW):
        ii = i if side == -1 else (BW - 1 - i)
        y_base = (BW - 1 - ii) * tilt // (BW - 1)
        for j in range(3):
            y = y_base + j
            runs.setdefault(y, [BW, -1])
            runs[y][0] = min(runs[y][0], i)
            runs[y][1] = max(runs[y][1], i)
    return [(x0, y, x1 - x0 + 1) for y, (x0, x1) in sorted(runs.items())]


# ============================================================
# LIDS
# side: -1=left  +1=right
# tilt > 0: nose corner drops more   tilt < 0: cheek corner drops more
# Mirror is achieved by using the mirrored x position in the threshold
# calculation for the right eye — same approach as the brow fix.
# ============================================================

def _lid_top_rows(rows, tilt, side):
    """Upper lid — nose-positive tilt mirrors correctly between eyes."""
    EW1 = EW - 1
    result = []
    for i in range(EH):
        covered = []
        for x in range(EW):
            tx = x if side == -1 else (EW1 - x)
            if i < rows + tx * tilt // EW1:
                covered.append(x)
        if not covered:
            continue
        result.append((covered[0], i, covered[-1] - covered[0] + 1))
    return result


def _lid_bot_rows(rows, tilt, side):
    """Lower lid — nose-positive tilt mirrors correctly between eyes."""
    EW1 = EW - 1
    result = []
    for i in range(EH - 1, -1, -1):
        rfb = EH - 1 - i
        covered = []
        for x in range(EW):
            tx = x if side == -1 else (EW1 - x)
            if rfb < rows + tx * tilt // EW1:
                covered.append(x)
        if not covered:
            continue
        result.append((covered[0], i, covered[-1] - covered[0] + 1))
    return result


# ============================================================
# IDLE
# ============================================================

IDLE = (
    (0, 0),  # l_sclera
    (0, 0),  # r_sclera
    (0, 0),  # l_pupil
    (0, 0),  # r_pupil
    (0, 0),  # l_brow
    (0, 0),  # r_brow
    (0, 0),  # l_lid_top
    (0, 0),  # r_lid_top
    (0, 0),  # l_lid_bot
    (0, 0),  # r_lid_bot
)
IDLE_TILT = (0, 0)


# ============================================================
# DRAW
# ============================================================

def _draw(oled, state, l_brow_tilt, r_brow_tilt):

    ls, rs, lp, rp, lb, rb, llt, rlt, llb, rlb = state

    lsx = L_SCLERA_X + ls[0];  lsy = SCLERA_Y + ls[1]
    rsx = R_SCLERA_X + rs[0];  rsy = SCLERA_Y + rs[1]

    # scleras
    x0 = lsx - (EW >> 1);  y0 = lsy - (EH >> 1)
    for i, (inset, w) in enumerate(_SR):
        oled.hline(x0 + inset, y0 + i, w, 1)

    x0 = rsx - (EW >> 1);  y0 = rsy - (EH >> 1)
    for i, (inset, w) in enumerate(_SR):
        oled.hline(x0 + inset, y0 + i, w, 1)

    # pupils
    px = L_PUPIL_X + lp[0];  py = PUPIL_Y + lp[1]
    for dy, dx, w in _PR:
        oled.hline(px + dx, py + dy, w, 0)
    oled.pixel(px - 2, py - 3, 1)
    oled.pixel(px - 1, py - 3, 1)
    oled.pixel(px - 2, py - 2, 1)

    px = R_PUPIL_X + rp[0];  py = PUPIL_Y + rp[1]
    for dy, dx, w in _PR:
        oled.hline(px + dx, py + dy, w, 0)
    oled.pixel(px - 2, py - 3, 1)
    oled.pixel(px - 1, py - 3, 1)
    oled.pixel(px - 2, py - 2, 1)

    # brows — pass side so tilt mirrors correctly
    bx0 = L_BROW_X + lb[0] - (BW >> 1)
    by0 = lsy - (EH >> 1) - BG - 3 + lb[1]
    for rx, ry, w in _brow_scanlines(l_brow_tilt, -1):
        oled.hline(bx0 + rx, by0 + ry, w, 1)

    bx0 = R_BROW_X + rb[0] - (BW >> 1)
    by0 = rsy - (EH >> 1) - BG - 3 + rb[1]
    for rx, ry, w in _brow_scanlines(r_brow_tilt, 1):
        oled.hline(bx0 + rx, by0 + ry, w, 1)

    # lids — drawn last, on top
    if llt[0] > 0:
        x0 = lsx - (EW >> 1);  y0 = lsy - (EH >> 1)
        for xo, i, w in _lid_top_rows(llt[0], llt[1], -1):
            oled.hline(x0 + xo, y0 + i, w, 0)

    if rlt[0] > 0:
        x0 = rsx - (EW >> 1);  y0 = rsy - (EH >> 1)
        for xo, i, w in _lid_top_rows(rlt[0], rlt[1], 1):
            oled.hline(x0 + xo, y0 + i, w, 0)

    if llb[0] > 0:
        x0 = lsx - (EW >> 1);  y0 = lsy - (EH >> 1)
        for xo, i, w in _lid_bot_rows(llb[0], llb[1], -1):
            oled.hline(x0 + xo, y0 + i, w, 0)

    if rlb[0] > 0:
        x0 = rsx - (EW >> 1);  y0 = rsy - (EH >> 1)
        for xo, i, w in _lid_bot_rows(rlb[0], rlb[1], 1):
            oled.hline(x0 + xo, y0 + i, w, 0)


# ============================================================
# MOVER + PLAYER
# ============================================================

def _move(oled, buttons,
          from_state, to_state,
          from_tilts, to_tilts,
          frames, delay_ms):
    fl, fr = from_tilts
    tl, tr = to_tilts
    for f in range(1, frames + 1):
        if buttons.up() or buttons.down() or buttons.left() or buttons.right():
            return False
        state = []
        for (fx, fy), (tx, ty) in zip(from_state, to_state):
            state.append((
                fx + (tx - fx) * f // frames,
                fy + (ty - fy) * f // frames,
            ))
        l_bt = fl + (tl - fl) * f // frames
        r_bt = fr + (tr - fr) * f // frames
        oled.fill(0)
        _draw(oled, state, l_bt, r_bt)
        oled.show()
        time.sleep_ms(delay_ms)
    return True


def _play(oled, buttons, animation):
    current_state = IDLE
    current_tilts = IDLE_TILT
    for position, frames, delay_ms in animation:
        target_state, target_tilts = position
        ok = _move(oled, buttons,
                   current_state, target_state,
                   current_tilts, target_tilts,
                   frames, delay_ms)
        if not ok:
            return False
        current_state = target_state
        current_tilts = target_tilts
    return True


# ============================================================
# POSITIONS
# All tilts use nose-positive convention.
# Same tilt value on left and right = automatic mirror.
# ============================================================

POS_IDLE = (IDLE, IDLE_TILT)

POS_BLINK = (
    (
        (0, 0),          # l_sclera
        (0, 0),          # r_sclera
        (0, 0),          # l_pupil
        (0, 0),          # r_pupil
        (0, 0),          # l_brow
        (0, 0),          # r_brow
        (EH, 0),         # l_lid_top  fully closed
        (EH, 0),         # r_lid_top  fully closed
        (0, 0),          # l_lid_bot
        (0, 0),          # r_lid_bot
    ),
    IDLE_TILT,
)

POS_WINK_LEFT = (
    (
        (0, 0),          # l_sclera
        (0, 0),          # r_sclera
        (0, 0),          # l_pupil
        (0, 0),          # r_pupil
        (0, 0),          # l_brow
        (0, 0),          # r_brow
        (EH, 0),         # l_lid_top  closed
        (0, 0),          # r_lid_top  open
        (0, 0),          # l_lid_bot
        (0, 0),          # r_lid_bot
    ),
    IDLE_TILT,
)

POS_WINK_RIGHT = (
    (
        (0, 0),          # l_sclera
        (0, 0),          # r_sclera
        (0, 0),          # l_pupil
        (0, 0),          # r_pupil
        (0, 0),          # l_brow
        (0, 0),          # r_brow
        (0, 0),          # l_lid_top  open
        (EH, 0),         # r_lid_top  closed
        (0, 0),          # l_lid_bot
        (0, 0),          # r_lid_bot
    ),
    IDLE_TILT,
)

POS_LOOK_LEFT = (
    (
        (-5,  0),        # l_sclera
        (-5,  0),        # r_sclera
        (-9,  0),        # l_pupil
        (-9,  0),        # r_pupil
        (-2,  0),        # l_brow
        (-2,  0),        # r_brow
        ( 0,  0),        # l_lid_top
        ( 0,  0),        # r_lid_top
        ( 0,  0),        # l_lid_bot
        ( 0,  0),        # r_lid_bot
    ),
    (-3, -3),            # cheek end up = both brows lift on outer edge
)

POS_LOOK_RIGHT = (
    (
        ( 5,  0),        # l_sclera
        ( 5,  0),        # r_sclera
        ( 9,  0),        # l_pupil
        ( 9,  0),        # r_pupil
        ( 2,  0),        # l_brow
        ( 2,  0),        # r_brow
        ( 0,  0),        # l_lid_top
        ( 0,  0),        # r_lid_top
        ( 0,  0),        # l_lid_bot
        ( 0,  0),        # r_lid_bot
    ),
    (-3, -3),            # same as look_left — cheek end up, mirrors automatically
)

POS_LOOK_UP = (
    (
        ( 0, -5),        # l_sclera
        ( 0, -5),        # r_sclera
        ( 0, -10),        # l_pupil
        ( 0, -10),        # r_pupil
        ( 0, -3),        # l_brow
        ( 0, -3),        # r_brow
        ( 0,  0),        # l_lid_top
        ( 0,  0),        # r_lid_top
        ( 0,  0),        # l_lid_bot
        ( 0,  0),        # r_lid_bot
    ),
    IDLE_TILT,
)

POS_LOOK_DOWN = (
    (
        ( 0,  5),        # l_sclera
        ( 0,  5),        # r_sclera
        ( 0,  8),        # l_pupil
        ( 0,  8),        # r_pupil
        ( 0,  2),        # l_brow
        ( 0,  2),        # r_brow
        ( 0,  0),        # l_lid_top
        ( 0,  0),        # r_lid_top
        ( 0,  0),        # l_lid_bot
        ( 0,  0),        # r_lid_bot
    ),
    IDLE_TILT,
)

POS_SLEEPY = (
    (
        ( 0,  1),        # l_sclera
        ( 0,  1),        # r_sclera
        ( 0,  3),        # l_pupil
        ( 0,  3),        # r_pupil
        ( 0,  2),        # l_brow
        ( 0,  2),        # r_brow
        (EH*2//3, 0),    # l_lid_top  66% closed
        (EH*2//3, 0),    # r_lid_top  66% closed
        ( 0,  0),        # l_lid_bot
        ( 0,  0),        # r_lid_bot
    ),
    (2, 2),              # nose end up = inner brow heavy look
)

POS_ANGRY = (
    (
        ( 0,  1),        # l_sclera
        ( 0,  1),        # r_sclera
        ( 0,  1),        # l_pupil  pupils down
        ( 0,  1),        # r_pupil
        ( 0,  0),        # l_brow
        ( 0,  0),        # r_brow
        (EH//3, 5),      # l_lid_top  nose corner drops more
        (EH//3, 5),      # r_lid_top  same value — auto mirrors
        ( 0,  0),        # l_lid_bot
        ( 0,  0),        # r_lid_bot
    ),
    (-6, -6),              # nose end up = V brows — auto mirrors
)

POS_VERY_ANGRY = (
    (
        ( 0,  2),        # l_sclera
        ( 0,  2),        # r_sclera
        ( 0,  6),        # l_pupil
        ( 0,  6),        # r_pupil
        ( 0,  4),        # l_brow
        ( 0,  4),        # r_brow
        (EH//2, 7),      # l_lid_top
        (EH//2, 7),      # r_lid_top  same value — auto mirrors
        ( 0,  0),        # l_lid_bot
        ( 0,  0),        # r_lid_bot
    ),
    (-8, -8),
)

POS_SURPRISED = (
    (
        (-3, -1),        # l_sclera  out and up
        ( 3, -1),        # r_sclera
        (-3, -4),        # l_pupil
        ( 3, -4),        # r_pupil
        (-2, -5),        # l_brow  out and up
        ( 2, -5),        # r_brow
        ( 0,  0),        # l_lid_top  wide open
        ( 0,  0),        # r_lid_top
        ( 0,  0),        # l_lid_bot
        ( 0,  0),        # r_lid_bot
    ),
    (-3, -3),            # cheek end up — auto mirrors outward on both sides
)

POS_HAPPY = (
    (
        ( 0,  0),        # l_sclera
        ( 0,  0),        # r_sclera
        ( 0,  1),        # l_pupil
        ( 0,  1),        # r_pupil
        ( 0, -2),        # l_brow  raised
        ( 0, -2),        # r_brow
        ( 0,  0),        # l_lid_top
        ( 0,  0),        # r_lid_top
        (3, -3),         # l_lid_bot  cheek corner rises more = inward squint
        (3, -3),         # r_lid_bot  same value — auto mirrors
    ),
    (-3, -3),            # cheek end up = relaxed happy arch
)

POS_SAD = (
    (
        ( 0,  5),        # l_sclera
        ( 0,  5),        # r_sclera
        ( 0,  10),        # l_pupil
        ( 0,  10),        # r_pupil
        ( 0,  0),        # l_brow
        ( 0,  0),        # r_brow
        ( 0,  0),        # l_lid_top
        ( 0,  0),        # r_lid_top
        ( 0,  0),        # l_lid_bot
        ( 0,  0),        # r_lid_bot
    ),
    (5, 5),            # cheek end up = /\ sad brows — auto mirrors
)

POS_CONFUSED = (
    (
        (-3,  0),        # l_sclera
        (3,  0),        # r_sclera
        (-10,  0),        # l_pupil
        (10,  0),        # r_pupil
        ( 0,  0),        # l_brow
        ( 0,  0),        # r_brow
        ( 0,  0),        # l_lid_top
        ( 0,  0),        # r_lid_top
        ( 0,  0),        # l_lid_bot
        ( 0,  0),        # r_lid_bot
    ),
    (2, 2),             # left cheek-up, right nose-up = asymmetric
)

POS_SILLY = (
    (
        (-3,  0),        # l_sclera
        (3,  0),        # r_sclera
        (8,  0),        # l_pupil
        (-8,  0),        # r_pupil
        ( 0,  0),        # l_brow
        ( 0,  0),        # r_brow
        ( 0,  0),        # l_lid_top
        ( 0,  0),        # r_lid_top
        ( 0,  0),        # l_lid_bot
        ( 0,  0),        # r_lid_bot
    ),
    (3, 3),             # left cheek-up, right nose-up = asymmetric
)

POS_SUSPICIOUS = (
    (
        ( 0,  0),        # l_sclera
        ( 0,  0),        # r_sclera
        (-3,  0),        # l_pupil
        (-3,  0),        # r_pupil
        ( 0,  0),        # l_brow
        ( 0,  0),        # r_brow
        (EH//3, 0),      # l_lid_top  nose corner drops
        (EH//3, 0),      # r_lid_top  auto mirrors
        ( 0,  0),        # l_lid_bot
        ( 0,  0),        # r_lid_bot
    ),
    (-4, -4),              # nose end up — auto mirrors
)

POS_SKEPTICAL = (
    (
        ( 0,  -5),        # l_sclera
        ( 0,  -2),        # r_sclera
        ( 0,  -5),        # l_pupil
        ( 0,  -2),        # r_pupil
        ( 0,  0),        # l_brow
        ( 0,  0),        # r_brow
        (EH//4, 2),      # l_lid_top  cheek corner drops = slanted
        ( 0,  0),        # r_lid_top  open
        ( 0,  0),        # l_lid_bot
        ( 0,  0),        # r_lid_bot
    ),
    (-5, -2),             # left cheek-up, right flat
)

POS_DART_LEFT = (
    (
        (-4,  0),        # l_sclera
        (-4,  0),        # r_sclera
        (-8,  0),        # l_pupil
        (-8,  0),        # r_pupil
        ( 0,  0),        # l_brow
        ( 0,  0),        # r_brow
        ( 0,  0),        # l_lid_top
        ( 0,  0),        # r_lid_top
        ( 0,  0),        # l_lid_bot
        ( 0,  0),        # r_lid_bot
    ),
    IDLE_TILT,
)

POS_DART_RIGHT = (
    (
        ( 4,  0),        # l_sclera
        ( 4,  0),        # r_sclera
        ( 8,  0),        # l_pupil
        ( 8,  0),        # r_pupil
        ( 0,  0),        # l_brow
        ( 0,  0),        # r_brow
        ( 0,  0),        # l_lid_top
        ( 0,  0),        # r_lid_top
        ( 0,  0),        # l_lid_bot
        ( 0,  0),        # r_lid_bot
    ),
    IDLE_TILT,
)

# ---- FURTIVE ----
POS_FURTIVE_BASE = (
    (
        ( 0,  0), ( 0,  0), ( 0,  0), ( 0,  0),
        ( 0,  1), ( 0,  1),
        (EH//3, 0), (EH//3, 0), (0, 0), (0, 0),
    ),
    (-3, -3),
)

POS_FURTIVE_LEFT = (
    (
        (-4,  0), (-4,  0), (-7,  0), (-7,  0),
        (-1,  1), (-1,  1),
        (EH//3, 0), (EH//3, 0), (0, 0), (0, 0),
    ),
    (-3, -3),
)

POS_FURTIVE_RIGHT = (
    (
        ( 4,  0), ( 4,  0), ( 7,  0), ( 7,  0),
        ( 1,  1), ( 1,  1),
        (EH//3, 0), (EH//3, 0), (0, 0), (0, 0),
    ),
    (-3, -3),
)

# ---- LOOK UP RIGHT ----
POS_LOOK_UP_RIGHT = (
    (
        ( 4, -7),        # l_sclera  right and up
        ( 4, -7),        # r_sclera  right and up
        ( 7,-11),        # l_pupil   right and up
        ( 7,-11),        # r_pupil   right and up
        ( 3, -3),        # l_brow    follows
        ( 3, -3),        # r_brow    follows
        ( 0,  0),        # l_lid_top
        ( 0,  0),        # r_lid_top
        ( 0,  0),        # l_lid_bot
        ( 0,  0),        # r_lid_bot
    ),
    (0, 0),
)



# ============================================================
# ANIMATIONS
# ============================================================

ANIM_BLINK = (
    (POS_BLINK, 3, 20),
    (POS_BLINK, 2, 20),
    (POS_IDLE,  3, 20),
)

ANIM_WINK_LEFT = (
    (POS_WINK_LEFT, 3, 20),
    (POS_WINK_LEFT, 8, 20),
    (POS_IDLE,      3, 20),
)

ANIM_WINK_RIGHT = (
    (POS_WINK_RIGHT, 3, 20),
    (POS_WINK_RIGHT, 8, 20),
    (POS_IDLE,       3, 20),
)

ANIM_LOOK_LEFT = (
    (POS_LOOK_LEFT, 8,  30),
    (POS_LOOK_LEFT, 50, 20),
    (POS_IDLE,      8,  30),
)

ANIM_LOOK_RIGHT = (
    (POS_LOOK_RIGHT, 8,  30),
    (POS_LOOK_RIGHT, 50, 20),
    (POS_IDLE,       8,  30),
)

ANIM_LOOK_UP = (
    (POS_LOOK_UP, 8,  30),
    (POS_LOOK_UP, 50, 20),
    (POS_IDLE,    8,  30),
)

ANIM_LOOK_DOWN = (
    (POS_LOOK_DOWN, 8,  30),
    (POS_LOOK_DOWN, 50, 20),
    (POS_IDLE,      8,  30),
)

ANIM_SLEEPY = (
    (POS_SLEEPY, 15, 30),
    (POS_SLEEPY, 60, 20),
    (POS_IDLE,   12, 30),
)

ANIM_ANGRY = (
    (POS_ANGRY, 8,  25),
    (POS_ANGRY, 50, 20),
    (POS_IDLE,  8,  25),
)

ANIM_VERY_ANGRY = (
    (POS_VERY_ANGRY, 6,  25),
    (POS_VERY_ANGRY, 50, 20),
    (POS_IDLE,       8,  25),
)

ANIM_SURPRISED = (
    (POS_SURPRISED, 4,  20),
    (POS_SURPRISED, 40, 20),
    (POS_IDLE,      8,  25),
)

ANIM_HAPPY = (
    (POS_HAPPY, 8,  25),
    (POS_HAPPY, 50, 20),
    (POS_IDLE,  8,  25),
)

ANIM_SAD = (
    (POS_SAD, 12, 30),
    (POS_SAD, 60, 20),
    (POS_IDLE, 10, 30),
)

ANIM_CONFUSED = (
    (POS_CONFUSED, 8,  25),
    (POS_CONFUSED, 50, 20),
    (POS_IDLE,     8,  25),
)

ANIM_SILLY = (
    (POS_SILLY, 8,  25),
    (POS_SILLY, 50, 20),
    (POS_IDLE,     8,  25),
)

ANIM_SUSPICIOUS = (
    (POS_SUSPICIOUS, 8,  25),
    (POS_SUSPICIOUS, 50, 20),
    (POS_IDLE,       8,  25),
)

ANIM_SKEPTICAL = (
    (POS_SKEPTICAL, 8,  25),
    (POS_SKEPTICAL, 50, 20),
    (POS_IDLE,      8,  25),
)

ANIM_DART_LEFT = (
    (POS_DART_LEFT,  2, 15),
    (POS_DART_LEFT,  3, 20),
    (POS_IDLE,       2, 15),
)

ANIM_DART_RIGHT = (
    (POS_DART_RIGHT, 2, 15),
    (POS_DART_RIGHT, 3, 20),
    (POS_IDLE,       2, 15),
)

ANIM_FURTIVE = (
    (POS_FURTIVE_BASE,  6, 25),
    (POS_FURTIVE_LEFT,  4, 20),
    (POS_FURTIVE_LEFT,  8, 20),
    (POS_FURTIVE_RIGHT, 3, 15),
    (POS_FURTIVE_RIGHT, 5, 20),
    (POS_FURTIVE_LEFT,  3, 15),
    (POS_FURTIVE_LEFT,  6, 20),
    (POS_IDLE,          8, 25),
)



ANIM_LOOK_UP_RIGHT = (
    (POS_LOOK_UP_RIGHT, 8,  30),
    (POS_LOOK_UP_RIGHT, 40, 20),
    (POS_IDLE,          8,  30),
)

ANIM_EYE_ROLL = (
    (POS_LOOK_UP,       4, 13),   # look up
    (POS_LOOK_UP_RIGHT, 4, 13),   # sweep up-right
    (POS_LOOK_RIGHT,    4, 13),   # sweep right
    (POS_LOOK_DOWN,     4, 13),   # sweep down
    (POS_IDLE,          4, 13),   # return
)

# ============================================================
# MAIN LOOP
# ============================================================



_SEQUENCE = (
    ANIM_BLINK,
    ANIM_LOOK_LEFT,
    ANIM_LOOK_RIGHT,
    ANIM_LOOK_UP,
    ANIM_LOOK_DOWN,
    ANIM_DART_LEFT,
    ANIM_DART_RIGHT,
    ANIM_WINK_LEFT,
    ANIM_WINK_RIGHT,
    ANIM_HAPPY,
    ANIM_SURPRISED,
    ANIM_ANGRY,
    ANIM_VERY_ANGRY,
    ANIM_SAD,
    ANIM_EYE_ROLL,
    ANIM_SLEEPY,
    ANIM_CONFUSED,
    ANIM_SUSPICIOUS,
    ANIM_SILLY,
    ANIM_SKEPTICAL,
    ANIM_FURTIVE,
    ANIM_LOOK_UP_RIGHT,
)

_INTERVAL_MS = 1000


# Add or remove animations here to control what runs
RUNNING_ANIMS = (
    ANIM_BLINK,
    ANIM_LOOK_LEFT,
    ANIM_LOOK_RIGHT,
    ANIM_LOOK_UP,
    ANIM_LOOK_DOWN,
   # ANIM_DART_LEFT,
   # ANIM_DART_RIGHT,
   # ANIM_WINK_LEFT,
    ANIM_WINK_RIGHT,
    ANIM_HAPPY,
    ANIM_SURPRISED,
    ANIM_ANGRY,
    ANIM_VERY_ANGRY,
    ANIM_SAD,
    ANIM_EYE_ROLL,
    ANIM_SLEEPY,
    ANIM_CONFUSED,
    ANIM_SUSPICIOUS,
    ANIM_SILLY,
    ANIM_SKEPTICAL,
    ANIM_FURTIVE,
    ANIM_LOOK_UP_RIGHT,

)

_MIN_INTERVAL_MS = 500
_MAX_INTERVAL_MS = 3000


def run(oled, buttons, duration_ms=None):

    start_ms     = time.ticks_ms()
    last_anim_ms = time.ticks_ms()
    next_interval = 1000

    while True:

        # --- system checks ---
        #sound.update()
        idle.temp_tick(oled)
        # ---------------------

        if buttons.up() or buttons.down() or buttons.left() or buttons.right():
            return "button"

        now = time.ticks_ms()
        if time.ticks_diff(now, last_anim_ms) >= next_interval:
            last_anim_ms  = now
            next_interval = random.randint(_MIN_INTERVAL_MS, _MAX_INTERVAL_MS)
            anim = RUNNING_ANIMS[random.randint(0, len(RUNNING_ANIMS) - 1)]
            if not _play(oled, buttons, anim):
                return "button"

        oled.fill(0)
        _draw(oled, IDLE, 0, 0)
        oled.show()

        if duration_ms is not None:
            if time.ticks_diff(time.ticks_ms(), start_ms) > duration_ms:
                return "timeout"