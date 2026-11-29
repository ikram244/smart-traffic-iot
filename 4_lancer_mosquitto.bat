@echo off
cd /d "%~dp0"
set MOSQ="C:\Program Files\mosquitto\mosquitto.exe"
if not exist %MOSQ% set MOSQ=mosquitto
echo === Broker MQTT Mosquitto (port 1883) - laisser cette fenetre ouverte ===
echo Adresse IP de ce PC (a mettre dans le firmware ESP32, mqttServeur) :
ipconfig | findstr /i "IPv4"
echo.
echo Si l'ESP32 ne se connecte pas : autoriser Mosquitto dans le pare-feu Windows (reseau prive).
echo Si "Address already in use" : le service Mosquitto tourne deja (net stop mosquitto en administrateur).
%MOSQ% -c "%~dp0iot\mosquitto.conf" -v
pause
