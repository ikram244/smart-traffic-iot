"""Demande de trafic issue de la vidéo : relie l'analyse vidéo (réel) au jumeau numérique SUMO.

Chaque seconde de simulation, les véhicules arrivés dans la vidéo sur l'axe A (resp. B) sont injectés
dans SUMO sur les approches de l'axe A (resp. B) du carrefour OpenStreetMap choisi.

Deux sources possibles :
- relecture : comptages.csv produit par scripts/analyser_video.py (rejoué en boucle) ;
- direct    : comptages publiés chaque seconde sur MQTT (carrefour/video/comptage) par l'analyse en cours.
"""
from __future__ import annotations

import queue
import random
from collections import deque
import re
import xml.etree.ElementTree as ET
from pathlib import Path

from config.settings import VideoConfig
from controller.adaptive_controller import ApproachMetrics
from iot import topics as T
from simulation.traffic_generator import TURN_WEIGHTS

_ROUTE_RE = re.compile(r"^route_([AB])_([a-zA-Z])_\d+$")


def routes_by_axis(routes_file: Path) -> dict[str, list[tuple[str, float]]]:
    """{'A': [(route_id, poids), ...], 'B': [...]} d'après les noms route_<axe>_<mouvement>_<n>."""
    out: dict[str, list[tuple[str, float]]] = {"A": [], "B": []}
    for r in ET.parse(routes_file).getroot().iter("route"):
        m = _ROUTE_RE.match(r.get("id", ""))
        if m:
            out[m.group(1)].append((r.get("id"), TURN_WEIGHTS.get(m.group(2), 0.1)))
    return out


def swap_record(rec: dict) -> dict:
    out = dict(rec)
    for k in ("presents", "arret", "arrivees", "total"):
        out[f"a_{k}"], out[f"b_{k}"] = rec.get(f"b_{k}", 0), rec.get(f"a_{k}", 0)
    return out


class VideoDemand:
    def __init__(self, routes_file: Path, cfg: VideoConfig, records: list[dict] | None = None,
                 bus=None, seed: int = 42):
        self.cfg = cfg
        self.routes = routes_by_axis(routes_file)
        if not self.routes["A"] or not self.routes["B"]:
            raise ValueError("itinéraires A/B introuvables dans le fichier de routes")
        self.records = records or []
        self.live = bool(cfg.live_mqtt and bus is not None)
        if not self.live and not self.records:
            raise ValueError("aucun comptage vidéo : lancez d'abord l'analyse de la vidéo (onglet Vidéo)")
        self.rng = random.Random(seed)
        self._q: queue.Queue = queue.Queue()
        self._acc = {"A": 0.0, "B": 0.0}       # fractions de véhicules (facteur d'échelle non entier)
        self.injected = {"A": 0, "B": 0}
        self.failed = 0
        self.last: dict = {}
        self._n = 0
        self._peds: deque = deque(maxlen=5)   # lissage : maximum des piétons vus sur les 5 dernières secondes
        if self.live:
            bus.subscribe(T.VIDEO_COUNTS, lambda topic, data: isinstance(data, dict) and self._q.put(data))

    # ------------------------------------------------------------------------------
    def _records_for(self, t: float) -> list[dict]:
        if self.live:
            out = []
            while True:
                try:
                    out.append(self._q.get_nowait())
                except queue.Empty:
                    return out
        return [self.records[int(t) % len(self.records)]]

    def _pick_route(self, axis: str) -> str:
        routes = self.routes[axis]
        return self.rng.choices([r for r, _ in routes], weights=[w for _, w in routes])[0]

    def step(self, conn, t: float) -> dict | None:
        """Injecte dans SUMO les arrivées de la seconde `t`. Retourne le dernier comptage vidéo (ou None)."""
        recs = self._records_for(t)
        for rec in recs:
            if self.cfg.swap_axes:
                rec = swap_record(rec)
            for axis, key in (("A", "a_arrivees"), ("B", "b_arrivees")):
                self._acc[axis] += float(rec.get(key, 0)) * self.cfg.scale
                while self._acc[axis] >= 1.0:
                    self._acc[axis] -= 1.0
                    self._n += 1
                    try:
                        conn.vehicle.add(f"video_{axis}_{self._n}", self._pick_route(axis), typeID="car",
                                         depart="now", departLane="best", departSpeed="max")
                        self.injected[axis] += 1
                    except Exception:
                        self.failed += 1
            self.last = rec
            self._peds.append(int(rec.get("pietons", 0)))
        return self.last or None

    def camera_metrics(self) -> tuple[ApproachMetrics, ApproachMetrics]:
        """Mesures vues par la caméra (file = véhicules à l'arrêt, count = véhicules présents)."""
        r = self.last or {}
        return (ApproachMetrics(queue=int(r.get("a_arret", 0)), count=int(r.get("a_presents", 0))),
                ApproachMetrics(queue=int(r.get("b_arret", 0)), count=int(r.get("b_presents", 0))))

    @property
    def pedestrians(self) -> int:
        """Piétons en attente, LISSÉS : maximum sur les 5 dernières secondes (la détection image par image
        fait varier le nombre brut très vite ; un piéton masqué un instant n'a pas disparu)."""
        return max(self._peds) if self._peds else 0

    @property
    def pedestrians_raw(self) -> int:
        return int((self.last or {}).get("pietons", 0))
