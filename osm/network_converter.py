"""Conversion OSM -> réseau SUMO (netconvert) et sélection du carrefour à feux."""
from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path

import sumolib

from config.settings import sumo_tool


class ConversionError(RuntimeError):
    pass


NETCONVERT_OPTS = [
    "--geometry.remove", "--roundabouts.guess", "--junctions.join",
    "--tls.guess-signals", "--tls.discard-simple", "--remove-edges.isolated",
    "--keep-edges.by-vclass", "passenger", "--no-warnings", "true",
]


def _run(cmd: list[str]) -> None:
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        raise ConversionError(f"netconvert a échoué ({res.returncode}) :\n{res.stderr or res.stdout}")


def convert_osm(osm_file: Path, net_file: Path | None = None) -> Path:
    """OSM -> .net.xml. Les identifiants de jonction SUMO sont les identifiants de nœuds OSM."""
    osm_file = Path(osm_file)
    net_file = Path(net_file) if net_file else osm_file.with_suffix(".net.xml")
    _run([sumo_tool("netconvert"), "--osm-files", str(osm_file), "-o", str(net_file), *NETCONVERT_OPTS])
    if not net_file.exists():
        raise ConversionError("netconvert n a produit aucun fichier .net.xml")
    return net_file


@dataclass
class JunctionInfo:
    id: str
    type: str
    x: float
    y: float
    lon: float
    lat: float
    n_incoming: int
    distance_m: float = 0.0
    in_roundabout: bool = False


def list_junctions(net_file: Path, min_incoming: int = 3) -> list[JunctionInfo]:
    net = sumolib.net.readNet(str(net_file), withInternal=False)
    rb = {nid for r in net.getRoundabouts() for nid in r.getNodes()}
    out = []
    for node in net.getNodes():
        inc = [e for e in node.getIncoming() if e.allows("passenger")]
        if len(inc) < min_incoming:
            continue
        x, y = node.getCoord()
        lon, lat = net.convertXY2LonLat(x, y)
        out.append(JunctionInfo(node.getID(), node.getType() or "", x, y, lon, lat, len(inc),
                                in_roundabout=node.getID() in rb))
    return out


def candidate_junctions(net_file: Path, lat: float, lon: float, k: int = 6, max_dist_m: float = 300.0,
                        min_incoming: int = 3) -> list[JunctionInfo]:
    """Carrefours proches du point cliqué. Les vrais carrefours passent avant les nœuds de rond-point."""
    net = sumolib.net.readNet(str(net_file), withInternal=False)
    px, py = net.convertLonLat2XY(lon, lat)
    cands = list_junctions(net_file, min_incoming)
    for j in cands:
        j.distance_m = ((j.x - px) ** 2 + (j.y - py) ** 2) ** 0.5
    near = [j for j in cands if j.distance_m <= max_dist_m] or sorted(cands, key=lambda j: j.distance_m)[:k]
    # Priorité : vrais carrefours à feux avec 4 approches ou plus (4 poteaux), puis les autres.
    def _key(j):
        four_tls = j.n_incoming >= 4 and "traffic_light" in j.type
        return (j.in_roundabout, not four_tls, j.distance_m)
    return sorted(near, key=_key)[:k]


def nearest_junction(net_file: Path, lat: float, lon: float, min_incoming: int = 3) -> JunctionInfo:
    """Meilleur carrefour : le plus proche qui n'est PAS un nœud de rond-point (sinon le plus proche)."""
    c = candidate_junctions(net_file, lat, lon, 1, min_incoming=min_incoming)
    if not c:
        raise ConversionError("Aucune intersection (>= %d routes entrantes) dans ce réseau." % min_incoming)
    return c[0]


def ensure_traffic_light(net_file: Path, junction_id: str) -> Path:
    """Garantit que la jonction est un feu tricolore ; sinon régénère le réseau avec --tls.set."""
    net = sumolib.net.readNet(str(net_file), withInternal=False)
    node = net.getNode(junction_id)
    if node.getType() == "traffic_light" and net.getTLS(junction_id) is not None:
        return Path(net_file)
    out = Path(net_file).with_name(Path(net_file).name.replace(".net.xml", "") + f"_tls{junction_id}.net.xml")
    _run([sumo_tool("netconvert"), "-s", str(net_file), "-o", str(out),
          "--tls.set", junction_id, "--tls.default-type", "static", "--no-warnings", "true"])
    return out


def validate_network(net_file: Path, junction_id: str) -> dict:
    """Vérifie que le réseau est exploitable pour une régulation à feux ; retourne un diagnostic."""
    net = sumolib.net.readNet(str(net_file), withInternal=False)
    problems, warnings = [], []
    try:
        node = net.getNode(junction_id)
    except Exception:
        return {"ok": False, "problems": [f"jonction {junction_id} introuvable"]}
    incoming = [e for e in node.getIncoming() if e.allows("passenger")]
    outgoing = [e for e in node.getOutgoing() if e.allows("passenger")]
    if node.getType() != "traffic_light" or net.getTLS(junction_id) is None:
        problems.append("la jonction n est pas un feu tricolore")
    if len(incoming) < 2:
        problems.append("moins de 2 approches entrantes")
    if not outgoing:
        problems.append("aucune sortie")
    if any(junction_id in r.getNodes() for r in net.getRoundabouts()):
        warnings.append("ce nœud fait partie d'un rond-point : une régulation à 2 axes y est peu pertinente")
    return {"ok": not problems, "problems": problems, "warnings": warnings, "incoming": [e.getID() for e in incoming],
            "outgoing": [e.getID() for e in outgoing], "n_edges": len(net.getEdges())}
