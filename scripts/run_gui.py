"""Lance la simulation dans SUMO-GUI avec le VRAI contrôleur Python (sans Streamlit).

Exemple (Windows, depuis la racine du projet) :
  python scripts/run_gui.py --net "sumo_networks\\osm_33p24203_m8p49824_r250\\map_tls1202078105.net.xml" --tls 1202078105
Les feux dans la fenêtre SUMO sont ceux décidés par le contrôleur ; la console affiche chaque changement de phase.
"""
import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from config.settings import AppConfig                 # noqa: E402
from simulation.runner import SimulationCore          # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--net", required=True)
    ap.add_argument("--tls", required=True)
    ap.add_argument("--duration", type=int, default=1800)
    ap.add_argument("--speed", type=float, default=1.0, help="1 = temps réel, 5 = 5x plus vite")
    ap.add_argument("--scenario", default="equilibre")
    ap.add_argument("--flow-a", type=int, default=500)
    ap.add_argument("--flow-b", type=int, default=500)
    ap.add_argument("--controller", default="adaptive", choices=["adaptive", "fixed"])
    a = ap.parse_args()
    cfg = AppConfig()
    cfg.sim.gui, cfg.sim.duration, cfg.sim.scenario = True, a.duration, a.scenario
    cfg.sim.flow_a, cfg.sim.flow_b = a.flow_a, a.flow_b
    core = SimulationCore(Path(a.net), a.tls, cfg, Path("sumo_networks/runs/gui"), a.controller)
    core.open()
    print("SUMO-GUI ouvert. Les feux sont pilotés par le contrôleur Python. Ferme la fenêtre ou Ctrl+C pour arrêter.")
    last, period = None, cfg.sim.step_length / max(a.speed, 0.01)
    try:
        while not core.finished():
            t0 = time.time()
            row = core.step()
            if row["phase"] != last:
                print(f"t={int(row['t']):>4}s  {row['phase']:<16} A={row['sig_a']:<6} B={row['sig_b']:<6} files A/B={row['queue_a']}/{row['queue_b']}  {row['reason']}")
                last = row["phase"]
            time.sleep(max(0.0, period - (time.time() - t0)))
    except KeyboardInterrupt:
        pass
    except Exception as exc:
        print("Arrêt :", exc.__class__.__name__, exc)
    finally:
        core.close()


if __name__ == "__main__":
    main()
