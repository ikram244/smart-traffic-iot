# Architecture

> Vue d'ensemble avec la vidéo, MQTT, la QoS et Node-RED : voir `docs/GUIDE_COMPLET.md`.
> Ajouts : `vision/` (vidéo → comptages), `simulation/video_demand.py` (comptages → véhicules injectés dans SUMO),
> `iot/` (MQTT, QoS), `esp32/esp32_mqtt.py` (liaison ESP32 par MQTT), `node_red/` (tableau de bord).

```
 OpenStreetMap ──Overpass──▶ map.osm ──netconvert──▶ map.net.xml ─┐
   (Streamlit : carte, rayon, clic)                               │
                                                                  ▼
 SUMO (sumo --step-length 1) ◀──TraCI──▶ SimulationCore (1 pas = 1 s simulée)
        ▲                                   │ 1. simulationStep()
        │ setRedYellowGreenState            │ 2. mesures (files, comptages, attentes, vitesses) par axe A/B
        │ (état SUMO = décision)            │ 3. AdaptiveController.step()  ◀── UNIQUE décision
        │                                   │ 4. appliquée à SUMO
        └───────────────────────────────────┤ 5. même décision → Esp32Worker (thread HTTP, non bloquant)
                                            ▼
                         ESP32 : POST /api/v1/signal (+ heartbeat, TTL watchdog) → LED
 Streamlit (fragments rafraîchis chaque seconde) lit SimulationRunner.snapshot()
```

## Modules
- `controller/adaptive_controller.py` — machine à états VERT→JAUNE→TOUT-ROUGE→VERT, explicable (chaque commande porte sa justification). Vert min/max, gap-out (pas de vert sans demande), bascule si l'autre axe pèse ≥ `switch_ratio`×, équité (l'axe qui vient d'attendre passe en premier), état sûr verrouillé en cas d'erreur.
- `simulation/traci_controller.py` — regroupe les approches du carrefour en 2 axes par orientation, produit les chaînes d'état SUMO ; refuse toute combinaison A/B non-rouge simultanée (garde-fou indépendant du contrôleur).
- `simulation/traffic_generator.py` — flux Bernoulli synthétiques (60 % tout droit / 20 % droite / 20 % gauche), scénarios.
- `simulation/runner.py` — `SimulationCore` (un pas) et `SimulationRunner` (thread : démarrer/pause/reprise/arrêt ; tout-rouge à l'arrêt).
- `esp32/esp32_client.py` — client HTTP + worker (envoi sur changement + heartbeat, reconnexion, remise en mode `remote`).
- `esp32/mock_esp32_server.py` — faux ESP32 pour tester le client (pas le firmware).

## Sécurité (couches indépendantes)
1. Contrôleur : jamais deux verts, jaune obligatoire, tout-rouge de dégagement, état sûr verrouillé, exception → état sûr.
2. `state_string` : refuse A et B simultanément non-rouges.
3. Firmware : interlock (vert seulement si l'autre route est rouge) + watchdog TTL + perte Wi-Fi → tout-rouge.
4. Fin/arrêt/erreur de simulation → tout-rouge envoyé à SUMO et à l'ESP32.

## Limites connues
- Deux axes seulement (A/B). Les carrefours à 3 axes ou plus sont regroupés en 2 par orientation (heuristique à valider sur le carrefour réel).
- Les virages à gauche sont en vert « permissif » (`g`) dans leur axe ; pas de phase protégée dédiée.
- Les véhicules sont synthétiques (OSM ne fournit pas de trafic).
