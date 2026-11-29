@echo off
cd /d "%~dp0"
echo === Mode camera en direct : analyse video publiee sur MQTT au rythme reel, en boucle ===
echo (Mosquitto doit etre lance ; dans l'application : source Video + "Comptages en direct (MQTT)")
.venv\Scripts\python.exe scripts\analyser_video.py videos\InputVideo.mp4 --mqtt --temps-reel --boucle --afficher
pause
