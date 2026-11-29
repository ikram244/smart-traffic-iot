"""Analyse une vidéo de carrefour : compte véhicules et piétons par axe, chaque seconde.

Exemples (depuis le dossier du projet, venv activé) :
  python scripts/analyser_video.py videos/InputVideo.mp4
  python scripts/analyser_video.py videos/InputVideo.mp4 --afficher                 # fenêtre avec les détections
  python scripts/analyser_video.py videos/InputVideo.mp4 --mqtt --temps-reel --boucle
        -> mode « caméra en direct » : publie les comptages sur MQTT au rythme de la vidéo, en boucle
  python scripts/analyser_video.py videos/InputVideo.mp4 --detecteur mouvement     # sans YOLO

Sorties : videos/<nom>_analyse/comptages.csv, resume.json, images/, annotee.mp4
"""
from __future__ import annotations

import argparse
import json
import sys
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from config.settings import MqttConfig  # noqa: E402
from vision.video_analyzer import VideoAnalyzer  # noqa: E402
from vision.zones import load_or_default, zones_path_for  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video", type=Path)
    ap.add_argument("--detecteur", choices=["auto", "yolo", "mouvement"], default="auto")
    ap.add_argument("--fps", type=float, default=10.0, help="images analysées par seconde de vidéo (défaut 10)")
    ap.add_argument("--largeur", type=int, default=1280, help="largeur de travail en pixels (défaut 1280)")
    ap.add_argument("--afficher", action="store_true", help="ouvre une fenêtre avec les détections en direct")
    ap.add_argument("--mqtt", action="store_true", help="publie chaque seconde sur carrefour/video/comptage")
    ap.add_argument("--broker", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=1883)
    ap.add_argument("--temps-reel", action="store_true", help="avance au rythme réel de la vidéo (mode direct)")
    ap.add_argument("--boucle", action="store_true", help="rejoue la vidéo en boucle (mode direct)")
    ap.add_argument("--sans-video", action="store_true", help="ne pas écrire la vidéo annotée")
    args = ap.parse_args(argv)

    if not args.video.exists():
        print(f"Vidéo introuvable : {args.video}")
        return 1
    import cv2
    cap = cv2.VideoCapture(str(args.video))
    w, h = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    cap.release()
    zones, from_file = load_or_default(args.video, w, h)
    print(f"Zones : {zones_path_for(args.video) if from_file else 'zones par défaut (lancez scripts/calibrer_zones.py)'}")

    bus = None
    on_record = None
    if args.mqtt:
        from iot import topics as T
        from iot.mqtt_bus import MqttBus
        bus = MqttBus(MqttConfig(enabled=True, host=args.broker, port=args.port), "video", monitor=False)
        if not bus.connect():
            print(f"MQTT : {bus.last_error}")
            return 2
        print(f"MQTT connecté à {args.broker}:{args.port} -> publication sur {T.VIDEO_COUNTS}")

        def on_record(rec):
            bus.publish(T.VIDEO_COUNTS, {**rec, "mode": "direct"})
            print(f"t={rec['t']:4d}s  A: {rec['a_presents']} présents / {rec['a_arret']} arrêt / +{rec['a_arrivees']}"
                  f"   B: {rec['b_presents']} / {rec['b_arret']} / +{rec['b_arrivees']}   piétons {rec['pietons']}")

    stop = threading.Event()
    an = VideoAnalyzer(args.video, zones, args.detecteur, args.fps, args.largeur, on_record,
                       save_video=not args.sans_video and not args.boucle, save_images=not args.boucle,
                       realtime=args.temps_reel, show=args.afficher, loop=args.boucle, stop_flag=stop)
    print(f"Détecteur : {an.detector_name} — {an.analysis_fps:.1f} images analysées / s de vidéo")
    if an.detector_name.startswith("Mouvement"):
        print("  (YOLO non installé : pip install ultralytics — le repli « mouvement » ne voit pas les véhicules arrêtés)")

    last = [-1]

    def progress(p):
        pct = int(p * 100)
        if pct // 10 != last[0]:
            last[0] = pct // 10
            print(f"  {pct:3d} %", flush=True)

    try:
        summary = an.run(None if args.mqtt else progress)
    except KeyboardInterrupt:
        stop.set()
        summary = an._write_outputs(0)
    finally:
        if bus:
            bus.close()
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    print(f"Résultats : {an.out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
