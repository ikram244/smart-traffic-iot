# Guide complet — Feu de circulation intelligent (IoT)

Projet du cours *IoT / systèmes mobiles intelligents* : un carrefour en croix dont les feux ne sont **pas à
durée fixe** mais s'adaptent au trafic réel (véhicules et piétons) vu par une **caméra**, avec un **jumeau
numérique SUMO** du carrefour, une communication IoT par **MQTT (Mosquitto)** avec **QoS**, un tableau de
bord **Node-RED** et une maquette **ESP32 + LED**.

> La caméra est remplacée par une **vidéo d'un carrefour réel** (`videos/InputVideo.mp4`) : le programme la
> lit image par image exactement comme il lirait le flux d'une caméra.

---

## 1. Architecture

```
                 ┌──────────────────────┐        ┌──────────────────────────────┐
  Vidéo réelle → │ Analyse vidéo (YOLO) │        │ OpenStreetMap → SUMO         │
  (la caméra)    │ compte A / B / piétons│        │ (jumeau numérique du carrefour)│
                 └──────────┬───────────┘        └──────────────┬───────────────┘
                            │ carrefour/video/comptage (QoS 0)  │ TraCI
                            ▼                                   ▼
                 ┌───────────────────────────────────────────────────────────┐
                 │          Contrôleur adaptatif Python (le cerveau)          │
                 │  mesures → décision unique : vert / jaune / tout-rouge     │
                 └──────┬────────────────────┬─────────────────────┬─────────┘
                        │                    │                     │
            carrefour/feux/commande   carrefour/feux/etat     même décision
               (QoS 1)                carrefour/qos (QoS 0)   appliquée à SUMO
                        ▼                    ▼
              ┌──────────────────┐   ┌──────────────────────┐
              │ Mosquitto (MQTT) │◀─▶│ Node-RED (tableau de │
              │   le « facteur » │   │ bord, boutons urgence)│
              └────────┬─────────┘   └──────────────────────┘
                       │ Wi-Fi
                       ▼
              ┌──────────────────┐
              │ ESP32 + 12 LED   │  (accusé sur carrefour/esp32/ack)
              └──────────────────┘
```

**Une seule décision** : le contrôleur Python est le seul à décider. La même décision est appliquée au
carrefour virtuel (SUMO) et envoyée aux LED (ESP32). L'ESP32 ne fait qu'exécuter, avec ses propres sécurités.

## 2. Rôle de chaque élément

### Matériel
| Élément | Rôle |
|---|---|
| PC | fait tourner tous les logiciels (analyse vidéo, SUMO, contrôleur, Mosquitto, Node-RED, interface) |
| ESP32 | microcontrôleur Wi-Fi : reçoit les ordres MQTT et allume les LED ; tout rouge si plus d'ordre |
| LED + résistances + câbles | les feux de la maquette en « + » : 2 voies × 2 feux × (rouge, orange, vert) |
| Câble USB | flasher le firmware et lire le moniteur série (adresse IP, connexion MQTT) |
| Réseau Wi-Fi | box ou partage de connexion : le PC et l'ESP32 doivent être sur le **même** réseau |

Câblage (inchangé) : voir `docs/legacy/wiring.md` et l'en-tête du firmware.

### Logiciels
| Outil | Rôle dans le projet | Fichiers |
|---|---|---|
| **Python + VS Code** | langage et éditeur de tout le côté PC | tout le dépôt |
| **OpenCV + YOLO** | « les yeux » : lire la vidéo, détecter voitures / bus / camions / piétons | `vision/` |
| **SUMO + TraCI** | jumeau numérique : rejoue le carrefour réel et montre l'effet des feux | `simulation/` |
| **OpenStreetMap** | carte réelle : on choisit le carrefour à simuler | `osm/`, onglet Carte |
| **Contrôleur adaptatif** | « le cerveau » : décide les phases selon files, attentes, piétons | `controller/` |
| **Mosquitto** | broker MQTT : distribue les messages entre tous les éléments | `iot/mosquitto.conf` |
| **paho-mqtt** | bibliothèque Python pour parler MQTT | `iot/mqtt_bus.py` |
| **Node-RED** | tableau de bord IoT + boutons de commande (urgence, pause, mode ESP32) | `node_red/flows_carrefour.json` |
| **Streamlit** | interface complète du projet (carte, vidéo, simulation, statistiques, QoS) | `app.py`, `dashboard/` |
| **Arduino IDE** | écrire et flasher le programme de l'ESP32 | `firmware/SmartTrafficESP32/` |

## 3. Le trajet d'une information (chaque seconde)

1. **Vidéo → comptage.** OpenCV lit la vidéo ; YOLO détecte chaque objet ; un suivi (`vision/tracker.py`)
   associe les détections d'une image à l'autre pour compter chaque véhicule **une seule fois**. Des
   **zones** dessinées sur l'image (`videos/InputVideo.zones.json`) disent à quel axe appartient chaque voie.
   Résultat par seconde : véhicules présents, à l'arrêt (= file), nouvelles arrivées, piétons.
2. **Comptage → MQTT** : publié sur `carrefour/video/comptage` (QoS 0).
3. **Vidéo → jumeau numérique** : chaque véhicule arrivé dans la vidéo sur l'axe A est **injecté dans SUMO**
   sur l'axe A du carrefour OpenStreetMap choisi (`simulation/video_demand.py`).
4. **Décision** : le contrôleur mesure les files dans SUMO (ou directement celles de la caméra, option) et
   décide : prolonger le vert, passer au jaune, tout-rouge de dégagement, vert de l'autre axe. Si des piétons
   attendent (≥ 3 par défaut, nombre lissé sur 5 s), une **phase piétons** est insérée : jaune, tout-rouge,
   puis tous les feux voitures restent rouges 20 s pour qu'ils traversent (au plus une fois par minute).
5. **Décision → SUMO** (TraCI) **et → ESP32** : `carrefour/feux/commande` en **QoS 1**. L'ESP32 allume les
   LED et renvoie un **accusé** (`carrefour/esp32/ack`), ce qui mesure l'aller-retour.
6. **Supervision** : `carrefour/feux/etat`, `carrefour/stats`, `carrefour/qos` → Node-RED et Streamlit.
   Node-RED peut envoyer des commandes sur `carrefour/cmd` (urgence, reprendre, pause, continuer).

Pourquoi SUMO est indispensable : dans la vidéo, les voitures obéissent aux **vrais** feux, pas aux nôtres.
La vidéo donne la **demande** réelle ; SUMO montre l'**effet** de nos décisions et permet de comparer
adaptatif / temps fixe avec des chiffres.

## 4. MQTT et QoS

| Sujet | Émetteur → récepteur | QoS | Pourquoi ce niveau |
|---|---|---|---|
| `carrefour/video/comptage` | analyse vidéo → contrôleur, Node-RED | 0 | renvoyé chaque seconde : une perte est remplacée par la suivante |
| `carrefour/feux/etat` | contrôleur → Node-RED | 0 | supervision, idem |
| `carrefour/feux/commande` | contrôleur → ESP32 | **1** | un ordre de feu doit arriver ; un doublon est sans danger (même ordre) |
| `carrefour/esp32/ack` | ESP32 → contrôleur | 0 | accusé de chaque ordre (mesure du RTT) |
| `carrefour/esp32/etat` | ESP32 → tous | 0 | état chaque seconde (mode, LED, signal Wi-Fi RSSI) |
| `carrefour/esp32/en_ligne` | ESP32 + **testament** → tous | 1, retenu | « 1 » à la connexion ; si l'ESP32 disparaît, le broker publie « 0 » |
| `carrefour/stats` | contrôleur → Node-RED | 0 | statistiques toutes les 5 s |
| `carrefour/qos` | moniteur QoS → Node-RED | 0 | mesures de QoS toutes les 2 s |
| `carrefour/cmd` | Node-RED → contrôleur | **1** | une commande d'urgence ne doit pas se perdre |

QoS 2 (exactement une fois) n'est pas utilisé : 4 échanges au lieu de 2, plus lent, inutile pour des ordres
qui peuvent être répétés sans effet de bord (idempotents).

**Mesures de QoS** (`iot/qos.py`, onglet « 📡 MQTT & QoS » et Node-RED) : chaque message porte un numéro de
séquence `seq` et une heure d'envoi `ts`. On calcule par sujet : messages reçus, **perdus** (trous dans `seq`),
**doublons**, **taux de perte**, **latence** moyenne et 95e centile, **débit**. En plus : temps
d'**acquittement du broker** (PUBACK des messages QoS 1) et **aller-retour contrôleur → ESP32 → contrôleur**.

**Sécurités de bout en bout** (indépendantes) : contrôleur (jamais deux verts, jaune et tout-rouge
obligatoires) ; traduction SUMO (refuse A et B non rouges) ; firmware (interlock : un vert seulement si l'autre
voie est rouge ; **watchdog** : sans ordre pendant `ttl_ms` ou Wi-Fi perdu → tout rouge) ; fin de simulation
→ tout rouge.

## 5. Installation (Windows, une seule fois)

1. **Python 3.11** (déjà installé) puis double-clic sur **`1_installer.bat`**
   (crée `.venv`, installe les paquets, puis YOLO — gros téléchargement, ~250 Mo).
2. **Mosquitto** : https://mosquitto.org/download/ → *Windows 64-bit* → installer.
   Il peut s'installer comme service Windows ; dans ce cas, arrêtez-le (`net stop mosquitto` en
   administrateur) avant `4_lancer_mosquitto.bat`, qui utilise la configuration du projet (ouverte au Wi-Fi).
   Au premier lancement, **autorisez Mosquitto dans le pare-feu** (réseau privé), sinon l'ESP32 ne peut pas
   se connecter.
3. **Node-RED** : installer **Node.js LTS** (https://nodejs.org), puis dans un terminal :
   `npm install -g --unsafe-perm node-red`. Lancer `5_lancer_node_red.bat`, ouvrir http://127.0.0.1:1880 :
   - Menu ☰ → *Manage palette* → *Install* → **node-red-dashboard** ;
   - Menu ☰ → *Import* → fichier **`node_red/flows_carrefour.json`** → *Deploy* ;
   - tableau de bord : **http://127.0.0.1:1880/ui**.
4. **ESP32** (Arduino IDE) :
   - carte « ESP32 Dev Module » (gestionnaire de cartes *esp32 by Espressif*) ;
   - bibliothèque **PubSubClient** (Nick O'Leary) : *Outils → Gérer les bibliothèques* ;
   - dans `firmware/SmartTrafficESP32/SmartTrafficESP32.ino` : `ssid`, `motdepasse` et **`mqttServeur`**
     = adresse IPv4 du PC (affichée par `4_lancer_mosquitto.bat`, ou `ipconfig`) ;
   - téléverser ; moniteur série 115200 : « Adresse IP : … » puis « MQTT connecte au broker ».

## 6. Lancer le projet

| Ordre | Fenêtre | Rôle |
|---|---|---|
| 1 | `4_lancer_mosquitto.bat` | broker MQTT (laisser ouvert) |
| 2 | `5_lancer_node_red.bat` | tableau de bord IoT (http://127.0.0.1:1880/ui) |
| 3 | `2_lancer_app.bat` | interface Streamlit (http://localhost:8501) |
| 4 | brancher l'ESP32 | il se connecte seul au Wi-Fi puis à Mosquitto |

Dans l'interface :
1. **🎥 Vidéo** : vérifier les zones (vert = axe A, orange = axe B, jaune = piétons) → **Analyser la vidéo**.
2. **🗺️ Carte & réseau** : choisir un carrefour réel sur OpenStreetMap → *Télécharger OSM + convertir*
   (ou *Utiliser le réseau de test* hors ligne).
3. Barre latérale : source **🎥 Vidéo**, **MQTT** coché, ESP32 coché avec liaison **MQTT** si la maquette est là.
4. **▶️ Simulation** → *Démarrer*. Cocher « Afficher dans SUMO-GUI » pour voir les voitures.
5. **📊 Statistiques**, **🔌 Décisions & ESP32**, **📡 MQTT & QoS**, et Node-RED pendant ce temps.

Autres scripts : `6_analyser_video.bat` (analyse avec fenêtre de détection), `7_camera_direct_mqtt.bat`
(mode « caméra en direct » : l'analyse tourne en continu et publie sur MQTT ; cocher alors
« Comptages en direct (MQTT) »), `scripts/calibrer_zones.py` (dessiner les zones à la souris),
`scripts/benchmark_video.py` (adaptatif vs temps fixe avec le trafic de la vidéo).

## 7. Scénario de démonstration devant le professeur (~10 min)

1. **Le problème** (1 min) : un feu à durée fixe fait attendre des voitures devant un vert vide.
2. **La caméra** (2 min) : `6_analyser_video.bat` → fenêtre avec les rectangles autour des véhicules, les
   zones A/B et les compteurs. « La vidéo joue le rôle de la caméra ; YOLO reconnaît les véhicules et les
   piétons ; on compte ceux qui arrivent sur chaque axe et ceux qui sont à l'arrêt. »
3. **Le jumeau numérique** (2 min) : onglet Carte → le carrefour réel ; démarrer avec SUMO-GUI : les
   véhicules de la vidéo apparaissent dans SUMO ; montrer la justification de chaque décision.
4. **L'IoT** (2 min) : Node-RED → feux, jauges caméra, files, tableau QoS ; la maquette ESP32 suit les
   mêmes feux. Bouton **🚨 Urgence** dans Node-RED → tout passe au rouge (ambulance) → **Reprendre**.
5. **La QoS** (2 min) : onglet MQTT & QoS : QoS 0 pour les mesures, QoS 1 pour les ordres, latence,
   pertes, aller-retour ESP32. Débrancher l'ESP32 : le testament MQTT signale « hors ligne » ; couper le
   Wi-Fi : le watchdog met les LED au rouge en moins de 3 s.
6. **Les résultats** (1 min) : `python scripts/benchmark_video.py --csv videos/InputVideo_analyse/comptages.csv`
   → attente moyenne adaptatif vs temps fixe avec le trafic réel.

## 8. Ce qui est vérifié / ce qui reste à vérifier

Vérifié automatiquement (voir `docs/tests.md`) : contrôleur (sécurité, piétons), analyse vidéo sur vidéo
synthétique, injection de la demande vidéo, logique MQTT complète (broker simulé : publication, QoS,
pertes, doublons, PUBACK, ESP32, testament, commandes Node-RED), **vrai firmware compilé sur PC** avec le
client MQTT simulé (40 000 ordres aléatoires sans double vert), et les tests SUMO existants.

À vérifier sur votre matériel : la carte ESP32 réelle (compilation Arduino, LED, Wi-Fi, connexion
Mosquitto), Node-RED (import du flow), YOLO sur la vidéo (précision des comptages selon les zones),
un carrefour OSM réel avec la vidéo.

## 9. Dépannage

| Problème | Solution |
|---|---|
| « MQTT : broker injoignable » | lancer `4_lancer_mosquitto.bat` ; vérifier l'adresse (127.0.0.1) |
| ESP32 : pas de « MQTT connecte » | `mqttServeur` = IP du PC ; même Wi-Fi ; pare-feu Windows ; Mosquitto lancé avec la config du projet |
| « Address already in use » (Mosquitto) | le service Windows tourne déjà : `net stop mosquitto` (administrateur) |
| Node-RED : nœuds « ui_… » inconnus | installer `node-red-dashboard` (Manage palette) puis réimporter |
| Détecteur « Mouvement » au lieu de YOLO | `pip install ultralytics` dans le venv (ou relancer `1_installer.bat`) |
| Comptages faux | redessiner les zones : `python scripts\calibrer_zones.py videos\InputVideo.mp4` |
| Trop / pas assez de voitures dans SUMO | « Facteur d'échelle du trafic vidéo » dans la barre latérale |
| Axes inversés entre la vidéo et la carte | « Inverser axes A/B de la vidéo » |
