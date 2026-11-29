@echo off
cd /d "%~dp0"
.venv\Scripts\python.exe scripts\run_sumo_gui.py --flow-a 1000 --flow-b 1000
pause
