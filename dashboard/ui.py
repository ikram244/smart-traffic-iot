"""Habillage de l'interface : styles (CSS), en-tête et petites cartes réutilisables."""
from __future__ import annotations

import streamlit as st

CSS = """
<style>
/* largeur et marges */
.block-container { padding-top: 1.2rem; padding-bottom: 2rem; max-width: 1500px; }
/* en-tête */
.hero { background: linear-gradient(120deg, #13233a 0%, #1b2f4d 45%, #0f3b33 100%); border: 1px solid #263244;
        border-radius: 16px; padding: 16px 22px; margin-bottom: 14px; display: flex; align-items: center; gap: 18px; }
.hero h1 { font-size: 1.55rem; margin: 0; color: #f2f6fa; }
.hero p { margin: 2px 0 0 0; color: #9fb3c8; font-size: .92rem; }
.hero .logo { font-size: 2.3rem; }
.chain { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 8px; }
.chain span { background: rgba(79,163,255,.12); border: 1px solid rgba(79,163,255,.35); color: #cfe4ff;
              padding: 2px 10px; border-radius: 999px; font-size: .78rem; }
.chain i { color: #5d7085; font-style: normal; }
/* onglets en « pilules » */
.stTabs [data-baseweb="tab-list"] { gap: 6px; background: #121821; padding: 6px; border-radius: 12px; border: 1px solid #222c3a; }
.stTabs [data-baseweb="tab"] { height: 42px; border-radius: 9px; padding: 0 16px; background: transparent; }
.stTabs [data-baseweb="tab"] p { font-size: .95rem; font-weight: 600; }
.stTabs [aria-selected="true"] { background: #1f3550 !important; }
.stTabs [data-baseweb="tab-highlight"], .stTabs [data-baseweb="tab-border"] { display: none; }
/* boutons */
.stButton > button, .stDownloadButton > button { border-radius: 10px; font-weight: 600; border: 1px solid #2d3a4d;
        transition: transform .08s ease, box-shadow .15s ease; }
.stButton > button:hover, .stDownloadButton > button:hover { transform: translateY(-1px); box-shadow: 0 4px 14px rgba(79,163,255,.25); }
.stButton > button[kind="primary"] { background: linear-gradient(135deg, #2f80ed, #2bb3a3); border: none; }
/* cartes de mesures */
[data-testid="stMetric"] { background: #151b24; border: 1px solid #232e3d; border-radius: 12px; padding: 10px 14px; }
[data-testid="stMetricLabel"] p { color: #93a4b8; font-size: .82rem; }
[data-testid="stMetricValue"] { font-size: 1.45rem; }
/* barre latérale */
section[data-testid="stSidebar"] { background: #10151c; border-right: 1px solid #1f2834; }
section[data-testid="stSidebar"] h2, section[data-testid="stSidebar"] h3 { margin-bottom: .2rem; }
.side-title { font-size: .75rem; letter-spacing: .08em; text-transform: uppercase; color: #6f8399; margin: 14px 0 4px 0; }
/* encadrés « étape » */
.step { background: #141a22; border: 1px solid #222c3a; border-left: 4px solid #4fa3ff; border-radius: 10px;
        padding: 10px 14px; margin: 4px 0 12px 0; color: #c9d6e3; font-size: .92rem; }
.step b { color: #fff; }
.pill { display: inline-block; padding: 2px 10px; border-radius: 999px; font-size: .8rem; font-weight: 600; }
.pill.ok { background: rgba(46,204,113,.15); color: #2ecc71; border: 1px solid rgba(46,204,113,.4); }
.pill.ko { background: rgba(231,76,60,.15); color: #ff6b5b; border: 1px solid rgba(231,76,60,.4); }
.pill.off { background: rgba(149,165,166,.12); color: #aab4bd; border: 1px solid rgba(149,165,166,.35); }
</style>
"""


def apply_style() -> None:
    st.markdown(CSS, unsafe_allow_html=True)


def hero() -> None:
    chain = ["🎥 Caméra (vidéo)", "🧠 YOLO", "🗺️ OpenStreetMap", "🚗 SUMO", "🤖 Contrôleur / IA",
             "📡 MQTT · Mosquitto", "💡 ESP32", "📊 Node-RED"]
    links = " <i>→</i> ".join(f"<span>{c}</span>" for c in chain)
    st.markdown(f"""<div class="hero"><div class="logo">🚦</div><div>
      <h1>Smart Traffic — feu intelligent IoT</h1>
      <p>Une vidéo réelle devient un scénario, un jumeau numérique le rejoue, une IA décide les feux, l'ESP32 les allume.</p>
      <div class="chain">{links}</div></div></div>""", unsafe_allow_html=True)


def step(text: str) -> None:
    """Petit encadré qui dit à quoi sert l'onglet et quoi faire."""
    st.markdown(f'<div class="step">{text}</div>', unsafe_allow_html=True)


def pill(label: str, state: str) -> str:
    return f'<span class="pill {state}">{label}</span>'


def side_title(text: str) -> None:
    st.markdown(f'<div class="side-title">{text}</div>', unsafe_allow_html=True)
