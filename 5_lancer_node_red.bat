@echo off
cd /d "%~dp0"
echo === Node-RED : editeur http://127.0.0.1:1880  -  tableau de bord http://127.0.0.1:1880/ui ===
echo Attendre le message "Server now running" (10 a 20 s) : le navigateur s'ouvrira tout seul.
echo 1re fois : Menu (en haut a droite) ^> Manage palette ^> Install ^> node-red-dashboard
echo           puis Menu ^> Import ^> node_red\flows_carrefour.json ^> Deploy
start "" /min cmd /c "timeout /t 15 /nobreak >nul & start http://127.0.0.1:1880"
node-red
pause
