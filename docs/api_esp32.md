# API ESP32 — endpoints existants et ajouts

> **Firmware principal : `firmware/SmartTrafficESP32/SmartTrafficESP32.ino` = TON firmware réel** (page web `/`, `/etat`, `/mode?m=auto|rouge|nuit`, câblage, test de démarrage),
> auquel on a **seulement ajouté** le mode `remote` et les routes `/api/v1/status`, `/api/v1/mode`, `/api/v1/signal` (voir tableaux ci-dessous : mêmes règles).
> `firmware/alt_generic_api_v1/` contient l'autre firmware (celui du ZIP d'origine, déjà en `/api/v1`) patché de la même façon.
> Routes conservées de ton firmware : `/`, `/etat`, `/mode` (+ `m=remote`). Les routes `/api/v1/traffic` et `/api/v1/ambulance` n'existent que dans le firmware alternatif.

Firmware : `firmware/SmartTrafficESP32/SmartTrafficESP32.ino` (original conservé dans `docs/legacy/`).

## Existants (inchangés, rétro-compatibles)
| Méthode | Route | Rôle |
|---|---|---|
| GET | `/api/v1/status` | état (mode, phase, road1/road2, error, decision…) — 2 champs ajoutés : `remote_ttl_ms`, `remote_age_ms` |
| POST | `/api/v1/mode` | `fixed`, `adaptive`, `all_red`, `night` — **+ `remote`** |
| POST | `/api/v1/traffic` | files simulées (mode `adaptive` interne du firmware, inutilisé en mode remote) |
| POST | `/api/v1/ambulance` | démo (inchangé) |

## Ajouts
- `POST /api/v1/mode {"mode":"remote"}` : le firmware ne décide plus rien. Sorties **tout-rouge** tant qu'aucune commande valide n'est reçue.
- `POST /api/v1/signal {"road1":"green|amber|red","road2":"…","ttl_ms":3000}` (mode `remote` uniquement, sinon 409)
  - 200 `{"ok":true,...}`
  - 400 : valeur invalide (`ttl_ms` hors 500..10000, couleur inconnue)
  - 409 : interlock — un vert n'est accepté que si l'autre route est **actuellement rouge** (sinon sorties forcées en tout-rouge).
- **Watchdog** : sans commande valide pendant `ttl_ms`, ou si le Wi-Fi est perdu → tout-rouge automatique (dans `loop()`).

## Correspondance
`road1` = axe A du contrôleur, `road2` = axe B (inversion possible dans la barre latérale : « Inverser route1/route2 »).
Les GPIO et le câblage ne changent pas (`docs/legacy/wiring.md`).

## Points relevés lors de l'audit du firmware d'origine (non modifiés hors mode remote)
- En modes `fixed`/`adaptive`, `GREEN_MIN_MS == GREEN_MAX_MS == 4000` : la durée « adaptative » du firmware est donc constante ; c'est sans effet en mode `remote`.
- Pas de tout-rouge de dégagement entre deux verts en modes internes (`ALL_RED_CLEAR_MS=0`) : en mode `remote` c'est le contrôleur Python qui impose jaune + tout-rouge.
- Perte Wi-Fi en modes internes : le firmware continue son cycle ; en mode `remote` il passe en tout-rouge.

## Liaison MQTT (ajoutée)

Bibliothèque Arduino : **PubSubClient**. Renseigner `mqttServeur` (IP du PC qui fait tourner Mosquitto).

| Sujet | Sens | Contenu |
|---|---|---|
| `carrefour/feux/commande` | PC → ESP32 (QoS 1) | `{"cmd_seq":12,"road1":"green","road2":"red","ttl_ms":3000,...}` — mêmes règles que `/api/v1/signal` ; passe en mode `remote` si besoin |
| `carrefour/esp32/ack` | ESP32 → PC | `{"cmd_seq":12,"code":200,"road1":"green","road2":"red","error":""}` (code 200 / 400 / 409) |
| `carrefour/esp32/etat` | ESP32 → PC, chaque seconde | `{"mode":"remote","road1":..,"road2":..,"remote_age_ms":..,"rssi":-55,...}` |
| `carrefour/esp32/en_ligne` | ESP32 (retenu) | `"1"` à la connexion ; `"0"` publié par le broker (testament) si la carte disparaît |
| `carrefour/esp32/mode` | PC / Node-RED → ESP32 | `{"mode":"auto|rouge|nuit|remote"}` |

L'interface HTTP reste disponible (liaison « HTTP » dans la barre latérale). Le watchdog TTL et l'interlock
s'appliquent aux deux liaisons (fonction commune `appliquerOrdre`).
