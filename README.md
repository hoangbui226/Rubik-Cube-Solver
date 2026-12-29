# Rubik Cube Solver

![The robot](media/cover.jpg)

A robot that solves a Rubik's cube with six stepper motors, one per face. A desktop app finds the solution and sends the moves over USB to an RP2040 Zero, which drives six TMC2209 modules.

## Demo



https://github.com/user-attachments/assets/187c5c9d-0c50-4af1-9c5d-a37cc9aec67e



Best solve so far (on 5 motors): 2.50s

## How it works

```mermaid
flowchart LR
    APP["Desktop app<br/>find the solution<br/>keep the cube state"]

    subgraph MCU["RP2040 Zero"]
        direction TB
        PARSE["Read and check<br/>the command"]
        RAMP["Step pulses with<br/>speed ramp"]
        PARSE --> RAMP
    end

    DRV["6 × TMC2209"]
    MOT["6 × NEMA 17"]
    CUBE(["Cube"])

    APP -- "USB serial<br/>M R2 600 120" --> PARSE
    RAMP -- "OK 127" --> APP
    RAMP -- "STEP / DIR" --> DRV --> MOT --> CUBE
```

1. **Solution** ([solver.py](app/solver.py)): the app knows the colors of the cube and finds a short solution with Kociemba's two-phase algorithm. If a motor is turned off, it looks for a solution without that face.
2. **One command per step** ([robot.py](app/robot.py)): the app sends one line of text over USB serial, then waits for the reply before it sends the next one. Two opposite faces in a row, such as `U` and `D2`, go in one command and turn at the same time.
3. **Check** ([firmware.ino](firmware/firmware.ino)): the board rejects unknown moves, motors that are off, and two neighboring faces at once, because they would jam.
4. **Turn** ([stepper.cpp](firmware/stepper.cpp)): one motor revolution is 6400 steps, so a 90° turn is 1600. The firmware sets DIR, then sends STEP pulses that speed up to the middle of the turn and slow down again. When two faces turn together, both finish at the same moment.
5. **Reply**: the board answers `OK` with the time in milliseconds. Only then does the app count the move as done, so the cube on the screen follows the board. After an `ERR`, or no reply within 10 s, the app stops.

| Command | Meaning | Reply |
|---|---|---|
| `M R2 600 120` | Turn the right face 180° at up to 600 RPM, 120 rev/s² | `OK 127` |
| `M U D2 600 120` | Turn two opposite faces at the same time | `OK 127` |
| `E BRFLD` | Only these faces may turn (here the top motor is off) | `OK 0` |

Moves use the usual cube notation: `R` is 90° clockwise, `R'` is 90° counter-clockwise, `R2` is 180°.

> [!NOTE]
> **The robot cannot feel the cube.** The motors have no position sensor, there is no jam detection, and the drivers send no feedback to the board. `OK` only means that all step pulses were sent, not that the face really turned.
>
> So the app can be misled: if the cube jams or a motor slips, the move still counts as done, and the cube on the screen no longer matches the real one. When that happens, stop the robot, free the cube and enter its colors again on the Scan page.

### Solving algorithm

The app uses **Kociemba's two-phase algorithm**, from the Python package [RubikTwoPhase](https://github.com/hkociemba/RubiksCube-TwophaseSolver) by Herbert Kociemba. A cube has about 4.3 × 10¹⁹ possible states, far too many to search directly, so the algorithm splits the job into two smaller ones.

**1. From colors to pieces.** The cube is stored as 54 stickers. The solver turns them into 8 corners and 12 edges, each with a position and an orientation. This also finds cubes that cannot exist, for example with one flipped edge or one twisted corner.

**2. Phase 1: make the cube simpler.** All 18 moves are allowed. The goal is not a solved cube yet, only one where:
- every corner and every edge has the right orientation,
- the four edges of the middle layer are in the middle layer, in any order.

Only three numbers describe this: corner orientation (2187 values), edge orientation (2048) and the places of the middle edges (495). That makes about 2.2 billion states.

**3. Phase 2: finish it.** From here only `U`, `D` in any amount and `R2`, `L2`, `F2`, `B2` are allowed. These moves never break what phase 1 has done, so only the order of the pieces is left to solve, about 19.5 billion states.

**How the search stays fast.** In both phases the solver tries sequences of growing length (IDA*). Tables made in advance tell it the minimum number of moves still needed from a state, so it drops a path as soon as it cannot finish in time. These are the tables that the first run creates.

**Why the solutions are short.** The first solution found is not the best one. The solver keeps trying longer phase 1 paths that give a shorter phase 2, from three directions of the cube and also for the inverse cube. It stops at 20 moves or fewer, or returns the best solution it has after 3 seconds. Every cube can be solved in at most 20 moves.

**With a motor turned off** ([limited.py](app/limited.py)), the app runs its own version of the search that never uses that face. Five faces can still solve every cube, but the solutions are longer, usually 22 to 24 moves.

### Speed

The robot runs fastest at **400–600 RPM** with an acceleration of about **120 rev/s²**. Acceleration matters most, because the turns are so short: a 90° turn only reaches about 330 RPM before it has to slow down, and a 180° turn about 465 RPM. A 90° turn takes about 90 ms and a 180° turn about 130 ms.

## CAD model and real robot

| Finished robot | CAD model (Fusion 360) |
|:---:|:---:|
| <img src="media/cover%202.jpg" alt="The finished robot" width="400"> | <img src="media/cad.png" alt="CAD model in Fusion 360" width="400"> |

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

## Repository layout

```
app/        desktop app (Python, PySide6), main.py starts it, build.bat builds the exe
firmware/   Arduino sketch for the RP2040 Zero, pins in board.h
cad/        Fusion 360 design and STEP files
PCB/        KiCad schematic of the wiring
media/      photos, screenshots and video
BOM.xlsx    parts list
```
