"""Dessine les zones de comptage sur une image de la vidéo (souris + clavier).

  python scripts/calibrer_zones.py videos/InputVideo.mp4

Touches :
  a / b / p  : choisir la zone à dessiner (axe A, axe B, passage piétons)
  clic gauche: ajouter un point au polygone en cours
  Entrée     : fermer le polygone en cours (une zone peut avoir plusieurs polygones)
  z          : annuler le dernier point (ou le dernier polygone)
  c          : effacer toutes les zones de la catégorie choisie
  n          : image suivante (avance de 2 s)  — pour mieux voir les voies
  s          : enregistrer dans videos/<nom>.zones.json
  q / Échap  : quitter
"""
from __future__ import annotations

import sys
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from vision.zones import ZoneSet, draw_zones, load_or_default, zones_path_for  # noqa: E402

KEYS = {ord("a"): "A", ord("b"): "B", ord("p"): "pietons"}


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__)
        return 1
    video = Path(sys.argv[1])
    cap = cv2.VideoCapture(str(video))
    ok, frame = cap.read()
    if not ok:
        print(f"Vidéo illisible : {video}")
        return 1
    h, w = frame.shape[:2]
    zones, _ = load_or_default(video, w, h)
    zones = zones.scaled(w, h)
    scale = min(1.0, 1280 / w)
    current, pts = "A", []

    def on_mouse(event, x, y, flags, param):
        if event == cv2.EVENT_LBUTTONDOWN:
            pts.append((int(x / scale), int(y / scale)))

    win = "Calibrage des zones (a/b/p, clic, Entree, s=enregistrer, q=quitter)"
    cv2.namedWindow(win)
    cv2.setMouseCallback(win, on_mouse)
    while True:
        img = draw_zones(frame, zones, 0.25)
        if pts:
            cv2.polylines(img, [np.array(pts, np.int32)], False, (255, 255, 255), 2)
            for p in pts:
                cv2.circle(img, p, 5, (255, 255, 255), -1)
        cv2.rectangle(img, (0, 0), (w, 40), (0, 0, 0), -1)
        cv2.putText(img, f"Zone en cours : {current}  |  points : {len(pts)}  |  s = enregistrer", (10, 28),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.9, (255, 255, 255), 2)
        cv2.imshow(win, cv2.resize(img, (int(w * scale), int(h * scale))))
        k = cv2.waitKey(30) & 0xFF
        if k in KEYS:
            current, pts = KEYS[k], []
        elif k in (13, 10):
            if len(pts) >= 3:
                zones.zones.setdefault(current, []).append(list(pts))
            pts = []
        elif k == ord("z"):
            if pts:
                pts.pop()
            elif zones.zones.get(current):
                zones.zones[current].pop()
        elif k == ord("c"):
            zones.zones[current] = []
        elif k == ord("n"):
            pos = cap.get(cv2.CAP_PROP_POS_FRAMES) + 2 * (cap.get(cv2.CAP_PROP_FPS) or 25)
            cap.set(cv2.CAP_PROP_POS_FRAMES, pos)
            ok, f2 = cap.read()
            if not ok:
                cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                ok, f2 = cap.read()
            frame = f2
        elif k == ord("s"):
            if not zones.zones.get("A") or not zones.zones.get("B"):
                print("Il faut au moins une zone A et une zone B.")
                continue
            out = zones_path_for(video)
            ZoneSet(zones.frame_size, zones.zones, zones.labels).save(out)
            print(f"Enregistré : {out}")
        elif k in (ord("q"), 27):
            break
    cv2.destroyAllWindows()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
