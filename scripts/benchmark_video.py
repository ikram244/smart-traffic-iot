"""Compare adaptatif vs temps fixe avec le trafic RÉEL mesuré dans la vidéo (comptages.csv).

  python scripts/benchmark_video.py --csv videos/InputVideo_analyse/comptages.csv
  python scripts/benchmark_video.py --csv ... --net sumo_networks/<dossier>/<fichier>.net.xml --tls <id>

Les arrivées de la vidéo (rejouée en boucle) sont injectées dans SUMO sur le carrefour choisi ;
mêmes arrivées, même graine pour les deux contrôleurs. Chiffres tirés des fichiers tripinfo de SUMO.
"""
import argparse
import statistics
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from config.settings import AppConfig                       # noqa: E402
from scripts.benchmark import trip_stats                    # noqa: E402
from simulation.runner import run_headless                  # noqa: E402
from vision.video_analyzer import load_counts               # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", required=True, type=Path)
    ap.add_argument("--net", default=str(ROOT / "sumo_networks/fixture_cross/map.net.xml"))
    ap.add_argument("--tls", default="1001")
    ap.add_argument("--duration", type=int, default=900)
    ap.add_argument("--scale", type=float, default=1.0, help="multiplie les arrivées vidéo")
    ap.add_argument("--seeds", type=int, default=3)
    a = ap.parse_args()
    records = load_counts(a.csv)
    ta, tb = sum(r["a_arrivees"] for r in records), sum(r["b_arrivees"] for r in records)
    n = len(records) or 1
    print(f"Vidéo : {n} s, arrivées A={ta} ({ta * 3600 // n} véh/h), B={tb} ({tb * 3600 // n} véh/h), échelle x{a.scale}")
    print(f"{'contrôleur':<12}{'véh.':>6}{'attente moy':>13}{'attente max':>13}{'perte tps moy':>15}")
    for kind in ("fixed", "adaptive"):
        runs = []
        for seed in range(1, a.seeds + 1):
            cfg = AppConfig()
            cfg.sim.duration, cfg.sim.seed = a.duration, seed
            cfg.video.enabled, cfg.video.scale = True, a.scale
            with tempfile.TemporaryDirectory() as d:
                r = run_headless(Path(a.net), a.tls, cfg, Path(d), kind, video_records=records)
                runs.append(trip_stats(r["tripinfo"]))
        m = lambda k: round(statistics.mean(x[k] for x in runs), 1)  # noqa: E731
        print(f"{kind:<12}{m('n'):>6}{m('attente_moy_s'):>12}s{m('attente_max_s'):>12}s{m('perte_temps_moy_s'):>14}s")


if __name__ == "__main__":
    main()
