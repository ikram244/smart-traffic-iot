@echo off
cd /d "%~dp0"
echo === Analyse de la video (fenetre avec les detections ; q pour quitter) ===
.venv\Scripts\python.exe scripts\analyser_video.py videos\InputVideo.mp4 --afficher
pause
