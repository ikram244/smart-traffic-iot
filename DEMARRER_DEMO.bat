@echo off
cd /d "%~dp0"
echo Lancement : Mosquitto, Node-RED, puis l'application (3 fenetres).
start "Mosquitto (MQTT)" cmd /k 4_lancer_mosquitto.bat
timeout /t 3 /nobreak >nul
start "Node-RED" cmd /k 5_lancer_node_red.bat
timeout /t 5 /nobreak >nul
start "Application Streamlit" cmd /k 2_lancer_app.bat
