"""Détection des véhicules et des piétons sur une image.

- YoloDetector   : modèle YOLO pré-entraîné (paquet `ultralytics`, poids yolov8n.pt téléchargés au 1er lancement).
                   Reconnaît voitures, bus, camions, motos, vélos et piétons, même à l'arrêt.
- MotionDetector : repli sans IA (OpenCV seul) : détecte ce qui BOUGE par soustraction de fond.
                   Compte bien les arrivées de véhicules, mais ne voit ni les piétons ni les véhicules
                   arrêtés depuis longtemps (ils deviennent « le fond »).
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

VEHICLE = "vehicule"
PEDESTRIAN = "pieton"

# classes COCO utilisées par YOLO
_COCO = {0: PEDESTRIAN, 1: VEHICLE, 2: VEHICLE, 3: VEHICLE, 5: VEHICLE, 7: VEHICLE}


@dataclass
class Detection:
    kind: str                                  # "vehicule" | "pieton"
    box: tuple[int, int, int, int]             # x1, y1, x2, y2 (pixels)
    conf: float = 1.0
    label: str = ""

    @property
    def anchor(self) -> tuple[float, float]:
        """Point de référence pour tester les zones : centre du bas de la boîte (contact avec la route)."""
        x1, y1, x2, y2 = self.box
        return (x1 + x2) / 2, y1 + 0.75 * (y2 - y1)

    @property
    def center(self) -> tuple[float, float]:
        x1, y1, x2, y2 = self.box
        return (x1 + x2) / 2, (y1 + y2) / 2


def yolo_available() -> bool:
    try:
        import ultralytics  # noqa: F401
        return True
    except Exception:
        return False


class YoloDetector:
    name = "YOLO"

    def __init__(self, weights: str = "yolov8n.pt", conf: float = 0.3, imgsz: int = 960):
        from ultralytics import YOLO
        self.model = YOLO(weights)
        self.conf, self.imgsz = conf, imgsz

    def detect(self, frame: np.ndarray) -> list[Detection]:
        res = self.model.predict(frame, conf=self.conf, imgsz=self.imgsz, classes=list(_COCO), verbose=False)[0]
        out = []
        names = res.names
        for b in res.boxes:
            cls = int(b.cls[0])
            x1, y1, x2, y2 = (int(v) for v in b.xyxy[0].tolist())
            out.append(Detection(_COCO[cls], (x1, y1, x2, y2), float(b.conf[0]), names.get(cls, "")))
        return out


class MotionDetector:
    """Soustraction de fond (MOG2) + nettoyage morphologique + contours."""
    name = "Mouvement (OpenCV)"

    def __init__(self, min_area_ratio: float = 0.0012, warmup_frames: int = 15):
        import cv2
        self.cv2 = cv2
        self.bg = cv2.createBackgroundSubtractorMOG2(history=300, varThreshold=40, detectShadows=True)
        self.kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7))
        self.min_area_ratio = min_area_ratio
        self.warmup = warmup_frames
        self.n = 0

    def detect(self, frame: np.ndarray) -> list[Detection]:
        cv2 = self.cv2
        self.n += 1
        mask = self.bg.apply(frame)
        if self.n <= self.warmup:
            return []
        _, mask = cv2.threshold(mask, 200, 255, cv2.THRESH_BINARY)          # retire les ombres (valeur 127)
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, self.kernel)
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, self.kernel, iterations=2)
        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        min_area = self.min_area_ratio * frame.shape[0] * frame.shape[1]
        out = []
        for c in contours:
            if cv2.contourArea(c) < min_area:
                continue
            x, y, w, h = cv2.boundingRect(c)
            out.append(Detection(VEHICLE, (x, y, x + w, y + h), 1.0, "mouvement"))
        return out


def make_detector(kind: str = "auto", **kw):
    """kind : 'yolo' | 'mouvement' | 'auto' (YOLO si installé, sinon mouvement)."""
    if kind == "yolo" or (kind == "auto" and yolo_available()):
        return YoloDetector(**kw)
    return MotionDetector()   # (conf / imgsz ne concernent que YOLO)
