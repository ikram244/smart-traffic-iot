# Smart Traffic — feu intelligent IoT (caméra/vidéo + OSM + SUMO + MQTT/QoS + Node-RED + ESP32)

Maquette pédagogique : la **vidéo d'un carrefour réel** joue le rôle de la caméra (YOLO compte véhicules et piétons
par axe) ; un carrefour réel OpenStreetMap est simulé dans SUMO (jumeau numérique) et reçoit ce trafic ;
**un seul contrôleur Python** décide des feux ; la décision est appliquée à SUMO **et** aux LED de l'ESP32 via
**MQTT (Mosquitto)** avec QoS mesurée ; **Node-RED** et Streamlit affichent tout. *Ne commande pas de vrais feux.*

**👉 Guide complet (rôle de chaque élément, installation, démo) : [`docs/GUIDE_COMPLET.md`](docs/GUIDE_COMPLET.md)**

## Structure
```
app.py                  interface Streamlit
videos/                 vidéo du carrefour (+ zones .zones.json, résultats *_analyse/)
vision/                 analyse vidéo : détection YOLO / mouvement, suivi, zones, comptages
iot/                    MQTT : bus paho, sujets, mesures QoS, configuration Mosquitto
node_red/               flow Node-RED importable (tableau de bord + commandes)
config/settings.py      paramètres
osm/                    géocodage, téléchargement Overpass, netconvert, carte Folium
simulation/             SUMO/TraCI, flux de véhicules, boucle de simulation (thread)
controller/             contrôleur adaptatif, mesures TraCI, contrôleur à temps fixe (référence)
esp32/                  liaison ESP32 : HTTP (esp32_client) ou MQTT (esp32_mqtt), faux ESP32 de test
dashboard/              vues Streamlit (carte, statistiques, état)
firmware/SmartTrafficESP32/   firmware d'origine + mode `remote` (voir docs/api_esp32.md)
sumo_networks/          réseaux importés (fixture_cross = réseau de test SYNTHÉTIQUE)
tests/  scripts/        tests automatiques, benchmark
web_3d_legacy/          ancien frontend Three.js/Vite (conservé, non utilisé pour l'instant)
docs/                   architecture, API ESP32, état des tests, docs d'origine (docs/legacy)
```

## Installation
```bash
python -m venv .venv && source .venv/bin/activate      # Windows : .venv\Scripts\activate
pip install -r requirements.txt
```
`eclipse-sumo` installe SUMO (sumo, netconvert) dans le venv : aucune installation système nécessaire.
Vérification : `python -c "import sumo, traci; print(sumo.SUMO_HOME)"`.
(Si tu as déjà SUMO installé : définis `SUMO_HOME`, il sera utilisé.)

## Lancer
`4_lancer_mosquitto.bat` (broker) → `5_lancer_node_red.bat` (tableau de bord) → `2_lancer_app.bat` (interface).
```bash
streamlit run app.py
python scripts/analyser_video.py videos/InputVideo.mp4 --afficher          # analyse vidéo seule
python scripts/benchmark_video.py --csv videos/InputVideo_analyse/comptages.csv
```
0. Onglet **Vidéo** : vérifier les zones, **Analyser la vidéo** ; barre latérale : source **Vidéo**.
1. Onglet **Carte & réseau** : cherche un lieu, clique sur l'intersection, rayon 150–300 m, **Télécharger OSM + convertir**
   (ou **Utiliser le réseau de test** si tu es hors-ligne — carrefour synthétique, pas une donnée OSM réelle).
2. Onglet **Simulation** : **Démarrer / Pause / Reprendre / Arrêter**. Barre latérale : scénario, débits, contrôleur, ESP32.
3. Onglets **Statistiques** et **Décisions & ESP32** : files, attentes, journal des phases avec justification, état de la liaison.

## ESP32
1. Ouvre `firmware/SmartTrafficESP32/SmartTrafficESP32.ino` (ton firmware + mode remote ; vérifie `ssid` / `motdepasse`), flashe (Arduino IDE, carte ESP32), note l'IP sur le moniteur série (115200).
2. Barre latérale : coche « Envoyer les décisions à l'ESP32 », saisis `http://IP`. Garde la vitesse à **1x**.
3. Câblage et GPIO inchangés (`docs/legacy/wiring.md`). Test des LED : onglet « Décisions & ESP32 ».
4. Sans carte, tu peux essayer la liaison avec le faux ESP32 : `python -m esp32.mock_esp32_server` puis URL `http://127.0.0.1:8081`.

## Tests
```bash
pytest -m "not slow"        # ~30 s : contrôleur, SUMO réel, client ESP32, Streamlit, OSM (mock), vidéo, MQTT (broker simulé)
g++ -std=c++17 -Itests/firmware_host/stubs -o /tmp/fwm tests/firmware_host/harness_mqtt.cpp && /tmp/fwm   # firmware + MQTT
pytest                      # + chaîne temps réel avec faux ESP32 (~1 min)
g++ -std=c++17 -Itests/firmware_host/stubs -o /tmp/fw tests/firmware_host/harness_user.cpp && /tmp/fw   # logique de ton firmware sur PC
python scripts/benchmark.py # adaptatif vs temps fixe (SUMO réel)
```
**État exact de ce qui est testé / non testé : `docs/tests.md`.**

## Résultats du benchmark (réseau de test synthétique, 1800 s simulées, moyenne de 3 graines, SUMO réel)
| Scénario | Contrôleur | Attente moy. | Attente max | Véhicules |
|---|---|---|---|---|
| équilibré | temps fixe 25 s | 17,0 s | 86 s | 490 |
| équilibré | **adaptatif** | **9,7 s** | 58 s | 493 |
| axe A chargé | temps fixe | 53,6 s | 246 s | 474 |
| axe A chargé | **adaptatif** | **11,7 s** | 73 s | 511 |
| alternance 5 min | temps fixe | 29,1 s | 132 s | 540 |
| alternance 5 min | **adaptatif** | **13,1 s** | 96 s | 546 |

Valeurs propres à ce réseau synthétique et à ces débits ; à re-mesurer sur ton carrefour réel.
