# Démarrage rapide (Windows + VS Code)

Explications détaillées (rôle de chaque élément, installation de Mosquitto / Node-RED / ESP32, démo) :
**`docs/GUIDE_COMPLET.md`**.

1. Dézippe, puis dans VS Code : **File → Open Folder** → dossier `smart-traffic-two-directions`.
2. **Une seule fois** : double-clique `1_installer.bat` (paquets Python + YOLO). Installer aussi Mosquitto,
   Node.js + Node-RED (voir le guide).
3. `4_lancer_mosquitto.bat` (broker MQTT, laisser ouvert), puis `5_lancer_node_red.bat`
   (1re fois : installer `node-red-dashboard` et importer `node_red/flows_carrefour.json`).
4. Application : `2_lancer_app.bat` → http://localhost:8501
   - Onglet « Vidéo » : **Analyser la vidéo** (la vidéo joue le rôle de la caméra).
   - Onglet « Carte & réseau » : clique sur le carrefour → « Télécharger OSM + convertir pour SUMO »
     → choisis un candidat SANS « rond-point » → « Utiliser ce carrefour ».
   - Barre latérale : source **Vidéo**, MQTT coché. Onglet « Simulation » : Démarrer.
5. Tableau de bord IoT : http://127.0.0.1:1880/ui — voitures dans SUMO : case « Afficher dans SUMO-GUI ».
6. ESP32 : firmware dans `firmware/SmartTrafficESP32/` (renseigner `ssid`, `motdepasse`, `mqttServeur`).

Si PowerShell refuse d'activer le venv : `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass`.
Tests : `pytest -m "not slow"`.
