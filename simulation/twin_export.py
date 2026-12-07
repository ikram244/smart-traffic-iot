"""Le jumeau SUMO vu en 3D : géométrie du carrefour OSM (une fois) + état en direct (chaque pas).

- geometry()  : voies et carrefours autour du feu, lus dans le .net.xml (issu d'OpenStreetMap), et la position
                des feux de chaque approche (axe A ou B).
- live_state(): position, cap et type de chaque véhicule SUMO proche, couleur des feux, décision.
L'état est écrit dans static/jumeau.json (servi par Streamlit) ; la page 3D le lit plusieurs fois par seconde.
"""
from __future__ import annotations

import json
import math
import os
from pathlib import Path

import sumolib

ROOT = Path(__file__).resolve().parent.parent
STATE_FILE = ROOT / "static" / "jumeau.json"
_KIND = {"passenger": "voiture", "taxi": "taxi", "bus": "bus", "coach": "bus", "truck": "camion", "trailer": "camion",
         "delivery": "camion", "motorcycle": "moto", "moped": "moto", "bicycle": "velo", "emergency": "voiture"}


def _near(shape, cx, cy, r):
    return any((x - cx) ** 2 + (y - cy) ** 2 < r * r for x, y in shape)


def geometry(net_file: Path, tls_id: str, topo, radius: float = 140.0) -> dict:
    net = sumolib.net.readNet(str(net_file), withInternal=True)
    node = net.getNode(tls_id)
    cx, cy = node.getCoord()
    lanes = []
    for e in net.getEdges(withInternal=True):
        if e.getFunction() in ("walkingarea", "crossing"):
            continue
        for ln in e.getLanes():
            sh = ln.getShape()
            if len(sh) >= 2 and _near(sh, cx, cy, radius) and (ln.allows("passenger") or ln.allows("bus")):
                lanes.append({"s": [[round(x - cx, 2), round(y - cy, 2)] for x, y in sh], "w": round(ln.getWidth(), 2)})
    juncs = []
    for n in net.getNodes():
        sh = n.getShape()
        if len(sh) >= 3 and _near(sh, cx, cy, radius):
            juncs.append([[round(x - cx, 2), round(y - cy, 2)] for x, y in sh])
    lights = []
    for axis in ("A", "B"):
        for eid in topo.incoming[axis]:
            e = net.getEdge(eid)
            sh = e.getLanes()[0].getShape()
            (x1, y1), (x2, y2) = sh[-2], sh[-1]
            d = math.hypot(x2 - x1, y2 - y1) or 1
            ux, uy = (x2 - x1) / d, (y2 - y1) / d
            off = e.getLaneNumber() * 3.2 / 2 + 2.0                       # sur le trottoir, à droite de l'approche
            px, py = x2 - ux * 1.0 + uy * off, y2 - uy * 1.0 - ux * off
            lights.append({"axis": axis, "x": round(px - cx, 2), "y": round(py - cy, 2),
                           "angle": round(math.degrees(math.atan2(ux, uy)), 1)})
    return {"lanes": lanes, "junctions": juncs, "lights": lights, "radius": radius,
            "labels": dict(topo.axis_label), "tls": tls_id, "net": Path(net_file).name}


def live_state(conn, center: tuple[float, float], radius: float, row: dict, controller: str,
               pedestrians: int = 0) -> dict:
    cx, cy = center
    veh = []
    for vid in conn.vehicle.getIDList():
        x, y = conn.vehicle.getPosition(vid)
        if (x - cx) ** 2 + (y - cy) ** 2 > radius * radius:
            continue
        kind = _KIND.get(conn.vehicle.getVehicleClass(vid), "voiture")
        veh.append([vid, round(x - cx, 2), round(y - cy, 2), round(conn.vehicle.getAngle(vid), 1), kind,
                    round(conn.vehicle.getSpeed(vid), 1)])
    return {"t": row["t"], "sig_a": row["sig_a"], "sig_b": row["sig_b"], "phase": row["phase"],
            "reason": row["reason"], "queue_a": row["queue_a"], "queue_b": row["queue_b"],
            "controller": controller, "pietons": pedestrians, "v": veh}


def write_state(state: dict, path: Path = STATE_FILE) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
    try:
        os.replace(tmp, path)
    except OSError:          # fichier en cours de lecture (Windows) : on réessaiera au pas suivant
        pass
