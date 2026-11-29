"""Suivi simple par centroïdes : associe chaque détection à l'objet le plus proche de l'image précédente.

But : compter chaque véhicule UNE seule fois quand il arrive dans une approche,
et savoir s'il est à l'arrêt (= dans la file d'attente).
"""
from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass, field

from vision.detector import Detection


@dataclass
class Track:
    id: int
    kind: str
    det: Detection
    history: deque = field(default_factory=lambda: deque(maxlen=60))   # (t, x, y)
    missed: int = 0
    counted_axis: str | None = None          # axe sur lequel ce véhicule a déjà été compté
    hits: int = 1

    def speed(self, horizon: float = 1.0) -> float | None:
        """Déplacement en pixels/seconde sur la dernière `horizon` seconde (None si trop peu d'historique)."""
        if len(self.history) < 2:
            return None
        t_last, x_last, y_last = self.history[-1]
        for t, x, y in reversed(self.history):
            if t_last - t >= horizon:
                return math.hypot(x_last - x, y_last - y) / (t_last - t)
        t0, x0, y0 = self.history[0]
        if t_last - t0 < horizon * 0.5:
            return None
        return math.hypot(x_last - x0, y_last - y0) / (t_last - t0)


class CentroidTracker:
    def __init__(self, max_distance: float = 120.0, max_missed: int = 8, min_hits: int = 2):
        self.max_distance = max_distance
        self.max_missed = max_missed
        self.min_hits = min_hits           # un objet doit être vu sur 2 images avant d'être compté (anti-faux positifs)
        self.tracks: dict[int, Track] = {}
        self._next = 1

    def update(self, detections: list[Detection], t: float) -> list[Track]:
        """Retourne les pistes confirmées et visibles sur cette image."""
        unmatched = set(range(len(detections)))
        pairs = []
        for tid, tr in self.tracks.items():
            tx, ty = tr.det.anchor
            for i, d in enumerate(detections):
                if d.kind != tr.kind:
                    continue
                dx, dy = d.anchor[0] - tx, d.anchor[1] - ty
                dist = math.hypot(dx, dy)
                limit = self.max_distance * (1 + tr.missed * 0.5)
                if dist <= limit:
                    pairs.append((dist, tid, i))
        pairs.sort()
        used_tracks = set()
        visible = []
        for dist, tid, i in pairs:
            if tid in used_tracks or i not in unmatched:
                continue
            tr = self.tracks[tid]
            tr.det, tr.missed, tr.hits = detections[i], 0, tr.hits + 1
            tr.history.append((t, *detections[i].anchor))
            used_tracks.add(tid)
            unmatched.discard(i)
        for tid in list(self.tracks):
            if tid not in used_tracks:
                self.tracks[tid].missed += 1
                if self.tracks[tid].missed > self.max_missed:
                    del self.tracks[tid]
        for i in unmatched:
            d = detections[i]
            tr = Track(self._next, d.kind, d)
            tr.history.append((t, *d.anchor))
            self.tracks[self._next] = tr
            self._next += 1
        for tr in self.tracks.values():
            if tr.missed == 0 and tr.hits >= self.min_hits:
                visible.append(tr)
        return visible
