# État réel des tests (rien d'inventé)

Résultats obtenus dans l'environnement de développement (Linux, Python 3.12, SUMO 1.28.0 via `eclipse-sumo`).

## Vérifié pour de vrai
| Composant | Comment | Résultat |
|---|---|---|
| Contrôleur | `tests/test_controller.py` (8 tests : jamais 2 non-rouges sur 3000 pas aléatoires, jaune/tout-rouge obligatoires, min/max, gap-out, équité, état sûr) | OK |
| netconvert + détection du carrefour | `tests/test_simulation.py` sur `sumo_networks/fixture_cross/map.osm` (**OSM synthétique**) | OK |
| SUMO + TraCI | vrais runs headless ; l'état des feux relu dans SUMO == décision à chaque pas | OK |
| Régression flux | des flux non triés étaient ignorés par SUMO (~10 % des véhicules) — corrigé, test dédié | OK |
| Client ESP32 | `tests/test_esp32_client.py` contre un **faux ESP32** (interlock, TTL, reconnexion, perte) | OK |
| Firmware (logique) | `tests/firmware_host/` : le **vrai** `.ino` compilé sur PC avec stubs Arduino : interlock, TTL, perte Wi-Fi, 400/409, 20 000 requêtes aléatoires sans double vert, non-régression du mode `fixed`. Mutations (interlock retiré / watchdog retiré) → le test échoue bien | OK |
| Firmware d'Ikram + remote | `tests/firmware_host/harness_user.cpp` : ton vrai `.ino` sur PC (stubs) : anciens modes auto/rouge/nuit toujours OK, interlock, TTL, perte WiFi, 400/409, 20 000 requêtes aléatoires sans double vert ; mutants (interlock / watchdog retirés) détectés | OK |
| Chaîne complète temps réel | `tests/test_chain_with_mock_esp32.py` : SUMO réel + contrôleur + faux ESP32, même suite d'états, jaune ≈ 3 s, aucun conflit, tout-rouge final | OK |
| Streamlit | serveur démarré (`/_stcore/health` = ok, page 200) ; `AppTest` : rendu sans exception, bouton « réseau de test » → réseau valide → « Démarrer » actif | OK |
| Benchmark | `scripts/benchmark.py` (3 graines, 1800 s simulées) | voir README |

## NON vérifié (à faire de ton côté)
1. **Téléchargement Overpass / géocodage Nominatim** : pas d'accès Internet ici. Code écrit, logique testée seulement avec des réponses simulées (`tests/test_osm_download.py`).
2. **Un vrai carrefour OSM** : seul un carrefour synthétique en croix a été converti/simulé. Les vrais carrefours (sens uniques, 3 branches, ronds-points proches) peuvent demander d'ajuster le regroupement en axes A/B.
3. **Compilation avec le cœur ESP32 Arduino** et **test sur la carte / LED / Wi-Fi** : seule la syntaxe et la logique ont été vérifiées sur PC avec des stubs.
4. **Interaction clic sur la carte** dans un vrai navigateur (le composant `st_folium` n'est pas exécutable par `AppTest`).

## Checklist matérielle (maquette)
- [ ] Flasher le firmware ; moniteur série 115200 : noter l'IP.
- [ ] `http://IP/api/v1/status` répond ; au démarrage tout est rouge.
- [ ] Onglet « Décisions & ESP32 » → « Tester les LED » : route 1 rouge/vert/jaune puis route 2 ; vérifier visuellement chaque LED (les 2 têtes de chaque route).
- [ ] Lancer la simulation à vitesse 1 avec ESP32 coché : les LED suivent le feu affiché ; indicateur « synchronisé ».
- [ ] Débrancher le Wi-Fi/arrêter Streamlit : tout-rouge en ≤ TTL (3 s par défaut).
- [ ] Si les routes sont inversées : cocher « Inverser route1/route2 ».

## Ajouts : vidéo (caméra), MQTT / QoS, Node-RED

| Composant | Comment | Résultat |
|---|---|---|
| Analyse vidéo | `tests/test_vision.py` : vidéo synthétique (voitures qui traversent l'axe A) → arrivées comptées sur A, aucune sur B ; zones, suivi, CSV/images | OK (environnement de dev) |
| Analyse de `InputVideo.mp4` | détecteur « mouvement » (OpenCV) : 60 s analysées en ~27 s, comptages, images et vidéo annotées produits | OK — **YOLO non testé ici** (pas installable hors ligne) |
| Demande vidéo → SUMO | `test_vision.py` : injection par axe, boucle, facteur d'échelle, inversion A/B (connexion TraCI simulée) | OK |
| Piétons | `test_vision.py` : ≥ 3 piétons → vert limité à `ped_max_green` | OK |
| Logique MQTT | `tests/test_mqtt_logic.py` avec un broker **simulé en mémoire** : JSON + seq/ts, pas de doublon, QoS par sujet, PUBACK, pertes/doublons, liaison ESP32 (ordres, battement de coeur, accusés, RTT, synchronisation, inversion des routes, testament), commandes Node-RED (urgence / reprendre / pause / continuer) | OK |
| Chaîne complète (assemblage) | `tests/test_runner_glue.py` : runner en mode vidéo avec TraCI **simulé** + broker simulé : véhicules injectés, jamais deux verts, l'axe le plus chargé reçoit plus de vert, publication de tous les sujets, ordres ESP32, urgence/reprise depuis Node-RED, tout rouge final | OK |
| Mosquitto réel | `test_real_mosquitto_roundtrip` : s'exécute seulement si Mosquitto tourne sur 127.0.0.1:1883 | à lancer chez vous |
| Firmware + MQTT | `tests/firmware_host/harness_mqtt.cpp` : **vrai `.ino`** compilé sur PC avec un faux client MQTT : connexion, testament, abonnements, ordres → LED, accusés 200/400/409, interlock, watchdog, perte/reconnexion du broker, 20 000 ordres aléatoires sans double vert. `harness_user.cpp` (HTTP) toujours OK | OK |
| Node-RED | `node_red/flows_carrefour.json` : 46 nœuds, identifiants uniques, aucun lien cassé (vérifié par script) | import à faire chez vous |

NON vérifié ici : PubSubClient sur la vraie carte, Node-RED en fonctionnement, YOLO sur la vidéo, la chaîne
complète vidéo → carrefour OSM réel → ESP32 sur votre PC.
