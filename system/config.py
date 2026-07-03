# system/config.py
# Static hardware and UI configuration for pic-o-pocket

# ==============================
# Display Settings
# ==============================

DISPLAY_ROTATION = 180
DISPLAY_WIDTH = 128
DISPLAY_HEIGHT = 64

# ==============================
# Sound Pin Mapping
# ==============================

SOUND_PIN = 1

# ==============================
# Button Pin Mapping
# ==============================

BUTTON_PINS = {  #pins landscape mode
    "up": 16,      
    "down": 17,  
    "left": 19,      
    "right": 18,    
}

BUTTON_PINS_PORTRAIT = { #pins portait mode
    "up": 19,
    "down": 18,
    "left": 17,
    "right": 16,
}


# ==============================
# UI Constants
# ==============================

VISIBLE_MENU_ROWS = 4
MENU_START_Y = 12
MENU_ROW_HEIGHT = 10


# ==============================
# Timing (milliseconds)
# ==============================

BUTTON_POLL_DELAY = 0.05         # seconds 
MENU_INPUT_DELAY = 0.15           # seconds

# ==============================
# Battery Settings
# ==============================

VBUS_SENSE_PIN = 24          # High = USB connected
VSYS_ADC_PIN = 29            # VSYS voltage via internal 3:1 divider
BATTERY_CORRECTION = -0.40   # Voltage offset calibration (volts)
BATTERY_MAX = 3.78           # Full charge voltage (volts)
BATTERY_MIN = 3.0            # Empty voltage (volts)
BATTERY_LOW_LEVELS = [20, 10, 5, 2, 1]  # % thresholds that trigger a low-battery warning

# Used only by system/battery_estimate.py — a rough coulomb-counting style
# estimate for when real VSYS sensing is unavailable (see
# wifi_state.battery_sense_compromised()). There's no current-sense
# hardware on this board, so BASELINE/WIFI current draw below are
# datasheet-typical defaults, not measured — tune with a multimeter if
# you get the chance, accuracy of the estimate depends entirely on these.
BATTERY_CAPACITY_MAH  = 250   # 3.7V LiPo rated capacity
BASELINE_CURRENT_MA   = 50    # typical draw: RP2040 + OLED + idle peripherals
WIFI_EXTRA_CURRENT_MA = 80    # additional draw while the wireless radio is on
