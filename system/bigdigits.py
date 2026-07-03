# system/bigdigits.py
# Large 7-segment-style digit renderer for clock/alarm/timer displays.
# Supports 0-9 and ':' only.

_SEGMENTS = {
    "0": (1, 1, 1, 1, 1, 1, 0),
    "1": (0, 1, 1, 0, 0, 0, 0),
    "2": (1, 1, 0, 1, 1, 0, 1),
    "3": (1, 1, 1, 1, 0, 0, 1),
    "4": (0, 1, 1, 0, 0, 1, 1),
    "5": (1, 0, 1, 1, 0, 1, 1),
    "6": (1, 0, 1, 1, 1, 1, 1),
    "7": (1, 1, 1, 0, 0, 0, 0),
    "8": (1, 1, 1, 1, 1, 1, 1),
    "9": (1, 1, 1, 1, 0, 1, 1),
}


def _draw_digit(oled, ch, x0, y0, w, h, s, color):
    if ch == ":":
        cx = x0 + w // 2 - s // 2
        oled.fill_rect(cx, y0 + h // 4 - s // 2, s, s, color)
        oled.fill_rect(cx, y0 + (3 * h) // 4 - s // 2, s, s, color)
        return

    seg = _SEGMENTS.get(ch)
    if seg is None:
        return
    a, b, c, d, e, f, g = seg
    inner_w = w - 2 * s
    half_h  = (h - 3 * s) // 2

    if a: oled.fill_rect(x0 + s, y0,                       inner_w, s, color)             # top
    if g: oled.fill_rect(x0 + s, y0 + s + half_h,          inner_w, s, color)             # middle
    if d: oled.fill_rect(x0 + s, y0 + h - s,                inner_w, s, color)             # bottom
    if f: oled.fill_rect(x0,          y0 + s,               s, half_h, color)              # upper-left
    if b: oled.fill_rect(x0 + w - s,  y0 + s,               s, half_h, color)              # upper-right
    if e: oled.fill_rect(x0,          y0 + 2 * s + half_h,  s, half_h, color)              # lower-left
    if c: oled.fill_rect(x0 + w - s,  y0 + 2 * s + half_h,  s, half_h, color)              # lower-right


def width(text, digit_w=20, gap=3):
    total = 0
    for ch in text:
        cw = (digit_w // 2) if ch == ":" else digit_w
        total += cw + gap
    return total - gap if total else 0


def draw(oled, text, x, y, digit_w=20, digit_h=32, stroke=4, gap=3, color=1):
    """Draw text (digits and ':' only) using big 7-segment-style blocks.
    Returns the total pixel width drawn."""
    cx = x
    for ch in text:
        cw = (digit_w // 2) if ch == ":" else digit_w
        _draw_digit(oled, ch, cx, y, cw, digit_h, stroke, color)
        cx += cw + gap
    return cx - x - gap
