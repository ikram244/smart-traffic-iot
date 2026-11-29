"""Topologie d'un carrefour SUMO + traduction décision -> état des feux SUMO.

Regroupe les approches entrantes en deux axes incompatibles A et B (par orientation),
construit la chaîne d'état `setRedYellowGreenState` pour chaque combinaison de couleurs,
et liste les arêtes à mesurer (approche + arêtes amont).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from pathlib import Path

import sumolib


@dataclass
class JunctionTopology:
    tls_id: str
    n_signals: int
    group_of_link: list[str]            # 'A' | 'B' pour chaque index de signal
    direction_of_link: list[str]        # 's','r','l','t'... pour chaque index
    incoming: dict[str, list[str]]      # {'A': [edges], 'B': [edges]}
    approach_edges: dict[str, list[str]]  # arêtes mesurées (approche + amont)
    outgoing: list[str]
    axis_label: dict[str, str] = field(default_factory=dict)  # ex. {'A': 'Nord-Sud', 'B': 'Est-Ouest'}

    def state_string(self, a: str, b: str) -> str:
        """a, b ∈ {green, yellow, red} -> chaîne SUMO. Vert protégé 'G' (tout droit/droite), 'g' pour les tourne-à-gauche."""
        if a != "red" and b != "red":
            raise ValueError(f"commande incompatible refusée : A={a}, B={b}")   # garde-fou indépendant du contrôleur
        col = {"A": a, "B": b}
        out = []
        for g, d in zip(self.group_of_link, self.direction_of_link):
            c = col[g]
            if c == "green":
                out.append("g" if d in ("l", "L", "t") else "G")
            elif c == "yellow":
                out.append("y")
            else:
                out.append("r")
        return "".join(out)

    def all_red(self) -> str:
        return "r" * self.n_signals


def _edge_bearing(edge) -> float:
    """Cap (degrés 0..360) de la fin de l'arête, vers le carrefour."""
    shape = edge.getShape()
    (x1, y1), (x2, y2) = shape[-2], shape[-1]
    return (math.degrees(math.atan2(x2 - x1, y2 - y1)) + 360) % 360


def _axis_dist(b1: float, b2: float) -> float:
    d = abs(b1 - b2) % 180
    return min(d, 180 - d)


def _compass(b: float) -> str:
    names = ["Nord", "Nord-Est", "Est", "Sud-Est", "Sud", "Sud-Ouest", "Ouest", "Nord-Ouest"]
    return names[int(((b % 360) + 22.5) // 45) % 8]


def _upstream(edge, depth: int) -> list:
    """Arêtes en amont (hors demi-tour) en remontant jusqu'à `depth` niveaux, branches comprises."""
    res, frontier = [], [edge]
    for _ in range(depth):
        nxt = []
        for e in frontier:
            for p in e.getFromNode().getIncoming():
                if p.getFromNode() == e.getToNode() or not p.allows("passenger"):
                    continue
                if p not in res:
                    res.append(p)
                    nxt.append(p)
        frontier = nxt
    return res


def build_topology(net_file: Path, tls_id: str, depth: int = 1) -> JunctionTopology:
    net = sumolib.net.readNet(str(net_file), withInternal=False)
    tls = net.getTLS(tls_id)
    if tls is None:
        raise ValueError(f"{tls_id} n'est pas un feu tricolore dans {net_file}")
    node = net.getNode(tls_id)
    inc = [e for e in node.getIncoming() if e.allows("passenger")]
    if len(inc) < 2:
        raise ValueError("au moins 2 approches entrantes sont nécessaires")

    # Axe de référence A = axe de l'approche la plus longue (souvent l'axe principal).
    ref = max(inc, key=lambda e: e.getLength())
    ref_b = _edge_bearing(ref)
    grp = {e.getID(): ("A" if _axis_dist(_edge_bearing(e), ref_b) < 45 else "B") for e in inc}
    if "B" not in grp.values():
        raise ValueError("toutes les approches sont sur le même axe : régulation à 2 axes impossible")

    links = tls.getLinks()                       # {signal_index: [(inLane, outLane, via)]}
    n = len(links)
    group_of_link, dir_of_link = [], []
    for i in range(n):
        in_lane, out_lane, _ = links[i][0]
        edge = in_lane.getEdge()
        group_of_link.append(grp.get(edge.getID(), "A"))
        d = "s"
        for c in edge.getOutgoing().get(out_lane.getEdge(), []):
            if c.getFromLane() == in_lane and c.getToLane() == out_lane:
                d = c.getDirection()
                break
        dir_of_link.append(d)

    incoming = {"A": [], "B": []}
    approach = {"A": [], "B": []}
    for e in inc:
        g = grp[e.getID()]
        incoming[g].append(e.getID())
        for x in [e] + _upstream(e, depth):
            if x.getID() not in approach[g]:
                approach[g].append(x.getID())
    outgoing = [e.getID() for e in node.getOutgoing() if e.allows("passenger")]
    labels = {g: "/".join(sorted({_compass(_edge_bearing(net.getEdge(i))) for i in incoming[g]})) for g in "AB"}
    return JunctionTopology(tls_id, n, group_of_link, dir_of_link, incoming, approach, outgoing, labels)
