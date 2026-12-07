"""Analyse d'une vidéo de carrefour : détection -> suivi -> comptages par zone, chaque seconde de vidéo.

Pour chaque seconde, un enregistrement :
  t            seconde de la vidéo
  a_presents   véhicules présents dans les approches de l'axe A (maximum sur la seconde)
  a_arret      dont véhicules à l'arrêt (= file d'attente)
  a_arrivees   nouveaux véhicules arrivés sur l'axe A pendant cette seconde
  (idem b_*), pietons = piétons dans les zones piétons, a_total / b_total = arrivées cumulées

Sorties (dossier videos/<nom>_analyse/) : comptages.csv, resume.json, images/ (1 image annotée par seconde),
annotee.mp4 (vidéo annotée, lisible avec VLC / Lecteur Windows).
"""
from __future__ import annotations

import csv
import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import numpy as np

from vision.detector import PEDESTRIAN, VEHICLE, make_detector
from vision.tracker import CentroidTracker
from vision.zones import AXES, PED, ZoneSet, draw_zones, load_or_default

FIELDS = ["t", "a_presents", "a_arret", "a_arrivees", "a_total",
          "b_presents", "b_arret", "b_arrivees", "b_total", "pietons"]


def output_dir_for(video: Path) -> Path:
    video = Path(video)
    return video.with_name(video.stem + "_analyse")


@dataclass
class _Second:
    present: dict = field(default_factory=lambda: {"A": 0, "B": 0})
    stopped: dict = field(default_factory=lambda: {"A": 0, "B": 0})
    arrivals: dict = field(default_factory=lambda: {"A": 0, "B": 0})
    peds: int = 0


class VideoAnalyzer:
    def __init__(self, video: Path, zones: ZoneSet | None = None, detector: str = "auto",
                 analysis_fps: float = 10.0, work_width: int = 1280,
                 on_record: Callable[[dict], None] | None = None,
                 out_dir: Path | None = None, save_images: bool = True, save_video: bool = True,
                 realtime: bool = False, show: bool = False, max_seconds: float | None = None,
                 loop: bool = False, stop_flag=None, yolo_conf: float = 0.3, yolo_imgsz: int = 960):
        import cv2
        self.cv2 = cv2
        self.video = Path(video)
        cap = cv2.VideoCapture(str(self.video))
        if not cap.isOpened():
            raise FileNotFoundError(f"vidéo illisible : {self.video}")
        self.src_fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
        self.src_w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        self.src_h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        self.n_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        cap.release()
        if zones is None:
            zones, _ = load_or_default(self.video, self.src_w, self.src_h)
        self.work_w = min(work_width, self.src_w)
        self.work_h = int(self.src_h * self.work_w / self.src_w)
        self.zones = zones.scaled(self.work_w, self.work_h)
        self.detector = make_detector(detector, conf=yolo_conf, imgsz=yolo_imgsz)
        self.detector_name = self.detector.name
        self.stride = max(1, round(self.src_fps / analysis_fps))
        self.analysis_fps = self.src_fps / self.stride
        self.tracker = CentroidTracker(max_distance=0.09 * self.work_w, max_missed=int(self.analysis_fps))
        self.stop_speed = 0.015 * self.work_w                   # px/s sous lequel un véhicule est « à l'arrêt »
        self.on_record = on_record
        self.out_dir = Path(out_dir) if out_dir else output_dir_for(self.video)
        self.save_images, self.save_video = save_images, save_video
        self.realtime, self.show, self.loop = realtime, show, loop
        self.max_seconds = max_seconds
        self.stop_flag = stop_flag
        self.records: list[dict] = []
        self.totals = {"A": 0, "B": 0}

    # ------------------------------------------------------------------------------
    def _annotate(self, frame: np.ndarray, tracks, sec: _Second, t: float) -> np.ndarray:
        cv2 = self.cv2
        img = draw_zones(frame, self.zones, 0.18)
        col = {"A": (60, 220, 60), "B": (255, 150, 30), PED: (0, 220, 255), None: (170, 170, 170)}
        for tr in tracks:
            zone = self.zones.zone_of(tr.det.anchor)
            c = col[PED] if tr.kind == PEDESTRIAN else col.get(zone, col[None])
            x1, y1, x2, y2 = tr.det.box
            cv2.rectangle(img, (x1, y1), (x2, y2), c, 2)
            sp = tr.speed()
            tag = f"#{tr.id}" + (" arret" if (sp is not None and sp < self.stop_speed and tr.kind == VEHICLE) else "")
            cv2.putText(img, tag, (x1, max(15, y1 - 5)), cv2.FONT_HERSHEY_SIMPLEX, 0.5, c, 2)
        lab = self.zones.labels
        lines = [f"t = {t:5.1f} s   detecteur : {self.detector_name}",
                 f"Axe A ({lab.get('A', '')}) : {sec.present['A']} presents, {sec.stopped['A']} a l'arret, total arrivees {self.totals['A']}",
                 f"Axe B ({lab.get('B', '')}) : {sec.present['B']} presents, {sec.stopped['B']} a l'arret, total arrivees {self.totals['B']}",
                 f"Pietons : {sec.peds}"]
        cv2.rectangle(img, (0, 0), (img.shape[1], 24 * len(lines) + 10), (0, 0, 0), -1)
        for i, s in enumerate(lines):
            cv2.putText(img, s, (10, 24 * (i + 1)), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
        return img

    def _emit(self, second: int, sec: _Second) -> dict:
        rec = {"t": second,
               "a_presents": sec.present["A"], "a_arret": sec.stopped["A"], "a_arrivees": sec.arrivals["A"],
               "a_total": self.totals["A"],
               "b_presents": sec.present["B"], "b_arret": sec.stopped["B"], "b_arrivees": sec.arrivals["B"],
               "b_total": self.totals["B"], "pietons": sec.peds}
        self.records.append(rec)
        if self.on_record:
            self.on_record(dict(rec))
        return rec

    def run(self, progress: Callable[[float], None] | None = None) -> dict:
        cv2 = self.cv2
        self.out_dir.mkdir(parents=True, exist_ok=True)
        img_dir = self.out_dir / "images"
        if self.save_images:
            img_dir.mkdir(exist_ok=True)
            for old in img_dir.glob("*.jpg"):
                old.unlink()
        writer = None
        if self.save_video:
            writer = cv2.VideoWriter(str(self.out_dir / "annotee.mp4"), cv2.VideoWriter_fourcc(*"mp4v"),
                                     self.analysis_fps, (self.work_w, self.work_h))
        t_wall0 = time.time()
        offset = 0.0                    # temps cumulé des boucles précédentes (mode boucle)
        second, sec, frame_idx = 0, _Second(), 0
        last_img = None
        cap = cv2.VideoCapture(str(self.video))
        try:
            while True:
                if self.stop_flag is not None and self.stop_flag.is_set():
                    break
                ok, frame = cap.read()
                if not ok:
                    if self.loop:
                        offset += self.n_frames / self.src_fps
                        cap.release()
                        cap = cv2.VideoCapture(str(self.video))
                        frame_idx = 0
                        self.tracker = CentroidTracker(self.tracker.max_distance, self.tracker.max_missed)
                        continue
                    break
                frame_idx += 1
                if (frame_idx - 1) % self.stride:
                    continue
                t = offset + (frame_idx - 1) / self.src_fps
                if self.max_seconds is not None and t >= self.max_seconds:
                    break
                while int(t) > second:                      # changement de seconde -> enregistrement
                    self._emit(second, sec)
                    if self.save_images and last_img is not None:
                        cv2.imwrite(str(img_dir / f"t{second:04d}.jpg"), last_img)
                    second, sec = second + 1, _Second()
                if self.realtime:
                    lag = t - (time.time() - t_wall0)
                    if lag > 0:
                        time.sleep(lag)
                small = cv2.resize(frame, (self.work_w, self.work_h))
                dets = self.detector.detect(small)
                tracks = self.tracker.update(dets, t)
                present = {"A": 0, "B": 0}
                stopped = {"A": 0, "B": 0}
                peds = 0
                for tr in tracks:
                    if tr.kind == PEDESTRIAN:
                        if self.zones.in_zone(tr.det.anchor, PED):
                            peds += 1
                        continue
                    zone = self.zones.zone_of(tr.det.anchor)
                    if zone not in AXES:
                        continue
                    present[zone] += 1
                    sp = tr.speed()
                    if sp is not None and sp < self.stop_speed:
                        stopped[zone] += 1
                    if tr.counted_axis is None:          # première fois vu dans une approche : une arrivée
                        tr.counted_axis = zone
                        sec.arrivals[zone] += 1
                        self.totals[zone] += 1
                for ax in AXES:
                    sec.present[ax] = max(sec.present[ax], present[ax])
                    sec.stopped[ax] = max(sec.stopped[ax], stopped[ax])
                sec.peds = max(sec.peds, peds)
                if self.save_images or writer is not None or self.show:
                    last_img = self._annotate(small, tracks, sec, t)
                    if writer is not None:
                        writer.write(last_img)
                    if self.show:
                        cv2.imshow("Analyse video - carrefour (q pour quitter)", last_img)
                        if cv2.waitKey(1) & 0xFF == ord("q"):
                            break
                if progress and self.n_frames and not self.loop:
                    progress(min(frame_idx / self.n_frames, 1.0))
            if sec.present["A"] or sec.present["B"] or sec.arrivals["A"] or sec.arrivals["B"] or sec.peds:
                self._emit(second, sec)
                if self.save_images and last_img is not None:
                    cv2.imwrite(str(img_dir / f"t{second:04d}.jpg"), last_img)
        finally:
            cap.release()
            if writer is not None:
                writer.release()
            if self.show:
                cv2.destroyAllWindows()
        return self._write_outputs(time.time() - t_wall0)

    def _write_outputs(self, elapsed: float) -> dict:
        with open(self.out_dir / "comptages.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=FIELDS)
            w.writeheader()
            w.writerows(self.records)
        n = len(self.records) or 1
        summary = {
            "video": self.video.name, "detecteur": self.detector_name,
            "duree_s": len(self.records), "images_analysees_par_s": round(self.analysis_fps, 1),
            "temps_calcul_s": round(elapsed, 1),
            "arrivees_A": self.totals["A"], "arrivees_B": self.totals["B"],
            "debit_A_veh_h": round(self.totals["A"] * 3600 / n),
            "debit_B_veh_h": round(self.totals["B"] * 3600 / n),
            "file_max_A": max((r["a_arret"] for r in self.records), default=0),
            "file_max_B": max((r["b_arret"] for r in self.records), default=0),
            "pietons_max": max((r["pietons"] for r in self.records), default=0),
            "labels": self.zones.labels,
        }
        (self.out_dir / "resume.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
        return summary


def load_counts(csv_path: Path) -> list[dict]:
    with open(csv_path, newline="", encoding="utf-8") as f:
        return [{k: int(float(v)) for k, v in row.items()} for row in csv.DictReader(f)]
