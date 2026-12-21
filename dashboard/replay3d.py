"""Construit la page 3D « rejouer la vidéo » (Three.js) à partir de trajectoires.json + sol.png.

La page est autonome (un seul fichier HTML, données incluses) : affichée dans Streamlit et enregistrée dans
videos/<nom>_analyse/replay3d.html pour l'ouvrir en plein écran dans le navigateur.
Three.js (licence MIT, dashboard/vendor/) est inclus dans la page : elle fonctionne sans internet.
"""
from __future__ import annotations

import base64
import json
from pathlib import Path

from config.settings import ControllerConfig
from controller.adaptive_controller import AdaptiveController, ApproachMetrics
from vision.video_analyzer import load_counts, output_dir_for

TEMPLATE = Path(__file__).with_name("replay3d_template.html")
VENDOR = Path(__file__).with_name("vendor")
MAX_VIDEO_BYTES = 40 * 1024 * 1024


def _b64(path: Path) -> str:
    return base64.b64encode(path.read_bytes()).decode()


def controller_timeline(counts: list[dict], seconds: int = 180, cfg: ControllerConfig | None = None) -> list:
    """Décisions de notre contrôleur, seconde par seconde, avec les comptages caméra de la vidéo (en boucle).
    -> [[t, feu_A, feu_B, raison], ...]"""
    if not counts:
        return []
    ctl = AdaptiveController(cfg or ControllerConfig())
    out = []
    for t in range(seconds):
        r = counts[t % len(counts)]
        a = ApproachMetrics(queue=int(r.get("a_arret", 0)), count=int(r.get("a_presents", 0)), max_wait=0)
        b = ApproachMetrics(queue=int(r.get("b_arret", 0)), count=int(r.get("b_presents", 0)), max_wait=0)
        c = ctl.step(float(t), a, b, int(r.get("pietons", 0)))
        out.append([t, c.a, c.b, c.reason])
    return out


def build_html(video: Path) -> str:
    out = output_dir_for(video)
    traj = json.loads((out / "trajectoires.json").read_text(encoding="utf-8"))
    # homographie sol <-> image (pour lire la vraie couleur des véhicules dans la vidéo, jumeau synchronisé)
    calib_file = Path(video).with_suffix(".calib.json")
    if calib_file.exists():
        try:
            cal = json.loads(calib_file.read_text(encoding="utf-8"))
            for k in ("image_points", "ground_points", "frame_size", "stabiliser"):
                if k in cal and k not in traj.get("calibrage", {}):
                    traj.setdefault("calibrage", {})[k] = cal[k]
        except (OSError, ValueError):
            pass
    sol = base64.b64encode((out / "sol.png").read_bytes()).decode() if (out / "sol.png").exists() else ""
    counts = load_counts(out / "comptages.csv") if (out / "comptages.csv").exists() else []
    mime = {".webm": "video/webm", ".mov": "video/quicktime"}.get(Path(video).suffix.lower(), "video/mp4")
    data = {"traj": traj, "sol": sol, "decisions": controller_timeline(counts), "video_mime": mime}
    payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    html = TEMPLATE.read_text(encoding="utf-8")
    html = html.replace("__THREE__", _b64(VENDOR / "three.module.min.js"))
    html = html.replace("__ORBIT__", _b64(VENDOR / "OrbitControls.js"))
    # la vraie vidéo, incluse dans la page pour l'afficher à côté de la 3D (si elle n'est pas trop lourde)
    video = Path(video)
    # version légère pour le navigateur si elle existe (videos/<nom>.web.mp4), sinon la vidéo d'origine
    web = video.with_name(video.stem + ".web.mp4")
    shown = web if web.exists() else video
    vid = _b64(shown) if shown.exists() and shown.stat().st_size <= MAX_VIDEO_BYTES else ""
    html = html.replace("__VIDEO__", vid)
    return html.replace("__DATA__", payload)


def write_html(video: Path) -> Path:
    path = output_dir_for(video) / "replay3d.html"
    path.write_text(build_html(video), encoding="utf-8")
    return path
