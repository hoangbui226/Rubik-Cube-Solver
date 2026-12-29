@echo off
rem Build dist\RubikSolver.exe, one file. Run "python main.py" once first so the Kociemba tables exist in .\twophase
cd /d "%~dp0"
if not exist twophase (echo Missing tables: run "python main.py" once first & exit /b 1)
python -m PyInstaller --noconfirm --clean --onefile --windowed --name RubikSolver --icon icon.ico --collect-submodules twophase --add-data "robot_model.npz;." --add-data "icon.ico;." --add-data "twophase;twophase" --exclude-module tkinter --exclude-module PIL main.py || exit /b 1
echo Done: dist\RubikSolver.exe
