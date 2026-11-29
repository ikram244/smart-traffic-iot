"""Analyse vidéo (zones, suivi, comptage) et injection de la demande vidéo dans SUMO — sans YOLO ni SUMO."""
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from config.settings import ControllerConfig, VideoConfig
from controller.adaptive_controller import AdaptiveController, ApproachMetrics as M
from simulation.video_demand import VideoDemand, routes_by_axis, swap_record
from vision.detector import Detection
from vision.tracker import CentroidTracker
from vision.zones import ZoneSet, point_in_polygon, zones_path_for

cv2 = pytest.importorskip("cv2")
ROOT = Path(__file__).resolve().parent.parent


def test_point_in_polygon_and_scaling():
    sq = [(0, 0), (10, 0), (10, 10), (0, 10)]
    assert point_in_polygon((5, 5), sq) and not point_in_polygon((15, 5), sq)
    z = ZoneSet((100, 100), {"A": [sq], "B": [[(50, 50), (60, 50), (60, 60), (50, 60)]], "pietons": []})
    assert z.zone_of((5, 5)) == "A" and z.zone_of((55, 55)) == "B" and z.zone_of((30, 30)) is None
    assert z.scaled(200, 200).zone_of((110, 110)) == "B"


def test_project_video_zones_file_is_valid():
    p = zones_path_for(ROOT / "videos" / "InputVideo.mp4")
    if not p.exists():
        pytest.skip("pas de fichier de zones")
    z = ZoneSet.load(p)
    assert z.zones["A"] and z.zones["B"] and tuple(z.frame_size) == (1920, 1080)


def test_tracker_follows_one_moving_object():
    tr = CentroidTracker(max_distance=50, min_hits=2)
    ids = set()
    for i in range(20):
        x = 10 + 15 * i
        vis = tr.update([Detection("vehicule", (x, 100, x + 40, 130))], i * 0.1)
        ids |= {t.id for t in vis}
    assert ids == {1}
    assert tr.tracks[1].speed() == pytest.approx(150, rel=0.05)      # 15 px / 0,1 s


def _synthetic_video(path: Path, seconds=6, fps=20, w=640, h=360):
    """Fond gris ; une voiture traverse de gauche à droite (axe A) toutes les 2 s, rien sur l'axe B."""
    wr = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), fps, (w, h))
    for f in range(seconds * fps):
        img = np.full((h, w, 3), 90, np.uint8)
        t = f / fps
        for k in range(3):
            start = 2 * k
            if start <= t < start + 2:
                x = int((t - start) / 2 * (w + 80)) - 80
                cv2.rectangle(img, (x, 160), (x + 70, 200), (240, 240, 240), -1)
        wr.write(img)
    wr.release()


def test_video_analyzer_counts_arrivals_per_axis(tmp_path):
    from vision.video_analyzer import VideoAnalyzer, load_counts
    vid = tmp_path / "synthetique.mp4"
    _synthetic_video(vid)
    zones = ZoneSet((640, 360), {"A": [[(150, 130), (450, 130), (450, 230), (150, 230)]],
                                 "B": [[(280, 0), (360, 0), (360, 100), (280, 100)]], "pietons": []})
    recs = []
    an = VideoAnalyzer(vid, zones, "mouvement", analysis_fps=10, work_width=640, on_record=recs.append,
                       out_dir=tmp_path / "out", save_video=False)
    summary = an.run()
    assert summary["arrivees_B"] == 0
    assert 2 <= summary["arrivees_A"] <= 3          # 3 voitures (la 1re pendant le préchauffage du fond peut manquer)
    rows = load_counts(tmp_path / "out" / "comptages.csv")
    assert rows == recs and len(rows) >= 5
    assert sum(r["a_arrivees"] for r in rows) == summary["arrivees_A"]
    assert (tmp_path / "out" / "resume.json").exists() and list((tmp_path / "out" / "images").glob("*.jpg"))


ROUTES = """<routes><vType id="car"/>
<route id="route_A_s_1" edges="a b"/><route id="route_A_l_2" edges="a c"/>
<route id="route_B_s_3" edges="d e"/><route id="route_B_r_4" edges="d f"/></routes>"""


class FakeConn:
    def __init__(self):
        self.added = []
        self.vehicle = SimpleNamespace(add=lambda vid, route, **kw: self.added.append((vid, route)))


def test_video_demand_injects_arrivals_on_the_right_axis(tmp_path):
    rf = tmp_path / "r.rou.xml"
    rf.write_text(ROUTES)
    assert {k: len(v) for k, v in routes_by_axis(rf).items()} == {"A": 2, "B": 2}
    recs = [{"t": 0, "a_arrivees": 2, "b_arrivees": 0, "pietons": 1},
            {"t": 1, "a_arrivees": 0, "b_arrivees": 1, "pietons": 4}]
    d = VideoDemand(rf, VideoConfig(enabled=True), recs)
    conn = FakeConn()
    for t in range(4):                                   # la vidéo (2 s) est rejouée en boucle
        d.step(conn, float(t))
    assert d.injected == {"A": 4, "B": 2}
    assert all(r.startswith("route_A") for v, r in conn.added if v.startswith("video_A"))
    assert all(r.startswith("route_B") for v, r in conn.added if v.startswith("video_B"))
    assert d.pedestrians == 4


def test_video_demand_scale_and_swap(tmp_path):
    rf = tmp_path / "r.rou.xml"
    rf.write_text(ROUTES)
    recs = [{"t": 0, "a_arrivees": 1, "b_arrivees": 0}]
    d = VideoDemand(rf, VideoConfig(enabled=True, scale=0.5, swap_axes=True), recs)
    conn = FakeConn()
    for t in range(10):
        d.step(conn, float(t))
    assert d.injected == {"A": 0, "B": 5}
    assert swap_record({"a_presents": 3, "b_presents": 1})["b_presents"] == 3


def test_video_demand_requires_counts(tmp_path):
    rf = tmp_path / "r.rou.xml"
    rf.write_text(ROUTES)
    with pytest.raises(ValueError):
        VideoDemand(rf, VideoConfig(enabled=True), [])


def test_pedestrian_phase_all_red_then_resume():
    """≥ 3 piétons : après le vert minimal -> jaune -> tout-rouge -> PHASE PIÉTONS (tout rouge ped_phase s)
    -> reprise ; pas de nouvelle phase piétons avant ped_cooldown."""
    cfg = ControllerConfig(min_green=5, max_green=60, yellow=3, all_red=2, ped_threshold=3,
                           ped_phase=20, ped_cooldown=60)
    busy, other = M(queue=6, count=8, max_wait=5), M(queue=1, count=1, max_wait=1)
    ctl = AdaptiveController(cfg)
    peds = [0] * 20 + [6] * 200                       # des piétons arrivent à t = 20 s et restent
    cmds = [ctl.step(float(t), busy, other, peds[t]) for t in range(220)]
    phases = [c.phase.value for c in cmds]
    start = phases.index("pietons")
    assert phases[start - 1].startswith("all_red") and phases[start - 3 - 2].startswith("yellow")
    length = next(i for i, p in enumerate(phases[start:], start) if p != "pietons") - start
    assert length == 20 and all((c.a, c.b) == ("red", "red") for c in cmds[start:start + length])
    assert "piétons" in cmds[start].reason
    assert any(p.startswith("green") for p in phases[start + length:start + length + 5])     # reprise
    # délai entre deux phases piétons respecté, malgré des piétons toujours présents
    starts = [i for i in range(1, 220) if phases[i] == "pietons" and phases[i - 1] != "pietons"]
    assert len(starts) >= 2 and all(b - a >= 60 for a, b in zip(starts, starts[1:]))
    assert all(is_safe(c) for c in cmds)


def is_safe(c):
    return c.a == "red" or c.b == "red"


def test_no_pedestrian_phase_below_threshold():
    cfg = ControllerConfig(min_green=5, max_green=30, yellow=3, all_red=2, ped_threshold=3)
    ctl = AdaptiveController(cfg)
    cmds = [ctl.step(float(t), M(4, 5, 3), M(4, 5, 3), 2) for t in range(200)]
    assert "pietons" not in {c.phase.value for c in cmds}


def test_video_demand_smooths_pedestrians(tmp_path):
    rf = tmp_path / "r.rou.xml"
    rf.write_text(ROUTES)
    recs = [{"t": i, "a_arrivees": 0, "b_arrivees": 0, "pietons": p} for i, p in enumerate([9, 0, 12, 0, 8, 0, 0, 0, 0, 0])]
    d = VideoDemand(rf, VideoConfig(enabled=True), recs)
    conn = FakeConn()
    seen = []
    for t in range(10):
        d.step(conn, float(t))
        seen.append(d.pedestrians)
    assert seen[:5] == [9, 9, 12, 12, 12]             # plus de clignotement 9 / 0 / 12 / 0
    assert seen[-1] == 0                               # les piétons partis finissent par disparaître
