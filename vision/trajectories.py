"""Rejouer fidèlement une vidéo : trajectoire de CHAQUE véhicule et piéton, sur un plan du sol en mètres.

1. Détection + suivi image par image : YOLO avec son suivi intégré ByteTrack (identifiant stable par objet,
   type : voiture, bus, camion, moto, vélo, piéton). Sans YOLO : détection de mouvement + suivi simple.
2. Calibrage (videos/<nom>.calib.json) : 4 points de l'image dont on connaît la position au sol (en mètres)
   -> homographie : chaque point au sol de l'image (le bas d'un objet) devient une position (x, y) en mètres.
3. Pour chaque objet : trajectoire lissée, vitesse, d'où il vient et où il va (Nord / Sud / Est / Ouest),
   mouvement (tout droit, gauche, droite), ou « arrêté » s'il ne bouge presque pas (voiture garée).
4. Image du sol vue du dessus : médiane de plusieurs images (les objets qui bougent disparaissent),
   redressée par l'homographie -> texture du sol réel dans la scène 3D.

Sorties : videos/<nom>_analyse/trajectoires.json et sol.png
"""
from __future__ import annotations

import json
import math
from collections import Counter, defaultdict
from pathlib import Path
from typing import Callable

import numpy as np

from vision.video_analyzer import output_dir_for

_COCO = {0: "pieton", 1: "velo", 2: "voiture", 3: "moto", 5: "bus", 7: "camion"}
PX_PER_M = 12          # résolution de l'image du sol


def calib_path_for(video: Path) -> Path:
    video = Path(video)
    return video.with_name(video.stem + ".calib.json")


class Calibration:
    def __init__(self, d: dict, frame_size: tuple[int, int] | None = None):
        import cv2
        self.d = d
        src = np.array(d["image_points"], np.float32)
        if frame_size and tuple(d.get("frame_size", frame_size)) != tuple(frame_size):
            sx, sy = frame_size[0] / d["frame_size"][0], frame_size[1] / d["frame_size"][1]
            src = src * np.array([sx, sy], np.float32)
        dst = np.array(d["ground_points"], np.float32)
        self.H = cv2.getPerspectiveTransform(src, dst)
        self.extent = d.get("extent", [-30, 30, -30, 30])
        self.center = d.get("center", [0, 0])
        self.lights = d.get("lights", [])

    @classmethod
    def load(cls, path: Path, frame_size=None) -> "Calibration":
        return cls(json.loads(Path(path).read_text(encoding="utf-8")), frame_size)

    def to_ground(self, x: float, y: float) -> tuple[float, float] | None:
        p = self.H @ np.array([x, y, 1.0])
        if abs(p[2]) < 1e-9 or p[2] < 0:
            return None
        gx, gy = p[0] / p[2], p[1] / p[2]
        x0, x1, y0, y1 = self.extent
        if not (x0 <= gx <= x1 and y0 <= gy <= y1):
            return None
        return float(gx), float(gy)

    def ground_image(self, frame: np.ndarray) -> np.ndarray:
        """Vue du dessus du sol (x vers la droite, y vers le haut), PX_PER_M pixels par mètre."""
        import cv2
        x0, x1, y0, y1 = self.extent
        w, h = int((x1 - x0) * PX_PER_M), int((y1 - y0) * PX_PER_M)
        # mètres -> pixels de l'image du sol (y inversé : le nord en haut)
        M = np.array([[PX_PER_M, 0, -x0 * PX_PER_M], [0, -PX_PER_M, y1 * PX_PER_M], [0, 0, 1]], np.float64)
        return cv2.warpPerspective(frame, M @ self.H, (w, h), flags=cv2.INTER_LINEAR,
                                   borderMode=cv2.BORDER_CONSTANT, borderValue=(70, 74, 78))


def default_calibration(w: int, h: int) -> dict:
    """Calibrage grossier (vue de dessus supposée, 1 m ≈ largeur/40) quand il n'y a pas de fichier."""
    s = 40.0 / w
    return {"frame_size": [w, h], "image_points": [[0, 0], [w, 0], [w, h], [0, h]],
            "ground_points": [[0, h * s], [w * s, h * s], [w * s, 0], [0, 0]],
            "extent": [-2, w * s + 2, -2, h * s + 2], "center": [w * s / 2, h * s / 2], "lights": [],
            "approximatif": True}


def _arm(p, center) -> str:
    """Bras du carrefour où se trouve un point : N, S, E ou O (selon l'angle autour du centre)."""
    ang = math.degrees(math.atan2(p[1] - center[1], p[0] - center[0]))   # 0 = est, 90 = nord
    if -45 <= ang < 45:
        return "E"
    if 45 <= ang < 135:
        return "N"
    if ang >= 135 or ang < -135:
        return "O"
    return "S"


_HEADING = {"N": 90, "E": 0, "S": -90, "O": 180}   # direction du mouvement quand on SORT par ce bras


def _movement(origin: str, dest: str) -> str:
    if origin == dest:
        return "demi-tour"
    # direction d'entrée : on arrive DEPUIS le bras d'origine, donc on roule vers l'opposé
    entry = (_HEADING[origin] + 180) % 360
    exit_ = _HEADING[dest] % 360
    turn = (exit_ - entry + 540) % 360 - 180          # >0 : à gauche (sens trigonométrique)
    if abs(turn) < 45:
        return "tout droit"
    return "gauche" if turn > 0 else "droite"


def _smooth(pts: list, k: int = 5) -> list:
    if len(pts) < k:
        return pts
    arr = np.array(pts, float)
    out = arr.copy()
    h = k // 2
    for i in range(len(arr)):
        a, b = max(0, i - h), min(len(arr), i + h + 1)
        out[i, 1:] = arr[a:b, 1:].mean(axis=0)
    return out.tolist()


def classify_track(tid, kind: str, pts: list, center) -> dict | None:
    """Type de déplacement d'un objet suivi : arrêté (garé / attend), trajet partiel, marche, ou mouvement au carrefour."""
    if pts[-1][0] - pts[0][0] < 0.6:          # vu moins de 0,6 s : bruit de détection
        return None
    (t0, xa, ya), (t1, xb, yb) = pts[0][:3], pts[-1][:3]
    disp = math.hypot(xb - xa, yb - ya)
    mx = sum(p[1] for p in pts) / len(pts)
    my = sum(p[2] for p in pts) / len(pts)
    spread = max(math.hypot(p[1] - mx, p[2] - my) for p in pts)   # le tremblement de la boîte ne compte pas
    path = sum(math.hypot(b[1] - a[1], b[2] - a[2]) for a, b in zip(pts, pts[1:]))
    o = {"id": tid, "type": kind, "t0": t0, "t1": t1, "points": [[round(p[0], 3), round(p[1], 2), round(p[2], 2)]
                                                               for p in pts]}
    if spread < (1.2 if kind == "pieton" else 2.5):
        o["mouvement"] = "arrêté"
        o["position"] = [round(mx, 2), round(my, 2)]
    else:
        org, dst = _arm((xa, ya), center), _arm((xb, yb), center)
        o.update({"origine": org, "destination": dst, "vitesse_moy_kmh": round(path / max(t1 - t0, 0.1) * 3.6, 1)})
        if kind == "pieton":
            o["mouvement"] = "marche"
        elif org == dst or disp < 6:
            o["mouvement"] = "trajet partiel"     # vu seulement sur une branche : on ne devine pas
        else:
            o["mouvement"] = _movement(org, dst)
    return o


_STAB_MOG = {}


def _stab_motion(small, H_ref, ww: int, wh: int):
    """Détection par mouvement sur l'image recalée (drone qui bouge) : fond MOG2 lent (les voitures arrêtées
    au feu restent visibles un moment), bords noirs de la recalage ignorés, petits objets acceptés."""
    import cv2
    import numpy as np
    from vision.detector import Detection, VEHICLE
    st = _STAB_MOG.setdefault((ww, wh), {"mog": cv2.createBackgroundSubtractorMOG2(history=600, varThreshold=30, detectShadows=True), "n": 0})
    ref = cv2.warpPerspective(small, H_ref, (ww, wh))
    valid = cv2.warpPerspective(np.full((wh, ww), 255, np.uint8), H_ref, (ww, wh))
    valid = cv2.erode(valid, np.ones((25, 25), np.uint8))
    st["n"] += 1
    fg = st["mog"].apply(ref, learningRate=0.004 if st["n"] > 10 else -1)
    if st["n"] <= 10:
        return []
    _, fg = cv2.threshold(fg, 200, 255, cv2.THRESH_BINARY)
    fg = cv2.bitwise_and(fg, valid)
    fg = cv2.morphologyEx(fg, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    fg = cv2.morphologyEx(fg, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8), iterations=2)
    out = []
    for c in cv2.findContours(fg, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0]:
        a = cv2.contourArea(c)
        if a < 120 or a > 6000:
            continue
        x, y, w, h = cv2.boundingRect(c)
        if max(w, h) > 6 * min(w, h):
            continue
        out.append(Detection(VEHICLE, (x, y, x + w, y + h), 1.0, "mouvement"))
    return out


def _is_topdown(calib_dict: dict) -> bool:
    """Vrai si le calibrage décrit une vue de dessus (drone) : homographie sol -> image presque affine."""
    try:
        import numpy as np
        import cv2
        H = cv2.getPerspectiveTransform(np.float32(calib_dict["ground_points"]), np.float32(calib_dict["image_points"]))
        H = H / H[2, 2]
        return float(np.hypot(H[2, 0], H[2, 1])) < 0.01
    except (KeyError, TypeError, ValueError, ImportError):
        return False


def extract_trajectories(video: Path, detector: str = "auto", fps: float = 15.0, work_width: int = 1280,
                         progress: Callable[[float], None] | None = None) -> dict:
    import cv2
    from vision.detector import yolo_available
    video = Path(video)
    cap = cv2.VideoCapture(str(video))
    if not cap.isOpened():
        raise FileNotFoundError(f"vidéo illisible : {video}")
    src_fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    W, H = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    n_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    ww = min(work_width, W)
    wh = int(H * ww / W)
    cp = calib_path_for(video)
    calib_dict = json.loads(cp.read_text(encoding="utf-8")) if cp.exists() else default_calibration(ww, wh)
    calib = Calibration(calib_dict, (ww, wh))
    # vue de dessus (drone) : petits véhicules -> image agrandie, seuils plus bas, point = centre de la boîte
    topdown = _is_topdown(calib_dict)
    imgsz, conf = (1920, 0.1) if topdown else (960, 0.25)
    tracker = str(Path(__file__).with_name("bytetrack_drone.yaml")) if topdown else "bytetrack.yaml"
    if topdown:
        fps = min(fps, 10.0)
    # drone qui bouge / zoome ("stabiliser": true dans le calibrage) : chaque image est recalée sur la 1re
    # (points ORB du décor + RANSAC), pour que les positions au sol restent justes pendant le mouvement.
    stab = bool(calib_dict.get("stabiliser"))
    orb = cv2.ORB_create(3000) if stab else None
    bfm = cv2.BFMatcher(cv2.NORM_HAMMING) if stab else None
    stab_prev, H_acc = None, None
    stride = max(1, round(src_fps / fps))
    use_yolo = detector == "yolo" or (detector == "auto" and yolo_available())
    if calib_dict.get("detecteur") == "mouvement":      # vue de dessus où YOLO (entraîné vu de la rue) se trompe
        use_yolo = False
    tracks: dict[int, dict] = defaultdict(lambda: {"types": Counter(), "pts": []})
    frames_for_bg = []
    if use_yolo:
        from ultralytics import YOLO
        model = YOLO("yolov8n.pt")
        det_name = "YOLO + ByteTrack"
    else:
        from vision.detector import MotionDetector
        from vision.tracker import CentroidTracker
        md, ct = MotionDetector(), CentroidTracker(max_distance=0.09 * ww, max_missed=int(fps))
        det_name = "Mouvement (OpenCV) + suivi simple"
    idx = 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        idx += 1
        if (idx - 1) % stride:
            continue
        t = (idx - 1) / src_fps
        small = cv2.resize(frame, (ww, wh))
        H_ref = None
        if stab:
            g = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
            kp, de = orb.detectAndCompute(g, None)
            if stab_prev is None or de is None:
                H_acc = np.eye(3)
            else:
                pk, pd = stab_prev
                good = [a for a, b in (m for m in bfm.knnMatch(de, pd, k=2) if len(m) == 2) if a.distance < 0.75 * b.distance]
                if len(good) >= 12:
                    Hs, _ = cv2.findHomography(np.float32([kp[a.queryIdx].pt for a in good]),
                                               np.float32([pk[a.trainIdx].pt for a in good]), cv2.RANSAC, 3.0)
                    if Hs is not None:
                        H_acc = H_acc @ Hs
            if de is not None:
                stab_prev = (kp, de)
            H_ref = H_acc
        if len(frames_for_bg) < 60 and (idx // stride) % 3 == 0:
            frames_for_bg.append(small if H_ref is None else cv2.warpPerspective(small, H_ref, (ww, wh)))
        if use_yolo:
            res = model.track(small, persist=True, tracker=tracker, classes=list(_COCO), conf=conf,
                              imgsz=imgsz, verbose=False)[0]
            if res.boxes is not None and res.boxes.id is not None:
                for b, tid in zip(res.boxes, res.boxes.id.int().tolist()):
                    cls = int(b.cls[0])
                    x1, y1, x2, y2 = b.xyxy[0].tolist()
                    kind = _COCO.get(cls, "voiture")
                    foot = ((x1 + x2) / 2, (y1 + y2) / 2 if topdown else (y2 if kind == "pieton" else y1 + 0.85 * (y2 - y1)))
                    if H_ref is not None:
                        q = H_ref @ [foot[0], foot[1], 1.0]
                        foot = (q[0] / q[2], q[1] / q[2])
                    g = calib.to_ground(*foot)
                    if g:
                        tr = tracks[tid]
                        tr["types"][kind] += 1
                        tr["pts"].append([round(t, 3), round(g[0], 2), round(g[1], 2)])
        else:
            if stab:                                   # mouvement mesuré dans l'image recalée sur la 1re
                dets = _stab_motion(small, H_ref, ww, wh)
                H_ref = None
            else:
                dets = md.detect(small)
            for tr_ in ct.update(dets, t):
                x1, y1, x2, y2 = tr_.det.box
                fx, fy = (x1 + x2) / 2, ((y1 + y2) / 2 if topdown else y1 + 0.85 * (y2 - y1))
                if H_ref is not None:
                    q = H_ref @ [fx, fy, 1.0]
                    fx, fy = q[0] / q[2], q[1] / q[2]
                g = calib.to_ground(fx, fy)
                if g and stab and "roads" in calib_dict:   # vue de dessus : on ne garde que ce qui est sur la chaussée
                    (xa, xb), (ya, yb) = calib_dict["roads"]["ns"], calib_dict["roads"]["eo"]
                    if not (xa - 2 <= g[0] <= xb + 2 or ya - 2 <= g[1] <= yb + 2):
                        g = None
                if g:
                    tr = tracks[tr_.id]
                    tr["types"]["voiture"] += 1
                    tr["pts"].append([round(t, 3), round(g[0], 2), round(g[1], 2)])
        if progress and n_frames:
            progress(min(idx / n_frames, 1.0))
    cap.release()
    duration = n_frames / src_fps if n_frames else (idx / src_fps)

    objects = []
    for tid, tr in tracks.items():
        pts = tr["pts"]
        if len(pts) < 4:
            continue
        o = classify_track(tid, tr["types"].most_common(1)[0][0], _smooth(pts), calib.center)
        if o is None:
            continue
        objects.append(o)

    out_dir = output_dir_for(video)
    out_dir.mkdir(parents=True, exist_ok=True)
    if frames_for_bg:
        bg = np.median(np.stack(frames_for_bg), axis=0).astype(np.uint8)
        cv2.imwrite(str(out_dir / "sol.png"), calib.ground_image(bg))
    data = {"video": video.name, "detecteur": det_name, "duree_s": round(duration, 2),
            "calibrage": {k: calib_dict.get(k) for k in ("extent", "center", "lights", "roads")}
            | {k: calib_dict[k] for k in ("image_points", "ground_points", "frame_size", "stabiliser") if k in calib_dict}
            | {"approximatif": bool(calib_dict.get("approximatif")), "px_par_m": PX_PER_M},
            "resume": summarize(objects),
            "objets": objects}
    (out_dir / "trajectoires.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return data


def summarize(objects: list) -> dict:
    od = Counter(f"{o['origine']}->{o['destination']} ({o['mouvement']})" for o in objects
                 if o["mouvement"] not in ("arrêté", "trajet partiel", "marche"))
    return {"objets": len(objects), "par_type": dict(Counter(o["type"] for o in objects)),
            "arretes": sum(1 for o in objects if o["mouvement"] == "arrêté"),
            "partiels": sum(1 for o in objects if o["mouvement"] == "trajet partiel"),
            "mouvements": dict(od.most_common())}


def reclassify(video: Path) -> dict:
    """Recalcule arrêté / partiel / mouvement à partir d'un trajectoires.json existant (sans relancer YOLO)."""
    path = output_dir_for(Path(video)) / "trajectoires.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    center = data["calibrage"]["center"]
    objs = [classify_track(o["id"], o["type"], o["points"], center) for o in data["objets"]]
    data["objets"] = [o for o in objs if o is not None]
    data["resume"] = summarize(data["objets"])
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return data
