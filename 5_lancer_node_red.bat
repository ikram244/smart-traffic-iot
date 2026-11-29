@echo off
cd /d "%~dp0"
echo === Node-RED : tableau de bord sur http://127.0.0.1:1880/ui ===
echo 1re fois : Menu (en haut a droite) ^> Manage palette ^> Install ^> node-red-dashboard
echo           puis Menu ^> Import ^> node_red\flows_carrefour.json ^> Deploy
start "" http://127.0.0.1:1880
node-red
pause
