"""Génère un fichier OSM *synthétique* (format OSM XML réel) pour tester netconvert hors-ligne.

ATTENTION : ce n est PAS une vraie donnée OpenStreetMap. C est un carrefour en croix
(+ un petit carrefour secondaire au nord) placé autour de Casablanca, utilisé uniquement
comme fixture de test quand Overpass n est pas joignable.
"""
import math, sys
from pathlib import Path

LAT0, LON0 = 33.5731, -7.5898


def ll(dx, dy):
    return LAT0 + dy / 111320.0, LON0 + dx / (111320.0 * math.cos(math.radians(LAT0)))


def build():
    nodes, ways, nid = {}, [], [1000]

    def node(name, dx, dy, tags=None):
        nid[0] += 1
        nodes[name] = (nid[0], *ll(dx, dy), tags or {})

    node("C", 0, 0, {"highway": "traffic_signals"})
    node("S", 0, -300); node("E", 300, 0); node("W", -300, 0)
    node("N1", 0, 150); node("N2", 0, 300)
    node("N1E", 120, 150); node("N1W", -120, 150)
    t = {"highway": "secondary", "lanes": "2", "maxspeed": "50", "oneway": "no"}
    ways.append((["S", "C", "N1", "N2"], dict(t, name="Axe Nord-Sud")))
    ways.append((["W", "C", "E"], dict(t, name="Axe Est-Ouest")))
    ways.append((["N1W", "N1", "N1E"], {"highway": "residential", "maxspeed": "30", "name": "Rue secondaire"}))
    out = ["<?xml version=\"1.0\" encoding=\"UTF-8\"?>", "<osm version=\"0.6\" generator=\"fixture\">"]
    for name, (i, la, lo, tags) in nodes.items():
        if tags:
            out.append(f"  <node id=\"{i}\" lat=\"{la:.7f}\" lon=\"{lo:.7f}\" version=\"1\">")
            out += [f"    <tag k=\"{k}\" v=\"{v}\"/>" for k, v in tags.items()]
            out.append("  </node>")
        else:
            out.append(f"  <node id=\"{i}\" lat=\"{la:.7f}\" lon=\"{lo:.7f}\" version=\"1\"/>")
    for k, (names, tags) in enumerate(ways, start=5000):
        out.append(f"  <way id=\"{k}\" version=\"1\">")
        out += [f"    <nd ref=\"{nodes[n][0]}\"/>" for n in names]
        out += [f"    <tag k=\"{a}\" v=\"{b}\"/>" for a, b in tags.items()]
        out.append("  </way>")
    out.append("</osm>")
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    p = Path(sys.argv[1] if len(sys.argv) > 1 else "sumo_networks/fixture_cross/map.osm")
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(build(), encoding="utf-8")
    print("écrit", p)
