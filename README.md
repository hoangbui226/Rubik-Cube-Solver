# Rubik Cube Solver

![The robot](media/cover.jpg)

A robot that solves a Rubik's cube with six stepper motors, one per face. A desktop app finds the solution and sends the moves over USB to an RP2040 Zero, which drives six TMC2209 modules.

## Demo



https://github.com/user-attachments/assets/187c5c9d-0c50-4af1-9c5d-a37cc9aec67e



Best solve so far (on 5 motors): 2.50s

## CAD model and real robot

<p>
<img src="media/cad.png" alt="CAD model in Fusion 360" width="57%">
<img src="media/cover%202.jpg" alt="The finished robot" width="41%">
</p>

Left: the design in Fusion 360. Right: the finished robot.

## Contents

| Folder | Contents |
|---|---|
| `app` | Desktop app (Python, PySide6) |
| `firmware` | Arduino sketch for the Waveshare RP2040 Zero |
| `cad` | Fusion 360 and STEP files |
| `PCB` | KiCad schematic of the wiring |
| `media` | Images and demo video |

## The app

### Solver
Scramble or solve the cube and watch it turn. The 3D view follows the robot move by move, as the cube alone or as the whole machine.

![Solver page with the machine view](media/app_main.png)

### Scan
Enter the colors by clicking the stickers, or with a camera. Only colors that are still possible are offered.

![Scan page, choosing a sticker color](media/app_color_set.png)

### Settings
Choose the port, speed and acceleration, test each motor, or turn a motor off. The app then looks for a solution without that face.

![Settings page with the six motors](media/app_setting.png)

### Log
Every command to the board and its reply, with the time. `M F2 B' 600 115` turns two opposite faces at once at up to 600 RPM and 115 rev/s². `OK 127` means the turn took 127 ms.

![Log page during a solve](media/app_debug.png)

## Bill of materials

| Part | Qty | Price |
|---|---|---|
| Waveshare RP2040 Zero | 1 | €4.00 |
| NEMA 17 stepper motor | 6 | €38.00 |
| TMC2209 driver module | 6 | €23.00 |
| Electrolytic capacitor 100 µF 25 V | 6 | ~€1.50 |
| Ceramic capacitor 100 nF | 6 | ~€0.50 |
| Resistor 10 kΩ | 13 | ~€0.50 |
| Schottky diode 1N5819 | 1 | ~€0.20 |
| Wago 221-415 connector | 4 | ~€3.00 |
| Screws, nuts, standoffs | 1 set | ~€6.00 |
| Breadboards and jumper wires | 1 set | ~€8.00 |
| PLA filament for the printed parts | 1 set | ~€6.00 |
| Rubik's cube | 1 | ~€8.00 |
| **Total** | | **~€99** |

Cad price (3d printing) and additional tools (voltage supply, screwdrivers,...) are not included. Spreadsheet: [BOM.xlsx](BOM.xlsx)

## Run the app

**Windows:** download [RubikSolver.exe](https://github.com/hoangbui226/Rubik-Cube-Solver/releases/latest/download/RubikSolver.exe) (145 MB) and open it. Nothing to install.

The file is not signed, so Windows may show "Windows protected your PC". Click **More info**, then **Run anyway**.

Scrambling and solving need the robot connected. Plug in the board and press **Connect** in Settings.

### From source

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

EN is shared by all six drivers on GP0, through one 10 kΩ resistor. Every STEP and DIR line has its own 10 kΩ.

### Power
![12V supply](media/power.png)

Full schematic: [PDF](PCB/rubik_solver_rp2040/rubik_solver_rp2040.pdf)
