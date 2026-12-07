
"""Téléchargement des routes OpenStreetMap (Overpass API) pour une petite zone."""
from __future__ import annotations

import math
import time
from pathlib import Path

import requests

# On privilégie Private Coffee, puisque son site est accessible.
OVERPASS_MIRRORS = [
    "https://overpass.private.coffee/api/interpreter",
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
]

USER_AGENT = "smart-traffic-two-directions/1.0 (projet étudiant ENSAJ)"
OSM_API = "https://api.openstreetmap.org/api/0.6/map"
MAX_RADIUS_M = 800
RETRIES_PER_SERVER = 1
REQUEST_TIMEOUT = 120


class DownloadError(RuntimeError):
    pass


def bbox_around(
    lat: float, lon: float, radius_m: float
) -> tuple[float, float, float, float]:
    """Retourne (sud, ouest, nord, est) autour du point."""
    radius_m = min(radius_m, MAX_RADIUS_M)
    dlat = radius_m / 111320.0
    dlon = radius_m / (111320.0 * math.cos(math.radians(lat)))
    return lat - dlat, lon - dlon, lat + dlat, lon + dlon


def build_query(bbox: tuple[float, float, float, float]) -> str:
    s, w, n, e = bbox

    # Routes carrossables uniquement.
    hw = (
        "motorway|trunk|primary|secondary|tertiary|unclassified|"
        "residential|living_street|service|motorway_link|trunk_link|"
        "primary_link|secondary_link|tertiary_link"
    )

    return (
        f'[out:xml][timeout:90];'
        f'(way["highway"~"^({hw})$"]'
        f'({s:.6f},{w:.6f},{n:.6f},{e:.6f});>;);'
        f'out meta;'
    )


def download_osm(
    lat: float,
    lon: float,
    radius_m: float,
    out_file: Path,
    timeout: float = REQUEST_TIMEOUT,
    mirrors: list[str] | None = None,
) -> Path:
    """Télécharge une zone OSM en essayant plusieurs serveurs et tentatives."""

    out_file = Path(out_file)
    out_file.parent.mkdir(parents=True, exist_ok=True)

    query = build_query(bbox_around(lat, lon, radius_m))
    errors = []

    servers = mirrors if mirrors is not None else OVERPASS_MIRRORS

    headers = {
        "User-Agent": USER_AGENT,
        "Accept": "application/xml",
    }

    for url in servers:
        for attempt in range(1, RETRIES_PER_SERVER + 1):
            try:
                print(
                    f"[Overpass] Serveur : {url} "
                    f"(tentative {attempt}/{RETRIES_PER_SERVER})"
                )

                response = requests.post(
                    url,
                    data={"data": query},
                    headers=headers,
                    timeout=timeout,
                )

                response.raise_for_status()
                content = response.content

                # Vérifie que la réponse contient bien un réseau OSM.
                if b"<osm" not in content or b"<way" not in content:
                    raise DownloadError(
                        "Réponse reçue, mais aucune route OSM exploitable."
                    )

                # Écriture uniquement après validation.
                out_file.write_bytes(content)

                print(f"[Overpass] Téléchargement réussi : {out_file}")
                return out_file

            except (requests.RequestException, DownloadError) as exc:
                message = f"{url} (tentative {attempt}) : {exc}"
                errors.append(message)
                print(f"[Overpass] Échec : {message}")

                if attempt < RETRIES_PER_SERVER:
                    time.sleep(3 * attempt)

    # Secours : API officielle d'OpenStreetMap (indépendante des serveurs Overpass, souvent surchargés).
    # Elle renvoie toute la zone (bâtiments compris) ; netconvert ne garde que les routes.
    s_, w_, n_, e_ = bbox_around(lat, lon, min(radius_m, 400))
    url = f"{OSM_API}?bbox={w_:.6f},{s_:.6f},{e_:.6f},{n_:.6f}"
    try:
        print(f"[OSM] Secours : API officielle {url}")
        response = requests.get(url, headers=headers, timeout=timeout)
        response.raise_for_status()
        content = response.content
        if b"<osm" in content and b"<way" in content and b'k="highway"' in content:
            out_file.write_bytes(content)
            print(f"[OSM] Téléchargement réussi (API officielle) : {out_file}")
            return out_file
        errors.append("API officielle OSM : réponse sans route")
    except requests.RequestException as exc:
        errors.append(f"API officielle OSM : {exc}")

    raise DownloadError(
        "Téléchargement OSM impossible (serveurs Overpass et API officielle) :\n"
        + "\n".join(errors)
    )
