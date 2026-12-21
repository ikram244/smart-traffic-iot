# Smart Traffic — feu tricolore intelligent IoT

Une caméra mesure le trafic, un jumeau numérique le simule, une IA choisit les feux et un ESP32 les allume.

## Vidéo de démonstration



https://github.com/user-attachments/assets/b4e871be-daa6-43fe-bb0a-83428c36a909



## Comment ça marche

Caméra (vidéo) → YOLO + ByteTrack (comptage) → jumeau SUMO sur un carrefour réel OpenStreetMap
→ contrôleur IA → MQTT (Mosquitto) → ESP32 (LED de la maquette) + Node-RED (tableau de bord)

| Onglet | Rôle |
|---|---|
| 1 · Analyse vidéo | YOLO détecte et compte véhicules et piétons par axe |
| 2 · Simulation 3D + IA | la vidéo est rejouée en 3D, synchronisée (écart ≤ 1 s), puis l'IA prend la main |
| 3 · Carrefour OSM | choix d'un vrai carrefour sur la carte, converti en réseau SUMO |
| 4 · Jumeau SUMO | le trafic mesuré est simulé ; l'IA décide les feux en direct |
| 5 · IoT : MQTT & ESP32 | messages MQTT, QoS, latence, état de l'ESP32 |

## L'IA des feux

Méthode d'entropie croisée (CEM), apprise dans le jumeau SUMO (`simulation/ia_training.py`) :
on essaie des réglages, on garde ceux qui donnent la plus petite attente, on recommence.
Elle est comparée à un feu à temps fixe et à un contrôleur adaptatif à règles.

## Validation de la synchronisation (FLUID)

Pour vérifier la synchronisation vidéo ↔ 3D, le projet utilise le jeu de données **FLUID**
(université Sun Yat-sen, DOI 10.6084/m9.figshare.29974954) : trajectoires mesurées toutes les 0,1 s
et feux réels. Écart mesuré entre la vidéo et la simulation : **0,00 s**.

## Technologies

Python · Streamlit · YOLOv8 · OpenCV · SUMO / TraCI · OpenStreetMap · Three.js · MQTT (Mosquitto) · Node-RED · ESP32 (Arduino)

## Lancer le projet

Trois fenêtres de commande :

    "C:\Program Files\mosquitto\mosquitto.exe" -c iot\mosquitto.conf -v
    node-red
    .venv\Scripts\python.exe -m streamlit run app.py

- Application : http://localhost:8501
- Node-RED (nœuds) : http://127.0.0.1:1880
- Tableau de bord : http://127.0.0.1:1880/ui

## ESP32

Programme : `firmware/SmartTrafficESP32/SmartTrafficESP32.ino` (carte « DOIT ESP32 DEVKIT V1 »,
bibliothèque PubSubClient). Renseigner le Wi-Fi (2,4 GHz) et l'adresse IPv4 du PC, puis téléverser.
