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
from dashboard.traffic_view import render_lights, render_stats
from dashboard.ui import apply_style, hero, pill, side_title, step
from dashboard.ia_view import render_ia_panel
from controller.ai_controller import load_model
from dashboard.replay_view import render_replay_tab
from dashboard.video_view import default_counts_csv, render_video_tab
from simulation.runner import SimulationRunner
from simulation.traffic_generator import SCENARIOS

st.set_page_config(page_title="Smart Traffic — feu intelligent IoT", page_icon="🚦", layout="wide",
                   initial_sidebar_state="expanded")
ss = st.session_state
ss.setdefault("runner", None)
ss.setdefault("network", None)


def sidebar_config() -> AppConfig:
    cfg = AppConfig()
    with st.sidebar:
        st.markdown("## 🚦 Jumeau SUMO")
        st.caption("Réglages de l'onglet **▶️ Jumeau SUMO**. Les autres onglets n'en ont pas besoin.")
        side_title("Trafic")
        src = st.radio("Source du trafic", ["video", "simulee"], horizontal=True, label_visibility="collapsed",
                       format_func={"video": "🎥 Vidéo", "simulee": "🎲 Simulé"}.get,
                       index=0 if ss.get("video_csv") else 1,
                       help="Vidéo : les véhicules comptés dans la vidéo sont injectés dans SUMO. "
                            "Simulé : débits réglés à la main.")
        v = cfg.video
        v.enabled = src == "video"
        if v.enabled:
            v.counts_csv = ss.get("video_csv", "")
            st.caption(f"Comptages : `{Path(v.counts_csv).parent.name}`" if v.counts_csv
                       else "⚠️ Analysez d'abord une vidéo (onglet 🎥).")
        else:
            cfg.sim.scenario = st.selectbox("Scénario", list(SCENARIOS), index=0)
        side_title("Feux")
        has_ia = load_model() is not None
        kind = st.radio("Contrôleur", ["ai", "adaptive", "fixed"] if has_ia else ["adaptive", "fixed"],
                        label_visibility="collapsed",
                        format_func=lambda k: {"ai": "🧠 IA (apprise dans SUMO)", "adaptive": "🤖 Adaptatif (manuel)",
                                               "fixed": "⏱️ Temps fixe"}[k])
        if not has_ia:
            st.caption("🧠 IA : entraînez-la d'abord (onglet ▶️ 4, encadré « IA des feux »).")
        ss["controller_kind"] = kind
        side_title("Simulation")
        c1, c2 = st.columns(2)
        cfg.sim.duration = c1.number_input("Durée (s)", 60, 7200, 1800, 60)
        cfg.sim.speed = c2.selectbox("Vitesse", [0.5, 1.0, 2.0, 5.0, 10.0], index=1,
                                     format_func=lambda x: f"x{x:g}",
                                     help="1 = temps réel. Avec l'ESP32, gardez x1.")
        cfg.sim.gui = st.toggle("Fenêtre SUMO-GUI", value=False,
                                help="Ouvre SUMO avec les voitures ; cliquer ▶ dans SUMO pour démarrer.")
        osg = osg_available()
        cfg.sim.view_3d = st.toggle("Vue 3D dans SUMO", value=False, disabled=not (cfg.sim.gui and osg),
                                    help="Nécessite SUMO « extra » (docs/SUMO_3D.md).")
        side_title("Objets connectés")
        m, e = cfg.mqtt, cfg.esp32
        m.enabled = st.toggle("📡 Publier sur MQTT (Node-RED)", value=True, help="Mosquitto doit être lancé.")
        e.enabled = st.toggle("💡 Piloter l'ESP32", value=False)
        with st.expander("⚙️ Réglages avancés"):
            if v.enabled:
                v.live_mqtt = st.checkbox("Comptages caméra en direct (MQTT)", value=False)
                v.scale = st.number_input("Échelle du trafic vidéo", 0.1, 5.0, 1.0, 0.1)
                v.swap_axes = st.checkbox("Inverser axes A/B de la vidéo", value=False)
                v.camera_decides = st.checkbox("Décider avec les comptages caméra", value=False)
            else:
                cfg.sim.flow_a = st.number_input("Débit axe A (véh/h)", 0, 3000, 500, 50)
                cfg.sim.flow_b = st.number_input("Débit axe B (véh/h)", 0, 3000, 500, 50)
            cfg.sim.seed = st.number_input("Graine aléatoire", 0, 99999, 42)
            st.markdown("**Contrôleur adaptatif**")
            c = cfg.controller
            c.min_green = st.number_input("Vert minimum (s)", 3.0, 30.0, c.min_green, 1.0)
            c.max_green = st.number_input("Vert maximum (s)", 10.0, 120.0, c.max_green, 5.0)
            c.yellow = st.number_input("Jaune (s)", 2.0, 6.0, c.yellow, 0.5)
            c.all_red = st.number_input("Tout-rouge (s)", 1.0, 6.0, c.all_red, 0.5)
            c.switch_ratio = st.number_input("Ratio de bascule", 1.0, 5.0, c.switch_ratio, 0.1)
            c.ped_threshold = st.number_input("Piétons pour la phase piétons", 1, 30, c.ped_threshold, 1)
            c.ped_phase = st.number_input("Durée phase piétons (s)", 5.0, 60.0, c.ped_phase, 1.0)
            c.ped_cooldown = st.number_input("Délai entre phases piétons (s)", 10.0, 300.0, c.ped_cooldown, 5.0)
            st.markdown("**MQTT**")
            m.host = st.text_input("Broker", m.host)
            m.port = int(st.number_input("Port", 1, 65535, m.port))
            st.markdown("**ESP32**")
            e.transport = st.radio("Liaison", ["mqtt", "http"], horizontal=True,
                                   format_func={"mqtt": "MQTT", "http": "HTTP"}.get)
            e.base_url = st.text_input("URL de l'ESP32 (HTTP)", e.base_url)
            e.ttl_ms = st.number_input("Watchdog TTL (ms)", 500, 10000, e.ttl_ms, 500)
            e.swap_roads = st.checkbox("Inverser route1/route2", value=False)
        sumo = find_sumo_home()
        st.markdown(pill("SUMO prêt", "ok") if sumo else pill("SUMO introuvable", "ko"), unsafe_allow_html=True)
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
            from simulation.twin_export import STATE_FILE
            try:                      # la vue 3D peut lire le fichier (verrou Windows) : on ignore
                STATE_FILE.unlink(missing_ok=True)
            except OSError:
                pass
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
    st.progress(prog, text=f"Simulation {badge} — contrôleur : " + {"ai": "🧠 IA", "adaptive": "🤖 adaptatif", "fixed": "⏱️ temps fixe"}.get(snap["controller"], snap["controller"]))
    a, b = st.columns([2, 3])
    with a:
        render_lights(row, snap["topology"])
        if row:
            st.info(f"💬 {row['reason']}")
        r = ss.runner
        if r and snap["status"] in ("running", "paused"):
            u1, u2 = st.columns(2)
            if u1.button("🚨 Urgence", use_container_width=True, key="urg_on"):
                r.emergency(True)
            if u2.button("✅ Fin d'urgence", use_container_width=True, key="urg_off"):
                r.emergency(False)
        if ss.get("_esp32_enabled"):
            render_esp32(snap, True)
    with b:
        render_stats(snap)
    with st.expander("📜 Journal des décisions des feux"):
        render_decisions(snap)


def twin_view(cfg: AppConfig) -> None:
    """La 3D affiche le jumeau SUMO (carrefour OSM + véhicules en direct) ; la vidéo source est à côté."""
    import streamlit.components.v1 as components
    from config.settings import VIDEOS_DIR
    from dashboard.twin3d import build_twin_html
    video = None
    if cfg.video.enabled and cfg.video.counts_csv:
        stem = Path(cfg.video.counts_csv).parent.name.removesuffix("_analyse")
        video = next((p for p in VIDEOS_DIR.glob(stem + ".*") if p.suffix.lower() in (".mp4", ".webm", ".mov")), None)
    try:
        components.html(build_twin_html(ss.network, video), height=600, scrolling=False)
    except Exception as exc:
        st.warning(f"Vue 3D indisponible : {exc}")


def iot_panel(snap: dict) -> None:
    render_mqtt(snap)


def main() -> None:
    apply_style()
    hero()
    load_last_network()
    if "video_csv" not in ss:
        ss["video_csv"] = default_counts_csv()
    cfg = sidebar_config()
    ss["_esp32_enabled"] = cfg.esp32.enabled
    t_vid, t_3d, t_map, t_sim, t_iot = st.tabs(["🎥 1 · Analyse vidéo", "🎬 2 · Simulation 3D + IA",
                                                "🗺️ 3 · Carrefour OSM", "▶️ 4 · Jumeau SUMO", "📡 5 · IoT : MQTT & ESP32"])
    with t_vid:
        step("<b>Étape 1.</b> La vidéo joue le rôle de la caméra. YOLO y détecte et compte véhicules et piétons.")
        render_video_tab()
    with t_3d:
        step("<b>Étape 2 — démonstration hors ligne.</b> Le scénario filmé (trajectoires YOLO) est rejoué en 3D sur un "
             "carrefour type, avec les règles de circulation, à côté de la vraie vidéo. Le vrai jumeau, sur le "
             "carrefour OSM, est dans l'onglet ▶️ 4.")
        render_replay_tab()
    with t_map:
        step("<b>Étape 3.</b> Choisissez un vrai carrefour sur OpenStreetMap : il devient le réseau SUMO.")
        render_map_tab()
    with t_sim:
        step("<b>Étape 4 — le cœur du système.</b> La demande mesurée par la vidéo est rejouée dans SUMO sur le "
             "carrefour OSM. L'IA y apprend, puis commande les feux : ses décisions partent en MQTT vers l'ESP32 "
             "(LED) et Node-RED. Réglages dans la barre latérale.")
        rr = ss.runner
        render_ia_panel(cfg, ss.network, bool(rr and rr.status in ("running", "paused")))
        controls(cfg)
        if ss.network and ss.network["diag"]["ok"] and st.toggle(
                "🎬 Vue 3D du jumeau (véhicules SUMO en direct + vraie vidéo)", value=True, key="twin3d"):
            twin_view(cfg)
        live(sim_panel)
    with t_iot:
        step("<b>Étape 5.</b> Communication IoT : messages MQTT et qualité de service (QoS), état de l'ESP32. "
             "Tableau de bord Node-RED : <a href='http://127.0.0.1:1880/ui' target='_blank'>127.0.0.1:1880/ui</a> · "
             "nœuds : <a href='http://127.0.0.1:1880' target='_blank'>127.0.0.1:1880</a>")
        live(iot_panel)
        r = ss.runner
        with st.expander("💡 Tester les LED de la maquette (sans simulation)"):
            render_led_test(cfg.esp32.base_url, cfg.esp32.ttl_ms, cfg.esp32.timeout,
                            bool(r and r.status in ("running", "paused")))
        render_topics_help()


main()
