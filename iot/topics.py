"""Tous les sujets (topics) MQTT du projet, au même endroit.

Qui publie -> qui écoute                         QoS  Contenu
carrefour/video/comptage   analyse vidéo -> contrôleur, Node-RED    0   comptages par axe chaque seconde
carrefour/feux/etat        contrôleur -> Node-RED                   0   décision + mesures, chaque seconde
carrefour/feux/commande    contrôleur -> ESP32                      1   ordre des LED (road1/road2/ttl_ms)
carrefour/esp32/ack        ESP32 -> contrôleur                      0   accusé de chaque ordre (seq, code)
carrefour/esp32/etat       ESP32 -> tous                            0   état périodique de la carte (retenu)
carrefour/esp32/en_ligne   ESP32 (+ testament MQTT) -> tous         1   "1" connecté / "0" déconnecté (retenu)
carrefour/stats            contrôleur -> Node-RED                   0   statistiques globales de la simulation
carrefour/qos              moniteur QoS -> Node-RED                 0   latence, pertes, débit par sujet
carrefour/cmd              Node-RED -> contrôleur                   1   commandes : urgence, reprendre, pause, continuer
"""
ROOT = "carrefour"
VIDEO_COUNTS = f"{ROOT}/video/comptage"
LIGHTS_STATE = f"{ROOT}/feux/etat"
LIGHTS_COMMAND = f"{ROOT}/feux/commande"
ESP32_ACK = f"{ROOT}/esp32/ack"
ESP32_STATE = f"{ROOT}/esp32/etat"
ESP32_ONLINE = f"{ROOT}/esp32/en_ligne"
STATS = f"{ROOT}/stats"
QOS = f"{ROOT}/qos"
COMMANDS = f"{ROOT}/cmd"
ALL = f"{ROOT}/#"

# niveau QoS recommandé par sujet (utilisé par défaut à la publication)
DEFAULT_QOS = {
    VIDEO_COUNTS: 0, LIGHTS_STATE: 0, LIGHTS_COMMAND: 1, ESP32_ACK: 0, ESP32_STATE: 0,
    ESP32_ONLINE: 1, STATS: 0, QOS: 0, COMMANDS: 1,
}
