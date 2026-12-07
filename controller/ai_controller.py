"""Contrôleur « IA » : la même machine à états sûre que le contrôleur adaptatif (vert mini, jaune, tout-rouge,
verrou, état sûr), mais avec des réglages APPRIS dans le jumeau numérique SUMO (voir simulation/ia_training.py).

Le modèle est un fichier JSON (models/ia_feux.json) : les paramètres appris + les résultats de la comparaison
avec le temps fixe et l'adaptatif à réglage manuel, sur le carrefour OSM et avec la demande mesurée par la vidéo.
"""
from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

from config.settings import ControllerConfig
from controller.adaptive_controller import AdaptiveController

MODEL_PATH = Path(__file__).resolve().parent.parent / "models" / "ia_feux.json"

# paramètres que l'IA apprend, avec leurs bornes (les autres restent fixés : jaune, tout-rouge, durée piétons)
PARAM_SPACE = {
    "min_green": (5.0, 20.0), "max_green": (20.0, 70.0), "switch_ratio": (1.0, 3.0),
    "queue_weight": (0.2, 2.0), "count_weight": (0.0, 1.0), "wait_weight": (0.0, 0.4),
    "ped_threshold": (2, 15), "ped_cooldown": (30.0, 150.0),
}


def clamp_params(p: dict) -> dict:
    out = {}
    for k, (lo, hi) in PARAM_SPACE.items():
        v = min(max(float(p.get(k, lo)), lo), hi)
        out[k] = int(round(v)) if isinstance(lo, int) else round(v, 3)
    out["max_green"] = max(out["max_green"], out["min_green"] + 5)
    return out


def load_model(path: Path = MODEL_PATH) -> dict | None:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


class AIController(AdaptiveController):
    """Décisions avec les paramètres appris ; les raisons affichées commencent par « IA »."""

    def __init__(self, cfg: ControllerConfig | None = None, model: dict | None = None):
        model = model if model is not None else load_model()
        base = cfg or ControllerConfig()
        self.model = model
        params = clamp_params(model["parametres"]) if model else {}
        super().__init__(replace(base, **params))

    def _command(self, reason: str):
        return super()._command(reason if reason.startswith("IA") else f"IA : {reason}")
