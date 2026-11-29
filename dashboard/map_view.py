"""Onglet 1 : recherche d'un lieu, sélection d'une zone, téléchargement OSM, conversion SUMO,
choix du carrefour parmi les candidats (hors rond-points par défaut). Le choix est mémorisé sur disque."""
from __future__ import annotations

import json
import re
from dataclasses import asdict
from pathlib import Path

import streamlit as st
from streamlit_folium import st_folium

from config.settings import NETWORKS_DIR
from osm.geocoder import GeocodingError, search_place
from osm.map_interface import build_selection_map
from osm.network_converter import (ConversionError, candidate_junctions, convert_osm,
                                   ensure_traffic_light, validate_network)
from osm.network_downloader import DownloadError, download_osm

FIXTURE_DIR = NETWORKS_DIR / "fixture_cross"
DEFAULT_CENTER = (33.5731, -7.5898)   # Casablanca
LAST_FILE = NETWORKS_DIR / "last_network.json"


def _slug(lat: float, lon: float, r: int) -> str:
    return re.sub(r"[^0-9a-z_]+", "_", f"osm_{lat:.5f}_{lon:.5f}_r{r}".replace("-", "m").replace(".", "p"))


def _save_last() -> None:
    ss = st.session_state
    try:
        LAST_FILE.write_text(json.dumps({"network": ss.get("network"), "base": ss.get("base"),
                                         "center": ss.get("center")}, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass


def load_last_network() -> None:
    """Restaure le dernier carrefour choisi (survit à un rechargement de la page)."""
    ss = st.session_state
    if ss.get("network") or not LAST_FILE.exists():
        return
    try:
        d = json.loads(LAST_FILE.read_text(encoding="utf-8"))
        if d.get("network") and Path(d["network"]["net_file"]).exists():
            ss.network, ss.base = d["network"], d.get("base")
            if d.get("center"):
                ss.center = tuple(d["center"])
    except (OSError, ValueError, KeyError):
        pass


def _apply_junction(base: dict, cand: dict) -> dict:
    net_tls = ensure_traffic_light(Path(base["net_file"]), cand["id"])
    diag = validate_network(net_tls, cand["id"])
    return {"net_file": str(net_tls), "tls_id": cand["id"], "lat": cand["lat"], "lon": cand["lon"],
            "distance_m": round(cand["distance_m"], 1), "diag": diag, "osm_file": base["osm_file"]}


def _prepare(osm_file: Path, lat: float, lon: float) -> tuple[dict, dict]:
    net = convert_osm(osm_file)
    cands = [asdict(c) for c in candidate_junctions(net, lat, lon)]
    if not cands:
        raise ConversionError("Aucun carrefour (>= 3 routes entrantes) trouvé près de ce point.")
    base = {"net_file": str(net), "osm_file": str(osm_file), "candidates": cands}
    return base, _apply_junction(base, cands[0])


def _label(c: dict) -> str:
    kind = "⚠️ rond-point" if c["in_roundabout"] else ("feu existant" if c["type"] == "traffic_light" else "carrefour")
    return f"{c['id']} — {c['n_incoming']} approches — à {c['distance_m']:.0f} m — {kind}"


def render_map_tab() -> None:
    st.subheader("1. Choisir la zone (OpenStreetMap)")
    ss = st.session_state
    ss.setdefault("center", DEFAULT_CENTER)
    ss.setdefault("network", None)
    ss.setdefault("base", None)
    load_last_network()

    c1, c2 = st.columns([3, 1])
    query = c1.text_input("Rechercher une ville / un lieu", placeholder="ex. El Jadida, Avenue Varennes")
    if c2.button("Rechercher", use_container_width=True) and query:
        try:
            res = search_place(query)
            if res:
                ss.center = (res[0]["lat"], res[0]["lon"])
                st.success(res[0]["name"])
            else:
                st.warning("Aucun résultat.")
        except GeocodingError as exc:
            st.error(str(exc))

    radius = st.slider("Rayon de la zone téléchargée (m)", 100, 800, 250, 50,
                       help="Petite zone = une intersection et ses accès. Au-delà de 800 m, la simulation devient inutilement lourde.")
    net = ss.network
    junction = (net["lat"], net["lon"], net["tls_id"]) if net else None
    cands = (ss.base or {}).get("candidates")
    fmap = build_selection_map(ss.center, radius, junction=junction, candidates=cands)
    out = st_folium(fmap, height=430, use_container_width=True, key="selmap", returned_objects=["last_clicked"])
    if out and out.get("last_clicked"):
        new = (out["last_clicked"]["lat"], out["last_clicked"]["lng"])
        if new != ss.center:
            ss.center = new
            st.rerun()
    st.caption(f"Point choisi : {ss.center[0]:.5f}, {ss.center[1]:.5f} — cliquez sur la carte pour le déplacer. "
               "Rouge = point choisi, vert = carrefour retenu, orange = autres candidats, gris = rond-point.")

    b1, b2 = st.columns(2)
    err_msg = None
    if b1.button("⬇️ Télécharger OSM + convertir pour SUMO", type="primary", use_container_width=True):
        lat, lon = ss.center
        d = NETWORKS_DIR / _slug(lat, lon, radius)
        with st.status("Préparation du réseau...", expanded=True) as status:
            try:
                st.write("Téléchargement Overpass…")
                osm = download_osm(lat, lon, radius, d / "map.osm")
                st.write("Conversion netconvert + recherche des carrefours…")
                ss.base, ss.network = _prepare(osm, lat, lon)
                _save_last()
                status.update(label="Réseau prêt", state="complete")
                st.rerun()
            except (DownloadError, ConversionError) as exc:
                status.update(label="Échec", state="error")
                err_msg = str(exc)
            except Exception as exc:          # toute autre erreur : on l'affiche au lieu de la cacher
                if exc.__class__.__name__ in ("RerunException", "StopException"):
                    raise
                status.update(label="Échec", state="error")
                err_msg = f"{exc.__class__.__name__}: {exc}"
    if err_msg:   # affiché HORS du cadre repliable pour rester visible
        st.error(err_msg)
        st.caption("Causes fréquentes : serveur Overpass occupé (réessaie dans 1 minute) ; "
                   "aucun carrefour à ≥ 3 routes dans la zone (augmente le rayon à 400 m ou clique sur une vraie intersection).")
    if b2.button("🧪 Utiliser le réseau de test (synthétique)", use_container_width=True,
                 help="Carrefour en croix SYNTHÉTIQUE, pas une donnée OSM réelle. Utile hors-ligne."):
        try:
            osm = FIXTURE_DIR / "map.osm"
            if not osm.exists():
                from scripts.make_fixture_osm import build  # type: ignore
                FIXTURE_DIR.mkdir(parents=True, exist_ok=True)
                osm.write_text(build(), encoding="utf-8")
            ss.center = DEFAULT_CENTER
            ss.base, ss.network = _prepare(osm, *DEFAULT_CENTER)
            _save_last()
            st.rerun()
        except ConversionError as exc:
            st.error(str(exc))

    if ss.base and ss.base.get("candidates"):
        cs = ss.base["candidates"]
        idx = next((i for i, c in enumerate(cs) if net and c["id"] == net["tls_id"]), 0)
        pick = st.selectbox("Carrefour à simuler (candidats proches du point choisi)", range(len(cs)),
                            index=idx, format_func=lambda i: _label(cs[i]))
        if (not net or cs[pick]["id"] != net["tls_id"]) and st.button("✅ Utiliser ce carrefour"):
            try:
                ss.network = _apply_junction(ss.base, cs[pick])
                _save_last()
                st.rerun()
            except ConversionError as exc:
                st.error(str(exc))

    if net:
        d = net["diag"]
        (st.success if d["ok"] else st.error)(
            f"Carrefour SUMO `{net['tls_id']}` à {net['distance_m']} m du point choisi — "
            f"{len(d.get('incoming', []))} approches, {len(d.get('outgoing', []))} sorties, "
            f"{d.get('n_edges', '?')} arêtes. " + ("Réseau exploitable." if d["ok"] else " ; ".join(d["problems"])))
        for w in d.get("warnings", []):
            st.warning(w + ". Choisis un autre candidat dans la liste ci-dessus.")
        st.caption(f"Fichier : `{net['net_file']}`")
    else:
        st.info("Aucun carrefour prêt : clique sur la carte, puis sur « Télécharger OSM + convertir pour SUMO ».")
