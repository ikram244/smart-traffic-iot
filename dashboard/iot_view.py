"""Onglet MQTT & QoS : état du broker, qualité de service par sujet, commandes reçues de Node-RED."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from iot import topics as T

_ROLE = {
    T.VIDEO_COUNTS: "analyse vidéo → contrôleur, Node-RED",
    T.LIGHTS_STATE: "contrôleur → Node-RED",
    T.LIGHTS_COMMAND: "contrôleur → ESP32",
    T.ESP32_ACK: "ESP32 → contrôleur",
    T.ESP32_STATE: "ESP32 → tous",
    T.ESP32_ONLINE: "ESP32 (testament) → tous",
    T.STATS: "contrôleur → Node-RED",
    T.QOS: "moniteur QoS → Node-RED",
    T.COMMANDS: "Node-RED → contrôleur",
}


def render_mqtt(snap: dict) -> None:
    m = snap.get("mqtt")
    if not m:
        if snap.get("mqtt_error"):
            st.error(f"MQTT : {snap['mqtt_error']}")
        st.info("MQTT désactivé pour cette simulation (barre latérale → « MQTT / Mosquitto »).")
        return
    c = st.columns(5)
    c[0].metric("Broker", "🟢 connecté" if m["connecte"] else "🔴 déconnecté", m["broker"], delta_color="off")
    c[1].metric("Messages publiés", m["envoyes"])
    q = m["qos"]
    c[2].metric("Acquittement broker (QoS 1)", f"{q['puback_moy_ms']} ms" if q["puback_moy_ms"] is not None else "—",
                help="Temps entre l'envoi d'un message QoS 1 et son PUBACK par Mosquitto (moyenne).")
    c[3].metric("Aller-retour ESP32", f"{q['rtt_esp32_moy_ms']} ms" if q["rtt_esp32_moy_ms"] is not None else "—",
                help="Ordre publié → reçu par l'ESP32 → accusé reçu par le contrôleur (ESP32 en MQTT).")
    c[4].metric("RTT ESP32 (95 %)", f"{q['rtt_esp32_p95_ms']} ms" if q["rtt_esp32_p95_ms"] is not None else "—")
    if m.get("erreur"):
        st.warning(m["erreur"])
    rows = []
    for topic, s in sorted(q["sujets"].items()):
        rows.append({"sujet": topic, "rôle": _ROLE.get(topic, ""), "QoS": s["qos"], "reçus": s["recus"],
                     "perdus": s["perdus"], "doublons": s["doublons"], "perte %": s["perte_pct"],
                     "latence moy (ms)": s["latence_moy_ms"], "latence 95 % (ms)": s["latence_p95_ms"],
                     "débit (msg/s)": s["debit_msg_s"]})
    if rows:
        st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True)
        st.caption("Latence = réception − heure d'envoi inscrite dans le message ; pertes = trous dans les numéros "
                   "de séquence ; débit sur les 10 dernières secondes.")
    ev = snap.get("remote_events") or []
    if ev:
        st.markdown("**Commandes reçues (Node-RED / interface)**")
        st.dataframe(pd.DataFrame(ev[::-1]), hide_index=True, use_container_width=True)


def render_topics_help() -> None:
    with st.expander("Les sujets MQTT du projet et leur niveau de QoS"):
        st.dataframe(pd.DataFrame([{"sujet": t, "rôle": r, "QoS": T.DEFAULT_QOS.get(t, 0)} for t, r in _ROLE.items()]),
                     hide_index=True, use_container_width=True)
        st.markdown("- **QoS 0** (au plus une fois) : mesures envoyées chaque seconde ; une perte est remplacée "
                    "par la suivante.\n- **QoS 1** (au moins une fois) : ordres de feux et commandes ; ils doivent "
                    "arriver, un doublon est sans danger (même ordre).\n- **QoS 2** (exactement une fois) : non "
                    "utilisé ici, plus lent (4 échanges) et inutile pour des ordres idempotents.")
