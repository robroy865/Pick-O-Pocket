========================================
Pic-o-Pocket 
========================================

A modular Raspberry Pi Pico / Pico 2 handheld console.

The goal of Pic-o-Pocket is to create a lightweight, expandable mini-console
system with games, music playback, utilities, weather support, animations,
and reusable graphics tools — all designed with a clean modular architecture
suitable for incremental development and experimentation.

The project supports both landscape and portrait-oriented games, reusable menu
systems, modular hardware control, PWM sound playback, and future expansion
using Pico W / Pico 2W wireless features.

----------------------------------------
License
----------------------------------------

This project (Pic-o-Pocket framework, architecture, and original additions) is licensed
under the Creative Commons Attribution-NonCommercial 4.0 International License.

Creative Commons Attribution-NonCommercial 4.0 International (CC BY-NC 4.0)  
https://creativecommons.org/licenses/by-nc/4.0/

You are free to:
- use
- modify
- and share the Pic-o-Pocket framework

  as long as it is for non-commercial purposes only.

----------------------------------------
Third-Party Content Notice (Fanis)
----------------------------------------

The included games and assets (listed below) are based on or derived from the
Orama Pico Handheld Retro Console project by Fanis.

These files are not covered by the Pic-o-Pocket license.

They remain subject to the original terms set by their creator (Fanis), and any use,
redistribution, or modification of those assets should respect the original project
licensing and intentions.

MakerWorld project:  
https://makerworld.com/en/models/1528169-orama-pico-handheld-retro-console#profileId-1602287

----------------------------------------
Credits
----------------------------------------

Pic-o-Pocket is heavily inspired by and partially based on:

Orama Pico Handheld Retro Console  
by Fanis

Special thanks to Fanis for sharing their work, including game implementations, assets, and original 3D design files.

This repository includes classic-style game implementations and assets originally
created by Fanis as part of the Orama Pico Handheld Retro Console project.

Some games have been integrated or modified to work within the Pic-o-Pocket system.

Games by Fanis included:

- Asteroids
- Donkey Kong
- Frogger
- Galaga
- Race
- Snake
- Space Invaders
- Tetris

Each game consists of:
- .py files (game logic / engine implementation)
- .pbm files (bitmap graphics assets)

All rights for these games and original assets belong to Fanis, and they are included
here with full attribution as third-party content.

---------------------------------------
Current Hardware
----------------------------------------

Pico 2W
128x64 OLED
4 buttons
Speaker
8 Ohm 1W
LiPo battery
3.7v 250mAh
TP4056 charger
1KOhm Resistor
10KOhm Resistor
BC547 Transistor

----------------------------------------
Charging
----------------------------------------

1. Turn the slide switch OFF, then plug USB into the Pico.
2. The PicoPocket starts in charge mode. It cannot be used while charging.
   Press a button to see the battery temperature and the time.
3. Unplug USB, then turn the switch on to use it.

- WARNING: battery warm (40 C), or 45 minutes have passed.
  A 1 second beep every 7 seconds, and the screen shows UNPLUG USB.
- DANGER: battery too hot (45 C), or the slide switch is on.
  A 1 second siren every other second, and the screen flashes UNPLUG NOW or
  TURN SWITCH OFF. The switch alarm only stops when USB is unplugged AND the
  switch is off.
- The code can only warn, it cannot stop the charging. Never charge unattended.
- To program it, hold any button for 2 seconds while USB is plugged in. The
  temperature and switch alarms stay on.

The limits can be changed at the end of system/config.py.

----------------------------------------
Current OLED Setup
----------------------------------------

SDA  = GP20
SCL  = GP21
I2C frequency = 400000

Display driver:
- SH1106 driver (primary project driver)

----------------------------------------
Project Structure
----------------------------------------

pickopocket/
│
├── main.py
├── README.md
├── README.txt
│
├── system/
│   ├── __init__.py
│   ├── sh1106.py
│   ├── ssd1306.py
│   ├── display.py
│   ├── buttons.py
│   ├── sound.py
│   ├── battery_status.py
│   ├── battery_estimate.py
│   ├── charge_mode.py
│   ├── status.py
│   ├── notes.py
│   ├── config.py
│   ├── alarm.py
│   ├── bigdigits.py
│   ├── countdown.py
│   ├── idle.py
│   ├── minor_status.py
│   ├── network_time.py
│   ├── scores.py
│   ├── settings.py
│   ├── weather.py
│   ├── wifi_networks.py
│   └── wifi_state.py
│
├── ui/
│   ├── __init__.py
│   ├── menu.py
│   ├── graphics.py
│   ├── text.py
│   └── screens.py
│
├── games/
│   ├── __init__.py
│   ├── Tetris.py
│   ├── Frogger.py
│   ├── Snake.py
│   ├── Pong.py
│   ├── Asteroids.py
│   ├── Breakout.py
│   ├── Donkey Kong.py
│   ├── Galaga.py
│   ├── Paratrooper.py
│   ├── Picoman.py
│   ├── Race.py
│   ├── Space Invaders.py
│   └── Tick Tac Toe.py
│
├── screensavers/
│   ├── __init__.py
│   ├── Ball.py
│   ├── Eyes.py
│   ├── Matrix.py
│   ├── Pong.py
│   └── Starfield.py
│
├── music/
│   ├── __init__.py
│   ├── Bach.py
│   ├── Game of Thrones.py
│   ├── Hunter.py
│   ├── Lullaby.py
│   ├── Ocarina of Time.py
│   ├── Picoman.py
│   ├── Pink Panther.py
│   ├── Pirates.py
│   ├── PVZ.py
│   ├── Tetris.py
│   ├── The Godfather.py
│   └── Thunder.py
│
├── data/
│   ├── about.txt
│   └── json.savefiles-various
│
└── assets/
    ├── Asteroids.pbm
    ├── Breakout.pbm
    ├── Donkey Kong.pbm
    ├── Frogger.pbm
    ├── Galaga.pbm
    ├── music_image.pbm
    ├── Paratrooper.pbm
    ├── Picoman.pbm
    ├── Pong.pbm
    ├── Race.pbm
    ├── rotate.pbm
    ├── Snake.pbm
    ├── Space Invaders.pbm
    ├── Tetris.pbm
    └── Tick Tac Toe.pbm



----------------------------------------
Pin Mapping Pico
----------------------------------------
40    VBUS    Power (USB 5V)
39    VSYS    System power / BC547 Transistor (Collector -L) - Speaker (in)
38    GND
37    3V3_EN
36    3V3     OLED VCC / Resistor 10k- Battery (thermistor)   
35    ADC_VREF
34    GP28    GPIO - NTC thermistor (battery temp)
33    GND
32    GP27    
31    GP24    
30    RUN
29    GP22
28    GND     
27    GP21    GPIO - I2C1 SCL — OLED
26    GP20    GPIO - I2C1 SDA — OLED
25    GP19    GPIO  — Button UP
24    GP18    GPIO  — Button DOWN
23    GND
22    GP17    GPIO  — Button LEFT
21    GP16    GPIO  — Button RIGHT

02    GP1     GPIO  — Resistor 1K -  BC547 Transistor (Emitter -M) - Speaker (out) 	

----------------------------------------
Goals
----------------------------------------

Main Menu
Games
Music 
Weather
Other API's
Status
Clock

----------------------------------------
Development Notes
----------------------------------------

Games should:
- NOT initialize hardware directly
- NOT call sys.exit()
- RETURN cleanly to menu

Main system should:
- Initialize display
- Initialize buttons
- Initialize sound
- Manage menus and launching

- The button layout (up down left right) - should change according to the position of the item displayed -- not sure this is needed