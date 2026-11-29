"""Zones de comptage dessinées sur l'image de la vidéo.

Fichier JSON à côté de la vidéo : `videos/<nom>.zones.json`
{
  "frame_size": [1920, 1080],
  "labels": {"A": "Ouest / Nord-Est", "B": "Nord / Sud-Est"},
  "zones": {"A": [[[x, y], ...], ...], "B": [...], "pietons": [...]}
}
Chaque axe peut avoir plusieurs polygones (une approche de chaque côté du carrefour).
Les coordonnées sont en pixels de la vidéo d'origine. Outil de dessin : scripts/calibrer_zones.py
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

AXES = ("A", "B")
PED = "pietons"


@dataclass
class ZoneSet:
    frame_size: tuple[int, int]
    zones: dict[str, list[list[tuple[int, int]]]]
    labels: dict[str, str] = field(default_factory=dict)

    # --- géométrie -----------------------------------------------------------------
    def scaled(self, width: int, height: int) -> "ZoneSet":
        """Mêmes zones pour une image redimensionnée."""
        sx, sy = width / self.frame_size[0], height / self.frame_size[1]
        z = {k: [[(int(x * sx), int(y * sy)) for x, y in poly] for poly in polys] for k, polys in self.zones.items()}
        return ZoneSet((width, height), z, dict(self.labels))

    def zone_of(self, point: tuple[float, float]) -> str | None:
        """'A', 'B', 'pietons' ou None. Les axes sont testés avant les passages piétons."""
        for name in (*AXES, PED):
            for poly in self.zones.get(name, []):
                if point_in_polygon(point, poly):
                    return name
        return None

    def in_zone(self, point: tuple[float, float], name: str) -> bool:
        return any(point_in_polygon(point, poly) for poly in self.zones.get(name, []))

    # --- fichiers ------------------------------------------------------------------
    def to_dict(self) -> dict:
        return {"frame_size": list(self.frame_size), "labels": self.labels,
                "zones": {k: [[list(p) for p in poly] for poly in v] for k, v in self.zones.items()}}

    def save(self, path: Path) -> None:
        Path(path).write_text(json.dumps(self.to_dict(), indent=2, ensure_ascii=False), encoding="utf-8")

    @classmethod
    def from_dict(cls, d: dict) -> "ZoneSet":
        zones = {k: [[(int(p[0]), int(p[1])) for p in poly] for poly in v] for k, v in d["zones"].items()}
        for name in (*AXES, PED):
            zones.setdefault(name, [])
        if not zones["A"] or not zones["B"]:
            raise ValueError("il faut au moins une zone pour l'axe A et une pour l'axe B")
        return cls(tuple(d["frame_size"]), zones, d.get("labels", {}))

    @classmethod
    def load(cls, path: Path) -> "ZoneSet":
        return cls.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))


def zones_path_for(video: Path) -> Path:
    video = Path(video)
    return video.with_name(video.stem + ".zones.json")


def point_in_polygon(pt: tuple[float, float], poly: list[tuple[int, int]]) -> bool:
    """Test du rayon (ray casting) — sans dépendance."""
    x, y = pt
    inside = False
    n = len(poly)
    j = n - 1
    for i in range(n):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if (yi > y) != (yj > y):
            x_cross = xi + (y - yi) * (xj - xi) / (yj - yi)
            if x < x_cross:
                inside = not inside
        j = i
    return inside


def default_zones(width: int, height: int) -> ZoneSet:
    """Zones génériques pour un carrefour en croix vu du dessus (à ajuster avec calibrer_zones.py)."""
    w, h = width, height
    cx, cy = w // 2, h // 2
    rw, rh = int(w * 0.09), int(h * 0.12)          # demi-largeur des routes
    return ZoneSet((w, h), {
        "A": [[(0, cy - rh), (cx - 2 * rw, cy - rh), (cx - 2 * rw, cy + rh), (0, cy + rh)],
              [(cx + 2 * rw, cy - rh), (w, cy - rh), (w, cy + rh), (cx + 2 * rw, cy + rh)]],
        "B": [[(cx - rw, 0), (cx + rw, 0), (cx + rw, cy - 2 * rh), (cx - rw, cy - 2 * rh)],
              [(cx - rw, cy + 2 * rh), (cx + rw, cy + 2 * rh), (cx + rw, h), (cx - rw, h)]],
        "pietons": [],
    }, {"A": "Ouest / Est", "B": "Nord / Sud"})


def load_or_default(video: Path, width: int, height: int) -> tuple[ZoneSet, bool]:
    """(zones, trouvées_dans_un_fichier)."""
    p = zones_path_for(video)
    if p.exists():
        return ZoneSet.load(p), True
    return default_zones(width, height), False


def draw_zones(img: np.ndarray, zones: ZoneSet, alpha: float = 0.25) -> np.ndarray:
    import cv2
    colors = {"A": (60, 200, 60), "B": (255, 140, 30), "pietons": (0, 200, 255)}
    overlay = img.copy()
    for name, polys in zones.zones.items():
        for poly in polys:
            if len(poly) >= 3:
                cv2.fillPoly(overlay, [np.array(poly, np.int32)], colors.get(name, (200, 200, 200)))
    out = cv2.addWeighted(overlay, alpha, img, 1 - alpha, 0)
    for name, polys in zones.zones.items():
        for poly in polys:
            if len(poly) >= 2:
                cv2.polylines(out, [np.array(poly, np.int32)], True, colors.get(name, (200, 200, 200)), 2)
                label = "Axe " + name if name in AXES else "Pietons"
                cv2.putText(out, label, poly[0], cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 255), 2)
    return out
