"""Smart Traffic — feu intelligent IoT : vidéo (caméra) + OpenStreetMap + SUMO/TraCI + contrôleur adaptatif
+ MQTT/Mosquitto (QoS) + ESP32 + Node-RED.

Lancer :  streamlit run app.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import streamlit as st

from config.settings import NETWORKS_DIR, AppConfig, find_sumo_home, osg_available
from dashboard.iot_view import render_mqtt, render_topics_help
from dashboard.map_view import load_last_network, render_map_tab
from dashboard.status_view import render_decisions, render_esp32, render_led_test
from dashboard.traffic_view import render_lights, render_stats, render_video_stats
from dashboard.video_view import default_counts_csv, render_video_tab
from simulation.runner import SimulationRunner
from simulation.traffic_generator import SCENARIOS

st.set_page_config(page_title="Smart Traffic — Digital Twin", page_icon="🚦", layout="wide")
ss = st.session_state
ss.setdefault("runner", None)
ss.setdefault("network", None)


def sidebar_config() -> AppConfig:
    cfg = AppConfig()
    with st.sidebar:
        st.header("⚙️ Paramètres")
        st.caption("Maquette pédagogique — ne commande pas de vrais feux.")
        src = st.radio("Source du trafic", ["video", "simulee"], horizontal=True,
                       format_func={"video": "🎥 Vidéo (caméra)", "simulee": "🎲 Flux simulés"}.get,
                       index=0 if ss.get("video_csv") else 1,
                       help="Vidéo : les véhicules comptés dans la vidéo sont injectés dans SUMO. "
                            "Flux simulés : débits réglés à la main.")
        v = cfg.video
        v.enabled = src == "video"
        with st.expander("Simulation", expanded=True):
            if v.enabled:
                v.counts_csv = ss.get("video_csv", "")
                st.caption(f"Comptages : `{Path(v.counts_csv).parent.name}`" if v.counts_csv
                           else "⚠️ Analysez d'abord une vidéo (onglet 🎥 Vidéo).")
                v.live_mqtt = st.checkbox("Comptages en direct (MQTT)", value=False,
                                          help="Utilise les comptages publiés par scripts/analyser_video.py --mqtt "
                                               "au lieu de rejouer le fichier.")
                v.scale = st.number_input("Facteur d'échelle du trafic vidéo", 0.1, 5.0, 1.0, 0.1,
                                          help="Multiplie les arrivées (adapter la vidéo au carrefour choisi).")
                v.swap_axes = st.checkbox("Inverser axes A/B de la vidéo", value=False)
                v.camera_decides = st.checkbox("Décider avec les comptages caméra", value=False,
                                               help="Sinon le contrôleur décide avec les files mesurées dans le jumeau "
                                                    "SUMO (où l'effet des feux est visible).")
            else:
                cfg.sim.scenario = st.selectbox("Scénario de trafic", list(SCENARIOS), index=0)
                cfg.sim.flow_a = st.number_input("Débit axe A (véh/h)", 0, 3000, 500, 50)
                cfg.sim.flow_b = st.number_input("Débit axe B (véh/h)", 0, 3000, 500, 50)
            cfg.sim.duration = st.number_input("Durée (s simulées)", 60, 7200, 1800, 60)
            cfg.sim.speed = st.select_slider("Vitesse", [0.5, 1.0, 2.0, 5.0, 10.0], value=1.0,
                                             help="1 = temps réel. Avec l'ESP32, gardez 1 (les LED suivent le temps réel).")
            cfg.sim.seed = st.number_input("Graine aléatoire", 0, 99999, 42)
            cfg.sim.gui = st.checkbox("Afficher dans SUMO-GUI", value=False,
                                      help="Ouvre la fenêtre SUMO avec les voitures ; les feux y sont pilotés par le contrôleur Python.")
            osg = osg_available()
            cfg.sim.view_3d = st.checkbox("Vue 3D dans SUMO-GUI", value=False, disabled=not (cfg.sim.gui and osg),
                                          help="Vue 3D OpenSceneGraph de SUMO (expérimentale). Nécessite la version "
                                               "« extra » de SUMO : voir docs/SUMO_3D.md.")
            if cfg.sim.gui and not osg:
                st.caption("3D indisponible : installez SUMO « extra » (docs/SUMO_3D.md).")
        kind = st.radio("Contrôleur", ["adaptive", "fixed"], format_func=lambda k: {"adaptive": "Adaptatif", "fixed": "Temps fixe (référence)"}[k])
        ss["controller_kind"] = kind
        with st.expander("Contrôleur adaptatif"):
            c = cfg.controller
            c.min_green = st.number_input("Vert minimum (s)", 3.0, 30.0, c.min_green, 1.0)
            c.max_green = st.number_input("Vert maximum (s)", 10.0, 120.0, c.max_green, 5.0)
            c.yellow = st.number_input("Jaune (s)", 2.0, 6.0, c.yellow, 0.5)
            c.all_red = st.number_input("Tout-rouge de dégagement (s)", 1.0, 6.0, c.all_red, 0.5)
            c.switch_ratio = st.number_input("Ratio de bascule", 1.0, 5.0, c.switch_ratio, 0.1)
            c.ped_threshold = st.number_input("Piétons qui déclenchent la phase piétons", 1, 30, c.ped_threshold, 1)
            c.ped_phase = st.number_input("Durée de la phase piétons (s)", 5.0, 60.0, c.ped_phase, 1.0)
            c.ped_cooldown = st.number_input("Délai minimal entre deux phases piétons (s)", 10.0, 300.0,
                                             c.ped_cooldown, 5.0)
        with st.expander("MQTT / Mosquitto", expanded=True):
            m = cfg.mqtt
            m.enabled = st.checkbox("Publier sur MQTT (Node-RED, QoS)", value=True,
                                    help="Nécessite Mosquitto lancé (4_lancer_mosquitto.bat).")
            m.host = st.text_input("Adresse du broker", m.host)
            m.port = int(st.number_input("Port", 1, 65535, m.port))
        with st.expander("ESP32 (maquette LED)", expanded=True):
            e = cfg.esp32
            e.enabled = st.checkbox("Envoyer les décisions à l'ESP32", value=False)
            e.transport = st.radio("Liaison", ["mqtt", "http"], horizontal=True,
                                   format_func={"mqtt": "MQTT (broker)", "http": "HTTP (direct)"}.get,
                                   help="MQTT : l'ESP32 s'abonne à carrefour/feux/commande. HTTP : appels directs.")
            e.base_url = st.text_input("URL de l'ESP32 (HTTP)", e.base_url, help="Affichée sur le moniteur série au démarrage, ex. http://192.168.1.50")
            e.ttl_ms = st.number_input("Watchdog TTL (ms)", 500, 10000, e.ttl_ms, 500,
                                       help="Sans commande pendant ce délai, l'ESP32 passe seul en tout-rouge.")
            e.swap_roads = st.checkbox("Inverser route1/route2", value=False,
                                       help="Si la route 1 de la maquette correspond à l'axe B.")
        sumo = find_sumo_home()
        st.caption(f"SUMO_HOME : `{sumo}`" if sumo else "⚠️ SUMO introuvable (pip install eclipse-sumo)")
    return cfg


def controls(cfg: AppConfig) -> None:
    r: SimulationRunner | None = ss.runner
    status = r.status if r else "idle"
    net = ss.network
    c = st.columns([1, 1, 1, 1, 3])
    can_start = bool(net and net["diag"]["ok"]) and status not in ("running", "paused")
    if c[0].button("▶️ Démarrer", type="primary", disabled=not can_start, use_container_width=True):
        if r:
            r.stop()
        workdir = NETWORKS_DIR / "runs" / "current"
        try:
            records = None
            if cfg.video.enabled and not cfg.video.live_mqtt:
                if not cfg.video.counts_csv or not Path(cfg.video.counts_csv).exists():
                    raise ValueError("aucun comptage vidéo : onglet 🎥 Vidéo → « Analyser la vidéo »")
                from vision.video_analyzer import load_counts
                records = load_counts(Path(cfg.video.counts_csv))
            ss.runner = SimulationRunner(Path(net["net_file"]), net["tls_id"], cfg, workdir, ss["controller_kind"],
                                         video_records=records)
            ss.runner.start()
        except Exception as exc:
            ss["start_error"] = f"Impossible de démarrer : {exc}"
        st.rerun()
    if c[1].button("⏸️ Pause", disabled=status != "running", use_container_width=True):
        r.pause(); st.rerun()
    if c[2].button("⏯️ Reprendre", disabled=status != "paused", use_container_width=True):
        r.resume(); st.rerun()
    if c[3].button("⏹️ Arrêter", disabled=status not in ("running", "paused"), use_container_width=True):
        r.stop(); st.rerun()
    if ss.get("start_error"):
        st.error(ss.pop("start_error"))
    if not net:
        c[4].warning("Aucun carrefour prêt : onglet « Carte & réseau » → clic sur la carte → « Télécharger OSM + convertir pour SUMO ».")


def live(render, every: float = 1.0):
    """Exécute `render(snap)` dans un fragment rafraîchi chaque seconde tant que la simulation tourne."""
    r: SimulationRunner | None = ss.runner
    active = bool(r and r.status in ("running", "paused"))

    def body():
        rr: SimulationRunner | None = ss.runner
        if rr is None:
            st.info("Aucune simulation lancée.")
            return
        snap = rr.snapshot()
        if snap["status"] == "error":
            st.error(f"Erreur de simulation : {snap['error']}")
        render(snap)
        if active and snap["status"] in ("finished", "error", "stopped"):
            st.rerun()     # sort du mode rafraîchissement automatique

    st.fragment(run_every=every if active else None)(body)()


def sim_panel(snap: dict) -> None:
    badge = {"running": "🟢 en cours", "paused": "🟡 en pause", "finished": "🏁 terminée", "stopped": "⏹️ arrêtée",
             "error": "🔴 erreur", "idle": "—"}[snap["status"]]
    row = snap["row"]
    prog = min(row["t"] / snap["duration"], 1.0) if row else 0.0
    st.progress(prog, text=f"Simulation {badge} — contrôleur : {snap['controller']}")
    a, b = st.columns([1, 2])
    with a:
        st.markdown("**Feux (décision unique du contrôleur)**")
        render_lights(row, snap["topology"])
        if row:
            st.info(f"💬 {row['reason']}")
            if row.get("source") == "video":
                st.caption(f"🎥 Caméra : A {row['cam_a']} présents ({row['cam_file_a']} à l'arrêt) — "
                           f"B {row['cam_b']} ({row['cam_file_b']}) — piétons {row['pietons']} — "
                           f"injectés dans SUMO : A {row['inj_a']}, B {row['inj_b']}")
        r = ss.runner
        if r and snap["status"] in ("running", "paused"):
            u1, u2 = st.columns(2)
            if u1.button("🚨 Urgence (tout rouge)", use_container_width=True, key="urg_on"):
                r.emergency(True)
            if u2.button("✅ Fin d'urgence", use_container_width=True, key="urg_off"):
                r.emergency(False)
    with b:
        st.markdown("**ESP32**")
        render_esp32(snap, ss.get("_esp32_enabled", False))


def stats_panel(snap: dict) -> None:
    render_stats(snap)
    render_video_stats(snap)


def iot_panel(snap: dict) -> None:
    render_mqtt(snap)


def decisions_panel(snap: dict) -> None:
    st.markdown("**Journal des changements de phase**")
    render_decisions(snap)


def main() -> None:
    st.title("🚦 Smart Traffic — Jumeau numérique")
    st.caption("Vidéo (caméra) + OpenStreetMap → SUMO → contrôleur adaptatif → MQTT (Mosquitto) → ESP32 + Node-RED")
    load_last_network()
    if "video_csv" not in ss:
        ss["video_csv"] = default_counts_csv()
    cfg = sidebar_config()
    ss["_esp32_enabled"] = cfg.esp32.enabled
    tab_v, tab1, tab2, tab3, tab4, tab5 = st.tabs(["🎥 Vidéo", "🗺️ Carte & réseau", "▶️ Simulation", "📊 Statistiques",
                                                  "🔌 Décisions & ESP32", "📡 MQTT & QoS"])
    with tab_v:
        render_video_tab()
    with tab1:
        render_map_tab()
    with tab2:
        controls(cfg)
        live(sim_panel)
    with tab3:
        live(stats_panel)
    with tab4:
        live(decisions_panel)
        st.divider()
        st.markdown("**Test des LED**")
        r = ss.runner
        render_led_test(cfg.esp32.base_url, cfg.esp32.ttl_ms, cfg.esp32.timeout,
                        bool(r and r.status in ("running", "paused")))
    with tab5:
        live(iot_panel)
        render_topics_help()


main()
