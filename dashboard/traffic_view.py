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
    """L'essentiel : 4 chiffres et les files d'attente."""
    row, hist = snap["row"], snap["history"]
    if not row:
        st.info("Lancez la simulation pour voir les mesures.")
        return
    c = st.columns(4)
    c[0].metric("Temps simulé", f"{int(row['t'])} s")
    c[1].metric("Passés au carrefour", row["passed_junction"])
    c[2].metric("Attente moyenne", f"{row['mean_wait_s']} s")
    c[3].metric("File A / B", f"{row['queue_a']} / {row['queue_b']}")
    df = pd.DataFrame(hist).set_index("t")
    st.caption("Files d'attente (véhicules à l'arrêt) sur les axes A et B")
    st.area_chart(df[["queue_a", "queue_b"]].rename(columns={"queue_a": "axe A", "queue_b": "axe B"}), height=230)
