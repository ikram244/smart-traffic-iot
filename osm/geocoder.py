"""Recherche de lieu (Nominatim / OpenStreetMap)."""
from __future__ import annotations

import requests

USER_AGENT = "smart-traffic-two-directions/1.0 (projet étudiant ENSAJ)"


class GeocodingError(RuntimeError):
    pass


def search_place(query: str, limit: int = 5, timeout: float = 10.0) -> list[dict]:
    """Retourne [{name, lat, lon, bbox}] ; lève GeocodingError si le service est injoignable."""
    if not query.strip():
        return []
    try:
        r = requests.get(
            "https://nominatim.openstreetmap.org/search",
            params={"q": query, "format": "jsonv2", "limit": limit},
            headers={"User-Agent": USER_AGENT}, timeout=timeout,
        )
        r.raise_for_status()
    except requests.RequestException as exc:
        raise GeocodingError(f"Nominatim injoignable : {exc}") from exc
    out = []
    for it in r.json():
        bb = it.get("boundingbox")
        out.append({
            "name": it.get("display_name", query),
            "lat": float(it["lat"]), "lon": float(it["lon"]),
            "bbox": [float(x) for x in bb] if bb else None,   # [sud, nord, ouest, est]
        })
    return out
