"""Ouvre le carrefour choisi dans SUMO-GUI : voitures qui roulent, feux pilotés par TON contrôleur Python.

Usage (depuis la racine du projet) :
    python scripts/run_sumo_gui.py                    # prend le dernier réseau préparé dans Streamlit
    python scripts/run_sumo_gui.py --flow-a 900 --flow-b 900 --delay 100
    python scripts/run_sumo_gui.py --net "sumo_networks\\...\\map_tls123.net.xml" --tls 123
    python scripts/run_sumo_gui.py --no-gui --duration 60   # même chose sans fenêtre (test)
"""
import argparse
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import sumolib                                              # noqa: E402
from config.settings import AppConfig                       # noqa: E402
from simulation.runner import SimulationCore                # noqa: E402


def latest_network():
    import json
    last = ROOT / "sumo_networks" / "last_network.json"
    if last.exists():
        try:
            n = json.loads(last.read_text(encoding="utf-8"))["network"]
            if Path(n["net_file"]).exists():
                return Path(n["net_file"]), n["tls_id"]
        except (OSError, ValueError, KeyError, TypeError):
            pass
    nets = sorted((ROOT / "sumo_networks").glob("*/*_tls*.net.xml"), key=lambda p: p.stat().st_mtime, reverse=True)
    for p in nets:
        m = re.search(r"_tls(.+)\.net\.xml$", p.name)
        if m:
            return p, m.group(1)
    raise SystemExit("Aucun réseau *_tls*.net.xml trouvé : prépare d'abord un carrefour dans Streamlit (onglet Carte & réseau).")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--net")
    ap.add_argument("--tls")
    ap.add_argument("--duration", type=int, default=1800)
    ap.add_argument("--flow-a", type=int, default=700, help="véh/h sur l'axe A")
    ap.add_argument("--flow-b", type=int, default=700, help="véh/h sur l'axe B")
    ap.add_argument("--scenario", default="equilibre")
    ap.add_argument("--controller", default="adaptive", choices=["adaptive", "fixed"])
    ap.add_argument("--delay", type=int, default=100, help="ms entre deux pas (100 = 10x plus rapide que le temps réel)")
    ap.add_argument("--zoom", type=float, default=600)
    ap.add_argument("--no-gui", action="store_true")
    a = ap.parse_args()

    if a.net:
        net, tls = Path(a.net), a.tls
        if not tls:
            raise SystemExit("--tls est obligatoire avec --net")
    else:
        net, tls = latest_network()
    print(f"Réseau : {net}\nCarrefour (feu) : {tls}")

    cfg = AppConfig()
    cfg.sim.duration, cfg.sim.flow_a, cfg.sim.flow_b, cfg.sim.scenario = a.duration, a.flow_a, a.flow_b, a.scenario
    core = SimulationCore(net, tls, cfg, ROOT / "sumo_networks" / "runs" / "gui", a.controller)
    core.sumo.gui = not a.no_gui
    print(f"Axe A : {core.topo.axis_label['A']} ({len(core.topo.incoming['A'])} approche(s)) | "
          f"Axe B : {core.topo.axis_label['B']} ({len(core.topo.incoming['B'])} approche(s))")
    core.open()

    if not a.no_gui:
        try:   # centre la vue sur le carrefour et zoome
            x, y = sumolib.net.readNet(str(net), withInternal=False).getNode(tls).getCoord()
            core.conn.gui.setOffset("View #0", x, y)
            core.conn.gui.setZoom("View #0", a.zoom)
        except Exception as exc:
            print("(zoom automatique impossible :", exc, ")")

    last = None
    try:
        while not core.finished():
            row = core.step()
            if row["phase"] != last:
                last = row["phase"]
                print(f"t={int(row['t']):>5}s  {row['phase']:<16} A={row['sig_a']:<6} B={row['sig_b']:<6} "
                      f"files A/B={row['queue_a']}/{row['queue_b']}  | {row['reason'][:70]}")
            if not a.no_gui and a.delay > 0:
                time.sleep(a.delay / 1000.0)
    except KeyboardInterrupt:
        print("Arrêt demandé.")
    except Exception as exc:     # fenêtre SUMO fermée, etc.
        print("Simulation interrompue :", exc.__class__.__name__, exc)
    finally:
        core.close()
    print("Terminé. Véhicules partis :", core.stats.departed, "| arrivés :", core.stats.arrived,
          "| passés au carrefour :", core.stats.passed_junction)


if __name__ == "__main__":
    main()
