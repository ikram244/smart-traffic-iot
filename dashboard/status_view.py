"""État de SUMO, du contrôleur et de l'ESP32."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from esp32.esp32_client import Esp32Client, Esp32Error

_ICON = {"green": "🟢", "yellow": "🟡", "red": "🔴", "amber": "🟡"}


def render_decisions(snap: dict) -> None:
    dec = snap["decisions"]
    if not dec:
        st.info("Aucune décision pour l'instant.")
        return
    df = pd.DataFrame(dec[::-1])
    df["A"] = df["sig_a"].map(_ICON)
    df["B"] = df["sig_b"].map(_ICON)
    st.dataframe(df[["t", "phase", "A", "B", "queue_a", "queue_b", "reason"]].rename(
        columns={"t": "t (s)", "phase": "phase", "queue_a": "file A", "queue_b": "file B", "reason": "justification"}),
        hide_index=True, use_container_width=True, height=300)


def render_esp32(snap: dict, enabled: bool) -> None:
    if not enabled:
        st.info("ESP32 désactivé (case à cocher dans la barre latérale).")
        return
    s = snap.get("esp32")
    if s is None:
        st.info("ESP32 activé : il sera connecté au démarrage de la simulation.")
        return
    c = st.columns(4)
    c[0].metric("Connexion", "🟢 OK" if s.connected else "🔴 perdue")
    c[1].metric("Mode remote", "oui" if s.in_remote_mode else "non")
    c[2].metric("Latence", f"{s.latency_ms} ms" if s.latency_ms is not None else "—")
    c[3].metric("Commandes envoyées", s.sent)
    cmd = " / ".join(_ICON[x] for x in s.commanded)
    rep = " / ".join(_ICON.get(x, "⚫") for x in s.reported) if s.reported else "—"
    sync = {True: "✅ synchronisé", False: "⚠️ écart", None: "—"}[s.in_sync]
    st.write(f"Commandé (A/B) : {cmd} — rapporté par l'ESP32 (route1/route2) : {rep} — {sync}")
    if s.last_error:
        st.warning(f"Dernière erreur : {s.last_error}")
    if s.firmware_status.get("error"):
        st.caption(f"Erreur firmware : {s.firmware_status['error']}")


LED_TEST_SEQUENCE = [("red", "red"), ("green", "red"), ("yellow", "red"), ("red", "red"),
                     ("red", "green"), ("red", "yellow"), ("red", "red")]


def render_led_test(base_url: str, ttl_ms: int, timeout: float, sim_active: bool) -> None:
    """Teste chaque état des LED (rouge/jaune/vert, route 1 puis route 2) sans simulation."""
    import time
    st.caption("Test manuel des LED : route 1 puis route 2 — rouge, vert, jaune. À lancer simulation arrêtée.")
    if st.button("💡 Tester les LED de la maquette", disabled=sim_active):
        cli = Esp32Client(base_url, timeout)
        bar = st.progress(0.0)
        try:
            cli.set_mode("remote")
            for i, (a, b) in enumerate(LED_TEST_SEQUENCE):
                cli.set_signal(a, b, ttl_ms)
                st.write(f"{i + 1}. route1={_ICON[a]} route2={_ICON[b]}")
                bar.progress((i + 1) / len(LED_TEST_SEQUENCE))
                time.sleep(1.5)
            st.success("Séquence terminée. Vérifiez visuellement que chaque LED s'est allumée comme indiqué.")
        except Esp32Error as exc:
            st.error(f"ESP32 : {exc}")
