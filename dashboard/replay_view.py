"""Onglet « Rejouer en 3D » : rejouer FIDÈLEMENT la vidéo (chaque véhicule et piéton, son type, sa trajectoire)."""
from __future__ import annotations

import json

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

from config.settings import VIDEOS_DIR
from dashboard.replay3d import build_html, write_html
from dashboard.video_view import list_videos
from vision.trajectories import calib_path_for, extract_trajectories
from vision.video_analyzer import output_dir_for

TYPE_FR = {"voiture": "Voitures", "taxi": "Taxis", "bus": "Bus", "camion": "Camions", "moto": "Motos",
           "velo": "Vélos", "pieton": "Piétons"}


def render_replay_tab() -> None:
    videos = list_videos()
    if not videos:
        st.warning(f"Aucune vidéo dans `{VIDEOS_DIR}`.")
        return
    names = [v.name for v in videos]
    ss = st.session_state
    default = names.index(ss.get("video_name")) if ss.get("video_name") in names else 0
    c1, c2 = st.columns([3, 2])
    name = c1.selectbox("Vidéo à rejouer en 3D", names, index=default, key="replay_video")
    video = VIDEOS_DIR / name
    out = output_dir_for(video)
    c2.write("")
    if c2.button("🎯 Extraire les trajectoires (YOLO)", type="primary", use_container_width=True):
        bar = st.progress(0.0, text="Suivi des objets image par image…")
        try:
            extract_trajectories(video, progress=lambda p: bar.progress(p, text=f"Suivi… {int(p * 100)} %"))
            write_html(video)
            bar.empty()
        except Exception as exc:
            st.error(f"Extraction impossible : {exc}")
    if not (out / "trajectoires.json").exists():
        st.info("Cliquez sur « Extraire les trajectoires » (de quelques secondes à quelques minutes).")
        return

    # 1) la scène 3D, en grand
    html = build_html(video)
    components.html(html, height=720, scrolling=False)

    # 2) les détails, repliés
    traj = json.loads((out / "trajectoires.json").read_text(encoding="utf-8"))
    r = traj["resume"]
    with st.expander("📋 Scénario extrait de la vidéo", expanded=False):
        m = st.columns(4)
        for i, (k, v) in enumerate(sorted(r["par_type"].items(), key=lambda kv: -kv[1])):
            m[i % 4].metric(TYPE_FR.get(k, k), v)
        st.write(f"**{r.get('arretes', 0)}** immobiles (garés ou en attente) · "
                 f"**{r.get('partiels', 0)}** vus sur une seule branche (trajet partiel)")
        if r.get("mouvements"):
            st.dataframe(pd.DataFrame([{"traversée (origine → destination)": k, "véhicules": v}
                                       for k, v in r["mouvements"].items()]), hide_index=True,
                         use_container_width=True)
        st.caption(f"Détecteur : {traj['detecteur']} — durée {traj['duree_s']} s — "
                   + ("calibrage du sol : " + calib_path_for(video).name if calib_path_for(video).exists()
                      else "pas de calibrage : positions approximatives"))
        if not (out / "comptages.csv").exists():
            st.caption("Pour afficher les décisions des feux : analysez aussi la vidéo dans l'onglet 🎥 Vidéo.")
    path = write_html(video)
    c1, c2 = st.columns([3, 2])
    c1.caption(f"Plein écran : ouvrez `{path}` dans Chrome (fonctionne sans internet).")
    c2.download_button("⬇️ Télécharger la scène 3D", html, file_name=f"{video.stem}_3d.html", mime="text/html",
                       use_container_width=True)
    st.caption("Autre mode : appliquer le trafic de la vidéo à un carrefour OpenStreetMap → onglets "
               "🗺️ Carte & réseau puis ▶️ Simulation.")
