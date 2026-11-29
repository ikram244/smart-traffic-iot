"""Statistiques du trafic et visualisation des feux."""
from __future__ import annotations

import pandas as pd
import streamlit as st

_COL = {"green": "#2ecc71", "yellow": "#f1c40f", "red": "#e74c3c"}


def lights_html(name: str, sig: str, sub: str = "") -> str:
    def lamp(c, on):
        bg = _COL[c] if on else "#2c2c2c"
        return f'<div style="width:26px;height:26px;border-radius:50%;background:{bg};margin:4px auto;border:1px solid #111"></div>'
    return (f'<div style="display:inline-block;text-align:center;margin:0 18px"><b>{name}</b><br><small>{sub}</small>'
            f'<div style="background:#111;padding:6px 10px;border-radius:8px;margin-top:4px">'
            f'{lamp("red", sig == "red")}{lamp("yellow", sig == "yellow")}{lamp("green", sig == "green")}</div></div>')


def render_lights(row: dict | None, topo) -> None:
    if not row:
        st.info("Aucune donnée : lancez la simulation.")
        return
    la = topo.axis_label.get("A", "") if topo else ""
    lb = topo.axis_label.get("B", "") if topo else ""
    st.markdown(lights_html("Axe A", row["sig_a"], la) + lights_html("Axe B", row["sig_b"], lb), unsafe_allow_html=True)
    st.caption(f"Phase : **{row['phase']}** — état SUMO : `{row['sumo_state']}`")


def render_stats(snap: dict) -> None:
    row, hist = snap["row"], snap["history"]
    if not row:
        st.info("Aucune donnée : lancez la simulation.")
        return
    c = st.columns(6)
    c[0].metric("Temps simulé", f"{int(row['t'])} s")
    c[1].metric("Véhicules dans le réseau", row["in_network"])
    c[2].metric("Passés au carrefour", row["passed_junction"])
    c[3].metric("Terminés", row["arrived"])
    c[4].metric("Attente moy. (terminés)", f"{row['mean_wait_s']} s")
    c[5].metric("Vitesse moy. A / B", f"{row['speed_a']:.1f} / {row['speed_b']:.1f} m/s")
    df = pd.DataFrame(hist).set_index("t")
    g1, g2 = st.columns(2)
    g1.caption("Files d'attente (véhicules à l'arrêt)")
    g1.line_chart(df[["queue_a", "queue_b"]], height=220)
    g2.caption("Attente maximale du premier véhicule (s)")
    g2.line_chart(df[["wait_a", "wait_b"]], height=220)
    g3, g4 = st.columns(2)
    g3.caption("Véhicules présents sur les approches")
    g3.line_chart(df[["count_a", "count_b"]], height=200)
    g4.caption("Débit cumulé : passés au carrefour")
    g4.line_chart(df[["passed_junction", "arrived"]], height=200)


def render_video_stats(snap: dict) -> None:
    """Comparaison caméra (réel) / jumeau numérique SUMO, quand la source du trafic est la vidéo."""
    hist = snap["history"]
    if not hist or snap.get("source") != "video":
        return
    df = pd.DataFrame(hist).set_index("t")
    st.markdown("**🎥 Caméra (vidéo réelle) vs jumeau numérique (SUMO)**")
    g1, g2 = st.columns(2)
    g1.caption("Véhicules présents sur les approches : caméra (cam_) et SUMO (count_)")
    g1.line_chart(df[["cam_a", "count_a", "cam_b", "count_b"]], height=220)
    g2.caption("Véhicules injectés dans SUMO depuis la vidéo (cumul) et piétons vus")
    g2.line_chart(df[["inj_a", "inj_b", "pietons"]], height=220)
