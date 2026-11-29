"""Construction de la carte Folium (OpenStreetMap) pour choisir le carrefour."""
from __future__ import annotations

import folium

from osm.network_downloader import bbox_around


def build_selection_map(center: tuple[float, float], radius_m: float, zoom: int = 16,
                        junction: tuple[float, float, str] | None = None,
                        candidates: list[dict] | None = None) -> folium.Map:
    """Carte OSM centrée sur le point choisi, avec la zone téléchargée (carré) et la jonction retenue."""
    m = folium.Map(location=list(center), zoom_start=zoom, tiles="OpenStreetMap", control_scale=True)
    s, w, n, e = bbox_around(center[0], center[1], radius_m)
    folium.Rectangle([[s, w], [n, e]], color="#d9534f", weight=2, fill=True, fill_opacity=0.06,
                     tooltip=f"Zone téléchargée (~{int(radius_m * 2)} m de côté)").add_to(m)
    folium.Marker(list(center), tooltip="Point choisi (cliquez pour déplacer)",
                  icon=folium.Icon(color="red", icon="crosshairs", prefix="fa")).add_to(m)
    for c in candidates or []:
        folium.CircleMarker([c["lat"], c["lon"]], radius=6, color="#f0ad4e" if not c["in_roundabout"] else "#888",
                            fill=True, fill_opacity=0.8,
                            tooltip=f"candidat {c['id']} — {c['n_incoming']} approches" + (" (rond-point)" if c["in_roundabout"] else "")).add_to(m)
    if junction:
        lat, lon, jid = junction
        folium.CircleMarker([lat, lon], radius=9, color="#2e7d32", fill=True, fill_opacity=0.9,
                            tooltip=f"Carrefour à feux retenu (SUMO id {jid})").add_to(m)
    return m
