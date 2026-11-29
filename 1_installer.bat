@echo off
cd /d "%~dp0"
echo === Creation du venv et installation (une seule fois) ===
if not exist .venv\Scripts\python.exe python -m venv .venv
set PY=.venv\Scripts\python.exe
%PY% -m pip install --upgrade pip
%PY% -m pip install -r requirements.txt
echo.
echo === Detection YOLO (intelligence artificielle, ~250 Mo, peut etre long) ===
%PY% -m pip install -r requirements-yolo.txt
if errorlevel 1 echo [!] YOLO non installe : le detecteur "mouvement" (OpenCV) sera utilise. Relancez plus tard.
echo.
echo Installation terminee (dans le dossier .venv du projet).
echo  - Mosquitto : a installer une fois depuis https://mosquitto.org/download/ (Windows 64 bits)
echo  - Node-RED  : voir docs\GUIDE_COMPLET.md (Node.js + npm install -g node-red)
echo Lance ensuite 4_lancer_mosquitto.bat puis 2_lancer_app.bat
pause
