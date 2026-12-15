# system/sound.py
# controlling the sound for the picopocket

from machine import Pin, PWM
from system.notes import *  # import note frequency constants for easy use
from system.config import SOUND_PIN

import time

# -----------------------------
# Sound settings
# -----------------------------

SPEAKER_PIN = SOUND_PIN
MAX_VOLUME_DUTY = 5000  # Maximum PWM duty cycle for speaker
DEFAULT_VOLUME = MAX_VOLUME_DUTY//2   # PWM fallback before settings are loaded
NOTE_GAP = 0.03  # small silence between notes in blocking playback

# -----------------------------
# Sound state
# -----------------------------

sound_end_time = 0
sound_playing = False
_volume = DEFAULT_VOLUME  # runtime volume; updated via set_volume()


def set_volume(v):
    """Set volume from user-facing range 0–100 (stored in settings).
    Converts to PWM duty 0–6000."""
    global _volume
    _volume = max(0, min(100, int(v))) * (MAX_VOLUME_DUTY // 100)

# Queue for non-blocking multi-tone sequences
# Each item is (freq, duration_ms)
_queue = []

# -----------------------------
# Speaker setup
# -----------------------------

speaker = PWM(Pin(SPEAKER_PIN))
speaker.duty_u16(0)


# -----------------------------
# Non-blocking single tone
# freq can be a raw number (500) or a note constant (E6)
# duration_ms in milliseconds
# -----------------------------

def play_tone(freq, duration_ms=100, volume=None):

    global sound_end_time
    global sound_playing

    if volume is None:
        volume = _volume

    speaker.freq(freq)
    speaker.duty_u16(volume)

    sound_end_time = time.ticks_add(
        time.ticks_ms(),
        duration_ms
    )

    sound_playing = True


# -----------------------------
# Blocking single tone
# Used internally by play_blocking()
# duration_s in seconds
# -----------------------------

def play_tone_blocking(freq, duration_s, volume=None):

    if volume is None:
        volume = _volume

    speaker.freq(freq)
    speaker.duty_u16(volume)
    time.sleep(duration_s)
    speaker.duty_u16(0)
    time.sleep(NOTE_GAP)

# Play blocking songs BUT also unload the module after playing to free up memory
def play_music(module_name, buttons=None):
    import sys
    __import__(module_name)
    song = sys.modules[module_name]

    for freq, duration_s in song.SONG:

        if buttons is not None and buttons.left(): #stopping music if left button is pressed during playback
            speaker.duty_u16(0)
            print("Music stopped by user")  
            break

        if freq == 0:
            time.sleep(duration_s / 1000)
        else:
            play_tone_blocking(freq, duration_s / 1000)

    del sys.modules[module_name]


# -----------------------------
# Blocking jingle/music player
# Plays a list of (freq, duration_s) tuples
# Freezes execution until done
# Use for startup, game over, music — NOT inside game loops
# -----------------------------

def play_blocking(notes):

    for freq, duration_s in notes:

        if freq == 0:
            time.sleep(duration_s/ 1000)  # REST
        else:
            play_tone_blocking(freq, duration_s/ 1000)


# -----------------------------
# Non-blocking jingle player
# Adds a list of (freq, duration_ms) tuples to the queue
# update() works through them one note per frame
# Use inside game loops where blocking is not allowed
# -----------------------------

def play_jing(notes):
    _queue.extend(notes)


# -----------------------------
# Stop sound and clear queue
# -----------------------------

def stop():

    speaker.duty_u16(0)
    _queue.clear()


# -----------------------------
# Update sound system
# Call this every loop iteration via tick()
# Handles tone timeout and queue playback
# -----------------------------

def update():

    global sound_playing

    if sound_playing:

        if time.ticks_diff(sound_end_time, time.ticks_ms()) <= 0:

            speaker.duty_u16(0)
            sound_playing = False

    # If nothing playing and queue has notes, play next one
    if not sound_playing and len(_queue) > 0:

        freq, duration_ms = _queue.pop(0)
        play_tone(freq, duration_ms)


# -----------------------------
# True while a tone is sounding or notes are still queued.
# Use this to wait out a play_jing() jingle before doing something that
# would otherwise cut it off (e.g. machine.lightsleep()).
# -----------------------------

def is_busy():
    return sound_playing or len(_queue) > 0


# -----------------------------
# Named UI tones
# Use these instead of raw play_tone() calls
# Tune frequencies here to change all UI sounds at once
# -----------------------------

def tone_nav():
    play_tone(700, 12)      # navigate left/right

def tone_select():
    play_tone(900, 15)      # confirm / enter submenu

def tone_back():
    play_tone(500, 12)      # go back / cancel

def tone_wrap():
    play_tone(400, 20)      # wrap around end of list

def tone_error():
    play_tone(200, 80)      # something went wrong


# -----------------------------
# Jingle definitions
# Use with play_jing() for non-blocking or play_blocking() for blocking
# Frequencies in hz (use note constants from system/notes.py)
# Durations in seconds for play_blocking, milliseconds for play_jing
# -----------------------------

# Short rising three note startup chime
STARTUP = [
    (523,  150),    # C5
    (659,  150),    # E5
    (880,  250),    # G5
]

# Short descending back/cancel sound
BACK = [
    (659,  80),     # E5
    (523,  120),    # C5
]

# Two note confirm
CONFIRM = [
    (784,  80),     # G5
    (1047, 150),    # C6
]

# Two note powerup
POWERUP = [
    (523,  80),   # C5
    (784,  80),   # G5
    (1047, 150),  # C6
]

# Game over — descending sad notes
GAME_OVER = [
    (523,  100),    # C5
    (440,  100),    # A4
    (349,  100),    # F4
    (262,  300),    # C4
]

# Level up — rising bright notes
LEVEL_UP = [
    (1047,  80),  # C6
    (784,   80),  # G5
    (1047,  80),  # C6
    (1319, 200),  # E6
]

# Ghost change back picoman
GHOST_CHANGE = [
(277,  150),  # C#4
(311,  150),  # Eb4
(262,  300),  # C4
]

#TIME sync
Time_sync = [
    (196,  80),
    (196,  80),
    (220,  80),
    (247,  80),
    (294,  80),
    (370,  80),
    (494,  80),
    (740,  80),
    (988,  400),
]

#going to sleep
SLEEP = [
    (440,  300),
    (440,  300),
    (523,  900),
    (440,  300),
    (440,  600),
    (523,  1200),
]

# Line cleared — ascending sweep, satisfying but short
LINE_CLEAR = [
    (523,  60),   # C5
    (659,  60),   # E5
    (784,  60),   # G5
    (1047, 120),  # C6 — held slightly longer at top
]

# New high score fanfare
HIGH_SCORE = [
    (523,  80),   # C5
    (523,  80),   # C5 — repeated for emphasis
    (784,  80),   # G5
    (1047, 80),   # C6
    (784,  80),   # G5
    (1047, 300),  # C6 — held at the top
]

DEAD_BATT = [
    (494,  500),  # B4
    (466,  500),  # Bb4
    (440,  1000),  # A4
]

PLUG_IN = [

    (988,   80),  # B5
    (1319, 200),  # E6
]

PLUG_OUT = [
    (1319,   80),  # B5
    (988, 200),  # E6
]

# -----------------------------
# Charging sounds (see system/charge_mode.py, which repeats them)
# High tones, because a small speaker and the ear are loudest there.
# Minimum volumes are set in system/config.py.
# -----------------------------

# Single beep: USB was plugged in
CHARGE_START = [
    (2000, 200),
]

# One steady 1 second beep: battery warm, or time to unplug
CHARGE_WARNING = [
    (2000, 1000),
]

# 1 second siren: battery too hot, or the slide switch is on
CHARGE_DANGER = [
    (2000, 100),
    (2800, 100),
] * 5

# Alarm — urgent repeating 3-tone, played as a non-blocking jingle while
# the alarm screen flashes (see ui/clock_menu.py)
ALARM = [
    (988,  150),   # B5
    (784,  150),   # G5
    (988,  150),   # B5
]

# Timer — repeating 3-tone, distinct from ALARM
TIMER = [
    (659,  120),   # E5
    (880,  120),   # A5
    (1175, 200),   # D6
]


#--Game jingles-- Blocking ----------
Tetris = [
    (E5, 300),
    (B4, 150),
    (C5, 150),
    (D5, 300),

    (C5, 150),
    (B4, 150),
    (A4, 300),

    (A4, 150),
    (C5, 150),
    (E5, 800)
]

Space_Invaders = [
    (523,  150),  # C5
    (523,  150),  # C5
    (523,  150),  # C5
    (415,  400),  # Ab4
    (622,  150),  # Eb5
    (523,  150),  # C5
    (415,  400),  # Ab4
    (622,  150),  # Eb5
    (523,  600),  # C5
]

Tick_Tac_Toe = [
    (G5, 120),   # tick
    (G5, 120),   # tick
    (G5, 120),   # tick
    (0,  80),    # pause
    (E5, 150),   # ta
    (A5, 150),   # ta
    (G5, 400),   # tooo
]

Snake = [
    (220,  200),  # A3
    (233,  200),  # Bb3
    (247,  200),  # B3
    (262,  200),  # C4
    (0,    100),  # rest
    (277,  200),  # C#4
    (294,  200),  # D4
    (311,  200),  # Eb4
    (330,  600),  # E4
]

Picoman = [
    (C4, 68),
    (REST, 68),
    (C5, 68),
    (REST, 68),
    (G4, 68),
    (REST, 68),
    (E4, 68),
    (REST, 68),
    (C5, 68),
    (G4, 68),
    (REST, 136),
    (E4, 68),
    (E4, 68),
    (REST, 136),
    (CS4, 68),
    (REST, 68),
    (CS5, 68),
    (REST, 68),
    (GS4, 68),
    (REST, 68),
    (F4, 68),
    (REST, 68),
    (CS5, 68),
    (GS4, 68),
    (REST, 136),
    (F4, 68),
    (F4, 68),
]   

Paratrooper = [
    (A4, 89),
    (D5, 89),
    (A4, 89),
    (E5, 89),
    (A4, 89),
    (F5, 89),
    (A4, 89),
    (D5, 89),
    (A4, 89),
    (E5, 89),
    (A4, 89),
    (F5, 89),
    (A4, 89),
    (G5, 89),
    (A4, 89),
    (E5, 89),
    (A4, 89),
    
    (E5, 89),
    (A4, 89),
    (F5, 89),
    (A4, 89),
    (D5, 500),    
       
]  

Asteroids = [
    # 5 - Retro RPG intro
    (659,  150),  # E5
    (784,  150),  # G5
    (880,  150),  # A5
    (784,  150),  # G5
    (659,  150),  # E5
    (523,  150),  # C5
    (587,  150),  # D5
    (659,  150),  # E5
    (523,  400),  # C5
]

# Stomping descending steps
Donkey_Kong = [
    (392,  150),  # G4
    (349,  150),  # F4
    (330,  150),  # E4
    (294,  150),  # D4
    (262,  300),  # C4
    (0,     80),  # rest
    (330,  150),  # E4
    (392,  300),  # G4
]

# Hopping little skips
Frogger = [
    (392,  90),   # G4
    (494,  90),   # B4
    (392,  90),   # G4
    (0,    60),   # rest
    (440,  90),   # A4
    (554,  90),   # C#5
    (659,  250),  # E5
]

# Ping-pong 
Pong = [
    (392,  100),
    (0,     40),
    (392,  100),
    (0,     40),
    (523,  150),
    (659,  150),
    (784,  150),
    (0,     60),
    (784,  100),
    (0,     40),
    (784,  100),
    (0,     40),
    (1047, 400),
]

# Brick-smashing arpeggio — placeholder until a proper theme is written
Breakout = [
    (262,  80),   # C4
    (330,  80),   # E4
    (392,  80),   # G4
    (349,  80),   # F4
    (440,  80),   # A4
    (523,  80),   # C5
    (392,  80),   # G4
    (494,  80),   # B4
    (587,  80),   # D5
    (523,  300),  # C5
]

Galaga = [
    (262,  100),
    (294,  100),
    (330,  100),
    (349,  100),
    (392,  100),
    (440,  100),
    (494,  100),
    (523,  200),
    (0,    100),
    (523,  100),
    (659,  100),
    (784,  400),
] 

Race = [
    (523,   80),
    (659,   80),
    (784,   80),
    (659,   80),
    (523,   80),
    (0,     60),
    (523,   80),
    (659,   80),
    (784,   80),
    (880,  200),
    (0,    100),
    (784,   80),
    (880,   80),
    (1047, 400),
] 