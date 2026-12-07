"""Rejeu 3D : calibrage, mouvements, timeline des feux, page HTML autonome."""
import json

import numpy as np

from dashboard.replay3d import controller_timeline
from vision.trajectories import Calibration, _arm, _movement


def test_calibration_maps_corners_to_ground():
    cal = Calibration({"frame_size": [1280, 720],
                       "image_points": [[410, 232], [960, 232], [1300, 655], [262, 655]],
                       "ground_points": [[0, 24], [12, 24], [12, 0], [0, 0]],
                       "extent": [-24, 36, -8, 58], "center": [6, 12]})
    x, y = cal.to_ground(262, 655)
    assert abs(x) < 0.1 and abs(y) < 0.1
    x, y = cal.to_ground(960, 232)
    assert abs(x - 12) < 0.1 and abs(y - 24) < 0.1


def test_arms_and_movements():
    c = (6, 12)
    assert _arm((6, 40), c) == "N" and _arm((6, -5), c) == "S"
    assert _arm((30, 12), c) == "E" and _arm((-20, 12), c) == "O"
    assert _movement("S", "N") == "tout droit"
    assert _movement("S", "S") == "demi-tour"
    assert {_movement("S", "O"), _movement("S", "E")} == {"gauche", "droite"}


def test_controller_timeline_has_decisions():
    rows = [{"t": float(t), "a_arret": 5, "a_presents": 8, "b_arret": 0, "b_presents": 1, "pietons": 0}
            for t in range(30)]
    tl = controller_timeline(rows, seconds=30)
    assert len(tl) == 30 and all(len(r) == 4 for r in tl)
    assert any(r[1] == "green" for r in tl)


def test_html_is_self_contained(tmp_path, monkeypatch):
    from dashboard import replay3d
    video = tmp_path / "v.mp4"
    out = tmp_path / "v_analyse"
    out.mkdir()
    data = {"video": "v.mp4", "detecteur": "test", "duree_s": 2.0,
            "calibrage": {"extent": [-10, 10, -10, 10], "center": [0, 0], "lights": [], "approximatif": True,
                          "px_par_m": 12},
            "resume": {"objets": 1, "par_type": {"voiture": 1}, "arretes": 0, "mouvements": {}},
            "objets": [{"id": 1, "type": "voiture", "points": [[0, 0, -5], [2, 0, 5]], "arrete": False,
                        "origine": "S", "destination": "N", "mouvement": "tout droit", "vitesse": 5,
                        "note": "</script>"}]}
    (out / "trajectoires.json").write_text(json.dumps(data), encoding="utf-8")
    monkeypatch.setattr(replay3d, "output_dir_for", lambda v: out)
    html = replay3d.build_html(video)
    assert "cdn" not in html.lower() and "http://" not in html and "<\\/script>" in html
    assert html.count("</script>") >= 2 and np.isfinite(len(html))
