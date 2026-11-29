"""Paramètres centraux du projet (tout est modifiable depuis l interface Streamlit)."""
from __future__ import annotations

import os
import sys
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NETWORKS_DIR = ROOT / "sumo_networks"
VIDEOS_DIR = ROOT / "videos"


def find_sumo_home() -> str | None:
    """SUMO_HOME : variable d environnement, sinon wheel PyPI eclipse-sumo."""
    if os.environ.get("SUMO_HOME"):
        return os.environ["SUMO_HOME"]
    try:
        import sumo  # type: ignore  (paquet PyPI eclipse-sumo)
        return sumo.SUMO_HOME
    except Exception:
        return None


def osg_available() -> bool:
    """La vue 3D de sumo-gui existe seulement dans la version « extra » (compilée avec OpenSceneGraph) :
    on la reconnaît aux bibliothèques OSG présentes dans SUMO_HOME/bin."""
    home = find_sumo_home()
    if not home:
        return False
    bin_dir = Path(home) / "bin"
    try:
        return any("osg" in f.name.lower() and f.suffix.lower() in (".dll", ".so", ".dylib")
                   for f in bin_dir.iterdir())
    except OSError:
        return False


def sumo_tool(name: str) -> str:
    """Chemin d un binaire SUMO (sumo, netconvert...) ou le nom nu si dans le PATH."""
    home = find_sumo_home()
    if home:
        exe = Path(home) / "bin" / (name + (".exe" if sys.platform.startswith("win") else ""))
        if exe.exists():
            return str(exe)
    return name


@dataclass
class ControllerConfig:
    min_green: float = 8.0        # s, durée minimale de vert
    max_green: float = 40.0       # s, durée maximale de vert (appliquée si l autre direction attend)
    yellow: float = 3.0           # s, jaune obligatoire avant tout rouge
    all_red: float = 2.0          # s, dégagement tout-rouge entre deux verts
    queue_weight: float = 1.0     # poids des véhicules à l arrêt
    count_weight: float = 0.3     # poids des véhicules présents sur l approche
    wait_weight: float = 0.1      # poids de l attente max (par seconde)
    switch_ratio: float = 1.5     # l autre direction doit peser 1.5x pour couper un vert en cours
    sec_per_vehicle: float = 2.0  # s de vert alloués par véhicule en file (cible de durée)
    ped_threshold: int = 3        # piétons en attente (caméra) qui déclenchent une phase piétons
    ped_phase: float = 20.0       # s : durée de la phase piétons (tous les feux voitures au rouge)
    ped_cooldown: float = 60.0    # s : délai minimal entre deux phases piétons (les voitures passent aussi)


@dataclass
class SimConfig:
    step_length: float = 1.0      # s de simulation par pas (1.0 = 1 pas/seconde, cohérent avec les LED)
    speed: float = 1.0            # 1.0 = temps réel ; >1 plus rapide (déconseillé avec l ESP32)
    duration: int = 3600          # s de simulation
    seed: int = 42
    gui: bool = False             # ouvre sumo-gui (fenêtre SUMO) en plus de l'interface Streamlit
    view_3d: bool = False         # sumo-gui ouvre sa vue 3D (OpenSceneGraph, version « extra » de SUMO)
    approach_depth: int = 1       # nb d arêtes en amont prises en compte pour mesurer les files
    scenario: str = "equilibre"
    flow_a: int = 400             # véh/h sur l axe A
    flow_b: int = 400             # véh/h sur l axe B


@dataclass
class Esp32Config:
    enabled: bool = False
    base_url: str = "http://192.168.1.50"
    timeout: float = 0.8          # s par requête HTTP
    ttl_ms: int = 3000            # watchdog côté firmware : sans commande -> tout rouge
    heartbeat: float = 1.0        # s entre deux envois (même sans changement)
    swap_roads: bool = False      # inverse road1/road2 selon l orientation de la maquette
    transport: str = "http"       # "http" (API REST) ou "mqtt" (via le broker Mosquitto)


@dataclass
class MqttConfig:
    enabled: bool = False
    host: str = "127.0.0.1"       # adresse du broker Mosquitto (le PC)
    port: int = 1883
    client_prefix: str = "smart-traffic"
    qos_commands: int = 1         # ordres de feux : au moins une fois
    qos_telemetry: int = 0        # mesures envoyées chaque seconde : au plus une fois


@dataclass
class VideoConfig:
    enabled: bool = False         # source du trafic = vidéo (sinon flux simulés)
    counts_csv: str = ""          # comptages produits par scripts/analyser_video.py
    live_mqtt: bool = False       # utiliser les comptages publiés en direct sur MQTT
    scale: float = 1.0            # multiplie les arrivées vidéo injectées dans SUMO
    swap_axes: bool = False       # si l axe A de la vidéo correspond à l axe B du carrefour SUMO
    camera_decides: bool = False  # le contrôleur décide avec les comptages caméra (sinon : jumeau SUMO)


@dataclass
class AppConfig:
    controller: ControllerConfig = field(default_factory=ControllerConfig)
    sim: SimConfig = field(default_factory=SimConfig)
    esp32: Esp32Config = field(default_factory=Esp32Config)
    mqtt: MqttConfig = field(default_factory=MqttConfig)
    video: VideoConfig = field(default_factory=VideoConfig)
