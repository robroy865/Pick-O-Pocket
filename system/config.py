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

VBUS_SENSE_PIN = 24          # High = USB connected (boards without WiFi only)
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
BLUETOOTH_EXTRA_CURRENT_MA = 30   # additional draw while Bluetooth is on (a guess)


# ==============================
# Bluetooth (system/bluetooth_link.py)
# ==============================

BLUETOOTH_IDLE_OFF_MS = 300000   # disconnect after 5 minutes without a button press


# ==============================
# Charge mode (system/charge_mode.py)
# ==============================

CHARGE_WARM_C      = 40      # battery temperature (C) that gives the warning
CHARGE_HOT_C       = 45      # battery temperature (C) that gives the danger alarm
CHARGE_REMIND_MIN  = 45      # minutes until the warning to unplug
CHARGE_WARN_VOLUME   = 60    # warning beep is never quieter than this (0-100)
CHARGE_DANGER_VOLUME = 70   # danger alarm is never quieter than this (0-100)
CHARGE_SWITCH_ON_V = 4.45    # VSYS below this on USB = the slide switch is on
                             # (measured: 4.34 V switch on, 4.55 V or more off)
