"""Compare contrôleur adaptatif vs temps fixe (25 s) sur le MÊME réseau, mêmes flux, même graine.

Usage : python scripts/benchmark.py [--net sumo_networks/fixture_cross/map.net.xml] [--tls 1001]
Les chiffres affichés viennent des fichiers tripinfo de SUMO (véhicules arrivés), rien n'est inventé.
"""
import argparse
import statistics
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from config.settings import AppConfig                       # noqa: E402
from simulation.runner import run_headless                  # noqa: E402


def trip_stats(path: Path) -> dict:
    trips = [t.attrib for t in ET.parse(path).getroot().iter("tripinfo")]
    w = [float(t["waitingTime"]) for t in trips]
    tl = [float(t["timeLoss"]) for t in trips]
    return {"n": len(trips), "attente_moy_s": round(statistics.mean(w), 1) if w else 0,
            "attente_max_s": round(max(w), 1) if w else 0, "perte_temps_moy_s": round(statistics.mean(tl), 1) if tl else 0}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--net", default="sumo_networks/fixture_cross/map.net.xml")
    ap.add_argument("--tls", default="1001")
    ap.add_argument("--duration", type=int, default=1800)
    ap.add_argument("--seeds", type=int, default=3)
    a = ap.parse_args()
    print(f"{'scénario':<16}{'contrôleur':<10}{'véh.':>6}{'attente moy':>13}{'attente max':>13}{'perte tps moy':>15}")
    for scen, fa, fb in [("equilibre", 500, 500), ("charge_axe_A", 500, 500), ("alterne_5min", 500, 500)]:
        for kind in ("fixed", "adaptive"):
            runs = []
            for seed in range(1, a.seeds + 1):
                cfg = AppConfig(); cfg.sim.duration, cfg.sim.seed, cfg.sim.scenario = a.duration, seed, scen
                cfg.sim.flow_a, cfg.sim.flow_b = fa, fb
                with tempfile.TemporaryDirectory() as d:
                    r = run_headless(Path(a.net), a.tls, cfg, Path(d), kind)
                    runs.append(trip_stats(r["tripinfo"]))
            m = lambda k: round(statistics.mean(x[k] for x in runs), 1)
            print(f"{scen:<16}{kind:<10}{m('n'):>6}{m('attente_moy_s'):>12}s{m('attente_max_s'):>12}s{m('perte_temps_moy_s'):>14}s")


if __name__ == "__main__":
    main()
