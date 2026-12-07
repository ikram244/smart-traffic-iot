"""Panneau « 🧠 IA » : entraîner l'IA des feux dans le jumeau SUMO et voir la comparaison."""
from __future__ import annotations

from pathlib import Path

import pandas as pd
import streamlit as st

from config.settings import AppConfig
from controller.ai_controller import load_model

LAB = {"fixed": "⏱️ Temps fixe", "adaptive": "🤖 Adaptatif (réglage manuel)", "ai": "🧠 IA (apprise)"}


@st.cache_data(show_spinner=False)
def _axes_problem(net_file: str, tls_id: str) -> str:
    """'' si le carrefour a bien deux axes qui se croisent (A et B), sinon la raison."""
    try:
        from simulation.traci_controller import build_topology
        build_topology(Path(net_file), tls_id)
        return ""
    except Exception as exc:
        return str(exc)


def render_ia_panel(cfg: AppConfig, net: dict | None, sim_active: bool) -> None:
    model = load_model()
    with st.expander("🧠 IA des feux : apprentissage dans le jumeau SUMO", expanded=model is None):
        st.markdown("L'IA apprend **sur ce carrefour OSM**, avec **la demande mesurée par la vidéo** : elle essaie "
                    "des dizaines de réglages dans SUMO et garde ceux qui réduisent le plus les files "
                    "(méthode de l'entropie croisée). Le modèle est ensuite utilisé par le contrôleur **🧠 IA**, "
                    "dont les décisions partent en MQTT vers l'ESP32 et Node-RED.")
        c1, c2, c3 = st.columns(3)
        it = c1.number_input("Itérations", 2, 15, 6)
        pop = c2.number_input("Réglages par itération", 3, 15, 8)
        dur = c3.number_input("Durée de chaque essai (s)", 120, 1800, 420, 60)
        n = it * pop + 6
        st.caption(f"≈ {n} simulations SUMO, environ {n * (dur / 60 + 3) / 60:.0f} min.")
        ready = bool(net and net["diag"]["ok"])
        if ready:
            problem = _axes_problem(net["net_file"], net["tls_id"])
            if problem:
                st.warning(f"⚠️ Ce carrefour ne convient pas : {problem}. Retournez à l'onglet 🗺️ 3 et choisissez un "
                           "carrefour **en croix (4 branches)**, de préférence un vrai feu tricolore (marqueur orange "
                           "« traffic_light »).")
                ready = False
        if st.button("🚀 Entraîner l'IA sur ce carrefour", type="primary", disabled=not ready or sim_active,
                     use_container_width=True):
            from simulation.ia_training import train
            from vision.video_analyzer import load_counts
            records = None
            if cfg.video.enabled and cfg.video.counts_csv and Path(cfg.video.counts_csv).exists():
                records = load_counts(Path(cfg.video.counts_csv))
            bar = st.progress(0.0, text="Démarrage de l'apprentissage…")
            try:
                c = AppConfig()
                c.video, c.controller, c.sim.flow_a, c.sim.flow_b = cfg.video, cfg.controller, cfg.sim.flow_a, cfg.sim.flow_b
                c.sim.scenario = cfg.sim.scenario
                c.video.enabled = records is not None
                model = train(Path(net["net_file"]), net["tls_id"], c, records, int(it), int(pop), duration=int(dur),
                              progress=lambda p, t: bar.progress(min(p, 1.0), text=t))
                bar.progress(1.0, text="Apprentissage terminé : modèle enregistré (models/ia_feux.json)")
            except Exception as exc:
                st.error(f"Apprentissage impossible : {exc}")
        if not ready:
            st.caption("Choisissez d'abord un carrefour (onglet 🗺️ 3).")
        if model:
            comp = model["comparaison"]
            st.markdown(f"**Dernier modèle** — {model['date']} — demande : {model['demande']} — "
                        f"{Path(model['reseau']).name}")
            rows = [{"contrôleur": LAB[k], "coût total ↓": comp[k]["cout"],
                     "file moyenne (véh.)": comp[k]["file_moy"],
                     "piétons en attente (moy.)": comp[k].get("pietons_attente", "—"),
                     "attente / véhicule (s)": comp[k]["attente_moy_s"], "véhicules passés": comp[k]["vehicules"]}
                    for k in ("fixed", "adaptive", "ai")]
            g1, g2 = st.columns([3, 2])
            g1.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True)
            f, a = comp["fixed"]["cout"], comp["ai"]["cout"]
            g1.caption("Coût total = véhicules arrêtés + 0,5 × piétons en attente (ce que l'IA minimise). "
                       "Mesuré sur des simulations différentes de l'apprentissage.")
            if model.get("note", "").startswith("aucune"):
                g1.warning("⚠️ " + model["note"] + ". Le carrefour est sans doute saturé : baissez « Échelle du trafic "
                           "vidéo » (Réglages avancés) puis ré-entraînez.")
            elif f:
                g1.success(f"L'IA réduit le coût total de **{(1 - a / f) * 100:.0f} %** par rapport au temps fixe.")
            if comp["fixed"]["file_moy"] > 25:
                g1.info("ℹ️ File moyenne > 25 véhicules même en temps fixe : le carrefour est saturé, aucun feu ne peut "
                        "beaucoup aider. Baissez l'échelle du trafic vidéo.")
            g2.caption("Courbe d'apprentissage (coût du meilleur réglage, plus bas = mieux)")
            g2.line_chart(pd.DataFrame({"coût": model["courbe_apprentissage"]}), height=170)
            with st.popover("Voir les réglages appris"):
                st.json(model["parametres"])
