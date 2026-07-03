# system/scores.py
# High-score tracking for pic-o-pocket.
# Persists to data/scores.json:
#   {"tetris": {"name": "AAA", "score": 42}, ...}

import ujson
import time
from system import sound
from system.config import BUTTON_PINS, BUTTON_PINS_PORTRAIT

_FILE  = "data/scores.json"
_ALPHA = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"


# ------------------------------
# File helpers
# ------------------------------

def _load():
    try:
        with open(_FILE, "r") as f:
            return ujson.load(f)
    except:
        return {}


def _dumps_pretty(data):
    out = "{\n"
    items = list(data.items())
    for i, (k, v) in enumerate(items):
        comma = "," if i < len(items) - 1 else ""
        val = ujson.dumps(v) if isinstance(v, dict) else str(v)
        out += '"' + k + '": ' + val + comma + "\n"
    out += "}"
    return out


def _persist(data):
    try:
        import uos
        try:
            uos.mkdir("data")
        except:
            pass  # directory already exists
        with open(_FILE, "w") as f:
            f.write(_dumps_pretty(data))
    except Exception as e:
        print("scores: save failed:", e)


# ------------------------------
# Public API
# ------------------------------

def get_high(game):
    """Return the saved high score for game, or 0 if none."""
    entry = _load().get(game)
    return entry["score"] if entry else 0


def get_all():
    """Return the full scores dict {game: {name, score}}."""
    return _load()


def check_and_save(game, score, oled, buttons, is_landscape=True):
    data  = _load()
    entry = data.get(game)
    best  = entry["score"] if entry else 0

    if score <= best:
        if entry is not None:
            sound.play_blocking(sound.GAME_OVER)
        return False

    sound.play_blocking(sound.HIGH_SCORE)
    if not is_landscape:
        buttons.remap(BUTTON_PINS)
    name = _enter_name(oled, buttons, score)
    if not is_landscape:
        buttons.remap_to_port()
    data[game] = {"name": name, "score": score}
    _persist(data)
    return True


# ------------------------------
# Name entry
# ------------------------------

def _wait_release(buttons):
    while buttons.up() or buttons.down() or buttons.left() or buttons.right():
        time.sleep(0.05)


def _draw_entry(oled, chars, pos, score):
    oled.fill(0)
    oled.text("** NEW HIGH! **",       0,  0, 1)
    oled.text("Score: " + str(score), 24, 12, 1)
    oled.text("Enter initials:",        8, 26, 1)

    # Three char slots at x = 24, 56, 88  (each "[X]" = 24 px wide, 8 px gap)
    for i in range(3):
        ch = _ALPHA[chars[i]]
        x  = 24 + i * 32
        if i == pos:
            oled.text("[" + ch + "]", x, 40, 1)
        else:
            oled.text(" " + ch + " ", x, 40, 1)

    hint = "save>" if pos == 2 else "next>"
    oled.text("<back  ^v  " + hint, 0, 54, 1)
    oled.show()


def _enter_name(oled, buttons, score):
    """
    3-char initial entry.
    up/down  — scroll current character A-Z
    right    — advance (or save on last char)
    left     — go back one position
    Returns a 3-character string.
    """
    chars = [0, 0, 0]
    pos   = 0

    _wait_release(buttons)
    _draw_entry(oled, chars, pos, score)

    while True:
        if buttons.up():
            chars[pos] = (chars[pos] - 1) % 26
            _draw_entry(oled, chars, pos, score)
            time.sleep(0.15)

        elif buttons.down():
            chars[pos] = (chars[pos] + 1) % 26
            _draw_entry(oled, chars, pos, score)
            time.sleep(0.15)

        elif buttons.right():
            _wait_release(buttons)
            if pos < 2:
                pos += 1
                _draw_entry(oled, chars, pos, score)
            else:
                return "".join(_ALPHA[c] for c in chars)

        elif buttons.left():
            _wait_release(buttons)
            if pos > 0:
                pos -= 1
                _draw_entry(oled, chars, pos, score)

        time.sleep(0.05)


print("scores: module loaded")
