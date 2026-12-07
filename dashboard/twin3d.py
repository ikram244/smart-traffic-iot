"""Page 3D du jumeau SUMO : géométrie du carrefour OSM + véhicules SUMO en direct + vraie vidéo à côté."""
from __future__ import annotations

import base64
import json
from functools import lru_cache
from pathlib import Path

from dashboard.replay3d import MAX_VIDEO_BYTES, VENDOR, _b64

TEMPLATE = Path(__file__).with_name("twin3d_template.html")


@lru_cache(maxsize=4)
def _geometry(net_file: str, tls_id: str, mtime: float) -> dict:
    from simulation.traci_controller import build_topology
    from simulation.twin_export import geometry
    return geometry(Path(net_file), tls_id, build_topology(Path(net_file), tls_id))


def build_twin_html(net: dict, video: Path | None = None) -> str:
    nf = net["net_file"]
    geo = _geometry(nf, net["tls_id"], Path(nf).stat().st_mtime)
    vid = ""
    mime = "video/mp4"
    if video and Path(video).exists() and Path(video).stat().st_size <= MAX_VIDEO_BYTES:
        vid = base64.b64encode(Path(video).read_bytes()).decode()
        mime = {".webm": "video/webm"}.get(Path(video).suffix.lower(), "video/mp4")
    html = TEMPLATE.read_text(encoding="utf-8")
    html = html.replace("__THREE__", _b64(VENDOR / "three.module.min.js"))
    html = html.replace("__ORBIT__", _b64(VENDOR / "OrbitControls.js"))
    html = html.replace("__VIDEO__", vid)
    data = json.dumps({"geo": geo, "video_mime": mime}, ensure_ascii=False).replace("</", "<\\/")
    return html.replace("__DATA__", data)
