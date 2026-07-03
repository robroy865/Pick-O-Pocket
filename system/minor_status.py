# system/minor_status.py
# One-shot system status screens.
# Each run_X(oled, buttons) reads data once on entry, displays it,
# and handles the idle loop. Press LEFT to exit.

import gc
import math
import time
import machine
from system import battery_status
from system import settings

_temp_adc   = machine.ADC(4)            # RP2040 internal sensor
_ntc_adc    = machine.ADC(machine.Pin(28))           # battery NTC thermistor
#_vbus_sense = machine.Pin(24, machine.Pin.IN)     # HIGH = USB connected


# Steinhart-Hart coefficients (calibrated for this thermistor)
_NTC_R      = 10000
_NTC_VS     = 3.3
_NTC_A      =  0.0048554654
_NTC_B      = -0.0004132593
_NTC_C      =  0.0000029348


# ==============================
# Shared helpers
# ==============================

def _center(oled, text, y):
    oled.text(text, (128 - len(text) * 8) // 2, y, 1)


def _base(oled, title):
    oled.fill(0)
    _center(oled, title, 0)
    oled.text("<", 2, 54, 1)


def _run_screen(oled, buttons, draw_fn):
    from system import idle
    draw_fn(oled)
    try:
        while True:
            if buttons.left():
                return
            if idle.system_tick(oled, buttons):
                while idle.any_button(buttons):
                    time.sleep(0.01)
                draw_fn(oled)
            time.sleep(0.05)
    finally:
        oled.fill(0)
        oled.show()


# ==============================
# Memory
# ==============================

def _draw_memory(oled):
    gc.collect()
    free  = gc.mem_free()  // 1024
    used  = gc.mem_alloc() // 1024
    total = free + used

    oled.fill(0)

    # Title centred in left panel (bar occupies right side)
    label = "MEMORY"
    oled.text(label, (104 - len(label) * 8) // 2, 0, 1)

    oled.text(f"Free: {free}KB",  8, 16, 1)
    oled.text(f"Used: {used}KB",  8, 28, 1)
    oled.text(f"Total:{total}KB", 8, 40, 1)
    oled.text("<", 2, 54, 1)

    # Vertical bar — fill represents used/total
    bx, by, bw, bh = 108, 4, 16, 56
    oled.rect(bx, by, bw, bh, 1)
    inner_h  = bh - 2
    filled_h = int(inner_h * used / total) if total > 0 else 0
    if filled_h > 0:
        oled.fill_rect(bx + 1, by + 1 + (inner_h - filled_h), bw - 2, filled_h, 1)

    oled.show()

def run_memory(oled, buttons):
    _run_screen(oled, buttons, _draw_memory)


# ==============================
# Uptime
# ==============================

def _draw_uptime(oled):
    ms      = time.ticks_ms()
    secs    = ms // 1000
    mins, s = divmod(secs, 60)
    hrs,  m = divmod(mins, 60)
    days, h = divmod(hrs, 24)
    line    = f"{days}d {h}h {m}m" if days else f"{h}h {m}m {s}s"
    _base(oled, "UPTIME")
    _center(oled, line, 28)
    oled.show()

def run_uptime(oled, buttons):
    _run_screen(oled, buttons, _draw_uptime)


# ==============================
# Internal temperature // batt and pico
# ==============================

def _read_batt_temp():
    if not settings.get("ntc_enabled"):
        return None
    #charging = bool(_vbus_sense.value())
    charging = battery_status._charging
    raw   = _ntc_adc.read_u16()
    v_out = (raw / 65535) * _NTC_VS
    denom = _NTC_VS - v_out
    if v_out <= 0 or denom <= 0:
        return None
    r_ntc = _NTC_R * v_out / denom
    if r_ntc <= 0:
        return None
    if r_ntc < 500 or r_ntc > 50000:
        return None
    lnR  = math.log(r_ntc)
    temp = 1 / (_NTC_A + _NTC_B * lnR + _NTC_C * lnR**3) - 273.15
    result = round(temp + (0 if charging else -5), 1)
    print(f"NTC: raw={raw} v_out={v_out:.3f} r_ntc={round(r_ntc)} temp={result}°C")
    return result

def run_temp(oled, buttons):
    raw    = _temp_adc.read_u16()
    volts  = raw * 3.3 / 65535
    pico_t = round(27 - (volts - 0.706) / 0.001721, 1)
    batt_t = _read_batt_temp()

    def _draw(oled):
        _base(oled, "TEMPERATURE")
        oled.text(f"Pico:{pico_t:.1f}C", 8, 21, 1)
        batt_str = f"Batt:{batt_t:.1f}C" if batt_t is not None else "Batt: --"
        oled.text(batt_str, 8, 36, 1)
        oled.show()

    _run_screen(oled, buttons, _draw)


# ==============================
# CPU frequency
# ==============================

def _draw_cpu(oled):
    mhz = machine.freq() // 1_000_000
    _base(oled, "CPU")
    _center(oled, f"{mhz} MHz", 28)
    oled.show()

def run_cpu(oled, buttons):
    _run_screen(oled, buttons, _draw_cpu)
