# Rubik Cube Solver

![The robot](media/cover.jpg)

A robot that solves a Rubik's cube with six stepper motors, one per face. A desktop app finds the solution and sends the moves over USB to an RP2040 Zero, which drives six TMC2209 modules.

## Demo

[![Demo: scramble and solve](media/demo.gif)](media/demo.mp4)

This solve took 2.50 s, the best so far is 1.36 s. Click the preview to open the video.

## Contents

| Folder | Contents |
|---|---|
| `app` | Desktop app (Python, PySide6) |
| `firmware` | Arduino sketch for the Waveshare RP2040 Zero |
| `cad` | Fusion 360 and STEP files |
| `PCB` | KiCad schematic of the wiring |
| `media` | Images and demo video |

## Run the app

```
cd app
pip install -r requirements.txt
python main.py
```

The first run creates the solver tables, which takes a while. `build.bat` then builds a single `RubikSolver.exe`.

## Wiring

![Breadboard and Wago connectors](media/wiring.jpg)

### Controller
![RP2040 Zero](media/controller.png)

### Motor driver (6 identical circuits, U1 shown)
![TMC2209 driver](media/driver.png)

| Driver | Face | STEP | DIR |
|---|---|---|---|
| U1 | B (back) | GP1 | GP2 |
| U2 | R (right) | GP3 | GP4 |
| U3 | F (front) | GP5 | GP6 |
| U4 | L (left) | GP7 | GP8 |
| U5 | D (bottom) | GP15 | GP14 |
| U6 | U (top) | GP26 | GP27 |

EN is shared by all six drivers on GP0.

### Power
![12V supply](media/power.png)

Full schematic: [PDF](PCB/rubik_solver_rp2040/rubik_solver_rp2040.pdf) · [SVG](media/rubik_solver_rp2040.svg)
