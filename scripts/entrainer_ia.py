"""Entraîne l'IA des feux dans SUMO (carrefour OSM choisi dans l'application + demande de la vidéo).

  python scripts/entrainer_ia.py                       (dernier carrefour OSM + dernière vidéo analysée)
  python scripts/entrainer_ia.py --iterations 8 --population 10
Résultat : models/ia_feux.json, utilisé par le contrôleur « 🧠 IA » de l'application.
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from config.settings import AppConfig, NETWORKS_DIR          # noqa: E402
from simulation.ia_training import train                     # noqa: E402
from vision.video_analyzer import load_counts                # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--net")
    ap.add_argument("--tls")
    ap.add_argument("--csv", type=Path, help="comptages.csv de la vidéo (sinon : flux simulés)")
    ap.add_argument("--iterations", type=int, default=6)
    ap.add_argument("--population", type=int, default=8)
    ap.add_argument("--duree", type=int, default=420)
    a = ap.parse_args()
    net, tls = a.net, a.tls
    if not net:
        last = json.loads((NETWORKS_DIR / "last_network.json").read_text(encoding="utf-8"))["network"]
        net, tls = last["net_file"], last["tls_id"]
    csv = a.csv or next(iter(sorted(ROOT.glob("videos/*_analyse/comptages.csv"))), None)
    cfg = AppConfig()
    cfg.video.enabled = bool(csv)
    records = load_counts(csv) if csv else None
    print(f"Carrefour : {net} (feu {tls}) — demande : {csv or 'flux simulés'}")
    m = train(Path(net), tls, cfg, records, a.iterations, a.population, duration=a.duree,
              progress=lambda p, t: print(f"  {p * 100:5.1f} %  {t}"))
    print("\nParamètres appris :", m["parametres"])
    print(f"{'contrôleur':<12}{'attente moy':>12}{'file moy':>10}{'véhicules':>11}")
    for k, lab in (("fixed", "temps fixe"), ("adaptive", "adaptatif"), ("ai", "IA")):
        c = m["comparaison"][k]
        print(f"{lab:<12}{c['attente_moy_s']:>11}s{c['file_moy']:>10}{c['vehicules']:>11}")


if __name__ == "__main__":
    main()
