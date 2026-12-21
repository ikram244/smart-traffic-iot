"""Onglet Vidéo : choisir la vidéo du carrefour, voir les zones, lancer l'analyse, parcourir les résultats."""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import streamlit as st

from config.settings import VIDEOS_DIR
from vision.detector import yolo_available
from vision.video_analyzer import VideoAnalyzer, load_counts, output_dir_for
from vision.zones import draw_zones, load_or_default, zones_path_for

VIDEO_EXT = (".mp4", ".avi", ".mov", ".mkv")


def list_videos() -> list[Path]:
    if not VIDEOS_DIR.exists():
        return []
    return sorted(p for p in VIDEOS_DIR.iterdir() if p.suffix.lower() in VIDEO_EXT and not p.stem.endswith("_annotee")
                  and not p.name.lower().endswith(".web.mp4"))   # copie légère pour l'affichage seulement


def counts_csv_for(video: Path) -> Path:
    return output_dir_for(video) / "comptages.csv"


def default_counts_csv() -> str:
    """Comptages de la première vidéo déjà analysée ("" si aucune)."""
    for v in list_videos():
        if counts_csv_for(v).exists():
            return str(counts_csv_for(v))
    return ""


@st.cache_data(show_spinner=False)
def _first_frame(path: str, mtime: float, zones_mtime: float):
    import cv2
    cap = cv2.VideoCapture(path)
    ok, frame = cap.read()
    info = {"w": int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), "h": int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)),
            "fps": cap.get(cv2.CAP_PROP_FPS), "frames": int(cap.get(cv2.CAP_PROP_FRAME_COUNT))}
    cap.release()
    if not ok:
        return None, info, False
    zones, found = load_or_default(Path(path), info["w"], info["h"])
    img = draw_zones(frame, zones.scaled(info["w"], info["h"]), 0.3)
    small = cv2.resize(img, (960, int(960 * info["h"] / info["w"])))
    return cv2.cvtColor(small, cv2.COLOR_BGR2RGB), info, found


def render_video_tab() -> None:
    ss = st.session_state
    videos = list_videos()
    if not videos:
        st.warning(f"Aucune vidéo dans `{VIDEOS_DIR}`. Copiez un fichier .mp4 d'un carrefour filmé du dessus dans ce dossier.")
        return
    names = [v.name for v in videos]
    default = names.index(ss.get("video_name")) if ss.get("video_name") in names else 0
    name = st.selectbox("Vidéo du carrefour (elle joue le rôle de la caméra)", names, index=default)
    ss["video_name"] = name
    video = VIDEOS_DIR / name
    zp = zones_path_for(video)
    rgb, info, found = _first_frame(str(video), video.stat().st_mtime, zp.stat().st_mtime if zp.exists() else 0)

    c1, c2 = st.columns([3, 2])
    with c1:
        if rgb is not None:
            st.image(rgb, caption="Zones de comptage : vert = axe A, orange = axe B, jaune = passage piétons",
                     use_container_width=True)
    with c2:
        dur = info["frames"] / info["fps"] if info["fps"] else 0
        st.markdown(f"**{info['w']}×{info['h']}**, {info['fps']:.0f} images/s, **{dur:.0f} s**")
        st.markdown(("🟢 Zones de comptage : " + zp.name) if found else "🟠 Zones par défaut (génériques)")
        yolo = yolo_available()
        det = st.radio("Détecteur", ["auto", "yolo", "mouvement"], horizontal=True,
                       format_func={"auto": "Automatique", "yolo": "🧠 YOLO", "mouvement": "Mouvement"}.get, index=0,
                       help="YOLO : IA qui voit voitures, bus, camions, piétons, même à l'arrêt. "
                            "Mouvement : OpenCV seul, ne voit que ce qui bouge.")
        if not yolo:
            st.caption("YOLO non installé ici : détecteur « mouvement » utilisé (`pip install ultralytics`).")
            if det == "yolo":
                det = "mouvement"
        with st.expander("✏️ Dessiner mes propres zones"):
            st.code(f"python scripts\\calibrer_zones.py videos\\{name}", language="bash")
        sens = st.select_slider("Sensibilité YOLO", ["normale", "élevée", "très élevée"], value="normale",
                                help="Vue de drone (de dessus) : YOLO voit moins bien les objets. Augmentez la "
                                     "sensibilité et cochez « petits objets » si l'analyse trouve 0 véhicule.")
        small = st.checkbox("Petits objets (vue de drone, plus lent)", value=False)
        fps = st.select_slider("Images analysées par seconde", [2, 5, 10, 15], value=10,
                               help="Plus = plus précis mais plus lent (YOLO sur processeur : ~10 suffit).")
        if st.button("🔍 Analyser la vidéo", type="primary", use_container_width=True):
            bar = st.progress(0.0, text="Analyse en cours…")
            try:
                an = VideoAnalyzer(video, detector=det, analysis_fps=fps, save_video=True, save_images=True,
                                   yolo_conf={"normale": 0.3, "élevée": 0.15, "très élevée": 0.07}[sens],
                                   yolo_imgsz=1280 if small else 960)
                summary = an.run(lambda p: bar.progress(p, text=f"Analyse en cours… {int(p * 100)} %"))
                bar.progress(1.0, text=f"Terminé en {summary['temps_calcul_s']} s ({summary['detecteur']})")
                st.cache_data.clear()
            except Exception as exc:
                st.error(f"Analyse impossible : {exc}")

    csv = counts_csv_for(video)
    if not csv.exists():
        st.info("Lancez l'analyse : elle produit les comptages utilisés par la simulation (source « Vidéo »).")
        return
    ss["video_csv"] = str(csv)
    out = output_dir_for(video)
    summary = json.loads((out / "resume.json").read_text(encoding="utf-8")) if (out / "resume.json").exists() else {}
    st.markdown(f"#### Ce que la caméra a vu — {summary.get('detecteur', '?')}")
    m = st.columns(4)
    m[0].metric("Véhicules axe A", summary.get("arrivees_A", "—"), f"{summary.get('debit_A_veh_h', 0)} véh/h",
                delta_color="off")
    m[1].metric("Véhicules axe B", summary.get("arrivees_B", "—"), f"{summary.get('debit_B_veh_h', 0)} véh/h",
                delta_color="off")
    m[2].metric("File max A / B", f"{summary.get('file_max_A', 0)} / {summary.get('file_max_B', 0)}")
    m[3].metric("Piétons max", summary.get("pietons_max", 0))
    df = pd.DataFrame(load_counts(csv)).set_index("t")
    st.caption("Véhicules à l'arrêt (files) et piétons, seconde par seconde")
    st.line_chart(df[["a_arret", "b_arret", "pietons"]].rename(
        columns={"a_arret": "file A", "b_arret": "file B", "pietons": "piétons"}), height=220)
    imgs = sorted((out / "images").glob("t*.jpg"))
    if imgs:
        i = st.slider("🎞️ Parcourir la vidéo annotée (seconde)", 0, len(imgs) - 1, min(len(imgs) - 1, len(imgs) // 3))
        st.image(str(imgs[i]), use_container_width=True)
    if (out / "annotee.mp4").exists():
        st.caption(f"Vidéo annotée complète : `{out / 'annotee.mp4'}` (à ouvrir avec VLC ou le lecteur Windows).")
    with st.expander("Mode « caméra en direct » (MQTT)"):
        st.markdown("Au lieu de rejouer les comptages, l'analyse tourne en même temps que la simulation et publie "
                    "chaque seconde sur `carrefour/video/comptage`. Dans un 2e terminal (Mosquitto lancé) :")
        st.code(f"python scripts\\analyser_video.py videos\\{name} --mqtt --temps-reel --boucle --afficher",
                language="bash")
        st.markdown("Puis, dans la barre latérale : source **Vidéo** + case **Comptages en direct (MQTT)**.")
