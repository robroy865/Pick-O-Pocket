# games/Tick Tac Toe.py
# Tic-tac-toe for pic-o-pocket — landscape 128x64
#
# Player = O   AI = X
# AI uses rule-based strategy with configurable random chance
#
# Controls:
#   UP         = place mark
#   RIGHT      = move cursor right (wraps)
#   DOWN       = move cursor down  (wraps)
#   Hold LEFT  = back to menu (2 s)

import time
import random
from system import idle
import system.sound as sound

AI_RANDOM_CHANCE = 0.3  # 0.0 = unbeatable, 1.0 = fully random

_oled    = None
_buttons = None

CELL    = 18
GRID_X  = (96 - CELL * 3) // 2   # 21 — centred in left 96px panel
GRID_Y  = (64 - CELL * 3) // 2   # 5
PANEL_X  = 98
LANDSCAPE = True  # landscape preview in menu (blocks bottom 25%, not right 25%)

EMPTY  = 0
PLAYER = 1
AI     = 2

WINS = [
    (0,1,2),(3,4,5),(6,7,8),
    (0,3,6),(1,4,7),(2,5,8),
    (0,4,8),(2,4,6)
]


def _empty_board():
    return [EMPTY] * 9


def _check_winner(board):
    for a, b, c in WINS:
        if board[a] != EMPTY and board[a] == board[b] == board[c]:
            return board[a]
    return EMPTY


def _is_full(board):
    return all(c != EMPTY for c in board)


# ==============================
# Rule-based AI
# ==============================

def _find_winning_move(board, who):
    for a, b, c in WINS:
        cells = [board[a], board[b], board[c]]
        idxs  = [a, b, c]
        if cells.count(who) == 2 and cells.count(EMPTY) == 1:
            return idxs[cells.index(EMPTY)]
    return -1


def _ai_move(board, is_first_move):
    free = [i for i in range(9) if board[i] == EMPTY]

    if is_first_move or random.random() < AI_RANDOM_CHANCE:
        return random.choice(free)

    m = _find_winning_move(board, AI)
    if m != -1:
        return m

    m = _find_winning_move(board, PLAYER)
    if m != -1:
        return m

    if board[4] == EMPTY:
        return 4

    for mine, opp in ((0,8),(2,6),(6,2),(8,0)):
        if board[opp] == PLAYER and board[mine] == EMPTY:
            return mine

    for i in (0, 2, 6, 8):
        if board[i] == EMPTY:
            return i

    for i in (1, 3, 5, 7):
        if board[i] == EMPTY:
            return i

    return free[0]


# ==============================
# Drawing
# ==============================

def _draw_board(board, cursor, left_held=False):
    oled = _oled
    oled.fill(0)

    # Grid lines
    for i in range(4):
        oled.vline(GRID_X + i * CELL, GRID_Y, CELL * 3, 1)
        oled.hline(GRID_X, GRID_Y + i * CELL, CELL * 3, 1)

    # Pieces
    for idx in range(9):
        row = idx // 3
        col = idx % 3
        cx  = GRID_X + col * CELL + CELL // 2
        cy  = GRID_Y + row * CELL + CELL // 2
        r   = CELL // 2 - 3
        if board[idx] == PLAYER:
            _draw_circle(cx, cy, r)
        elif board[idx] == AI:
            oled.line(cx-r, cy-r, cx+r, cy+r, 1)
            oled.line(cx+r, cy-r, cx-r, cy+r, 1)

    # Cursor highlight
    row = cursor // 3
    col = cursor % 3
    oled.rect(GRID_X + col * CELL + 1, GRID_Y + row * CELL + 1, CELL - 2, CELL - 2, 1)

    # Right panel: button legend
    oled.text("> M", PANEL_X, 10, 1)
    oled.text("v M", PANEL_X, 24, 1)
    oled.text("^ S", PANEL_X, 38, 1)
    if left_held:
        oled.fill_rect(PANEL_X - 1, 50, 30, 12, 1)
        oled.text("< B", PANEL_X, 52, 0)
    else:
        oled.text("< B", PANEL_X, 52, 1)

    oled.show()


def _draw_circle(cx, cy, r):
    oled = _oled
    x, y, err = r, 0, 0
    while x >= y:
        oled.pixel(cx+x, cy+y, 1); oled.pixel(cx-x, cy+y, 1)
        oled.pixel(cx+x, cy-y, 1); oled.pixel(cx-x, cy-y, 1)
        oled.pixel(cx+y, cy+x, 1); oled.pixel(cx-y, cy+x, 1)
        oled.pixel(cx+y, cy-x, 1); oled.pixel(cx-y, cy-x, 1)
        y   += 1
        err += 2*y + 1
        if 2*(err-x) + 1 > 0:
            x   -= 1
            err += 1 - 2*x


def _draw_result_full(msg, wins, losses, draws, streak):
    """Full 128x64 landscape result screen."""
    oled = _oled
    oled.fill(0)
    x = (128 - len(msg) * 8) // 2
    oled.text(msg, x, 6, 1)
    oled.hline(4, 18, 120, 1)
    wld = "W/L/D: " + str(wins) + "/" + str(losses) + "/" + str(draws)
    oled.text(wld, (128 - len(wld) * 8) // 2, 26, 1)
    stk = "Streak: " + str(streak)
    oled.text(stk, (128 - len(stk) * 8) // 2, 40, 1)
    oled.text("< menu  replay >", 0, 54, 1)
    oled.show()


# ==============================
# Game loop
# ==============================

def _game_loop(streak, best_streak, wins, losses, draws, ai_starts):

    board        = _empty_board()
    cursor       = 4
    ai_has_moved = False

    if ai_starts:
        ai_idx        = _ai_move(board, is_first_move=True)
        board[ai_idx] = AI
        ai_has_moved  = True

    _draw_board(board, cursor)

    last_up = last_down = last_right = False
    left_held_since = 0

    while True:

        if idle.system_tick(_oled, _buttons):
            _draw_board(board, cursor, left_held_since != 0)

        up    = _buttons.up()
        down  = _buttons.down()
        left  = _buttons.left()
        right = _buttons.right()

        sound.update()

        # Hold LEFT 1s → quit to result screen; highlight < B on first press
        if left:
            if left_held_since == 0:
                left_held_since = time.ticks_ms()
                _draw_board(board, cursor, True)
            elif time.ticks_diff(time.ticks_ms(), left_held_since) >= 1000:
                while _buttons.left():
                    time.sleep(0.01)
                _draw_result_full("  QUIT  ", wins, losses, draws, streak)
                return _wait_next(streak, best_streak, wins, losses, draws, not ai_starts)
        else:
            if left_held_since != 0:
                _draw_board(board, cursor, False)
            left_held_since = 0

        # Cursor movement — RIGHT and DOWN, both wrap
        moved = False

        if right and not last_right:
            col    = cursor % 3
            cursor = (cursor // 3) * 3 + (col + 1) % 3
            moved  = True

        if down and not last_down:
            cursor = (cursor + 3) % 9
            moved  = True

        if moved:
            sound.play_tone(700, 12)
            _draw_board(board, cursor)

        # UP = place mark
        if up and not last_up:
            if board[cursor] == EMPTY:
                board[cursor] = PLAYER
                sound.play_tone(900, 20)
                _draw_board(board, cursor)

                result = _check_winner(board)
                if result == PLAYER:
                    wins       += 1
                    streak     += 1
                    best_streak = max(best_streak, streak)
                    sound.play_blocking(sound.CONFIRM)
                    _draw_result_full("YOU WIN!", wins, losses, draws, streak)
                    return _wait_next(streak, best_streak, wins, losses, draws, not ai_starts)

                if _is_full(board):
                    draws += 1
                    sound.play_blocking(sound.BACK)
                    _draw_result_full("  DRAW  ", wins, losses, draws, streak)
                    return _wait_next(streak, best_streak, wins, losses, draws, not ai_starts)

                # AI move
                sound.stop()
                ai_idx        = _ai_move(board, is_first_move=not ai_has_moved)
                ai_has_moved  = True
                board[ai_idx] = AI
                sound.play_tone(400, 80)
                _draw_board(board, cursor)

                result = _check_winner(board)
                if result == AI:
                    losses += 1
                    streak  = 0
                    sound.play_blocking(sound.GAME_OVER)
                    _draw_result_full(" AI WINS", wins, losses, draws, streak)
                    return _wait_next(streak, best_streak, wins, losses, draws, not ai_starts)

                if _is_full(board):
                    draws += 1
                    sound.play_blocking(sound.BACK)
                    _draw_result_full("  DRAW  ", wins, losses, draws, streak)
                    return _wait_next(streak, best_streak, wins, losses, draws, not ai_starts)

            else:
                sound.play_tone(200, 80)  # occupied cell

        last_up    = up
        last_down  = down
        last_right = right

        time.sleep(0.05)


def _wait_next(streak, best_streak, wins, losses, draws, next_ai_starts):
    while _buttons.left() or _buttons.right():
        time.sleep(0.05)

    while True:
        if idle.system_tick(_oled, _buttons):
            pass

        sound.update()

        if _buttons.right():
            while _buttons.right():
                time.sleep(0.05)
            return "play", streak, best_streak, wins, losses, draws, next_ai_starts

        if _buttons.left():
            while _buttons.left():
                time.sleep(0.05)
            return "menu", streak, best_streak, wins, losses, draws, next_ai_starts

        time.sleep(0.05)


# ==============================
# Entry point
# ==============================

def run(oled, buttons):
    global _oled, _buttons
    _oled    = oled
    _buttons = buttons

    random.seed(time.ticks_ms())

    streak      = 0
    best_streak = 0
    wins        = 0
    losses      = 0
    draws       = 0
    ai_starts   = random.choice([True, False])

    while True:
        action, streak, best_streak, wins, losses, draws, ai_starts = _game_loop(
            streak, best_streak, wins, losses, draws, ai_starts
        )

        if action == "menu":
            import system.scores as scores
            scores.check_and_save("Tick Tac Toe", best_streak, oled, buttons, LANDSCAPE)
            idle.reset_timer()
            return
        # "play" — ai_starts already flipped for next game
