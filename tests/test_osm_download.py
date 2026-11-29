"""Logique du téléchargeur testée HORS-LIGNE avec des réponses HTTP simulées (mock).
Le vrai accès à Overpass/Nominatim n'a PAS pu être testé dans l'environnement de développement (pas d'Internet)."""
import pytest
import requests

from osm import network_downloader as nd
from osm.geocoder import GeocodingError, search_place


class Resp:
    def __init__(self, content=b"", status=200, js=None):
        self.content, self.status_code, self._js = content, status, js
    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(str(self.status_code))
    def json(self):
        return self._js


def test_bbox_is_small_and_capped():
    s, w, n, e = nd.bbox_around(33.57, -7.59, 5000)
    assert abs((n - s) * 111320 / 2 - nd.MAX_RADIUS_M) < 1


def test_query_has_bbox_and_highway_filter():
    q = nd.build_query((1.0, 2.0, 3.0, 4.0))
    assert "1.000000,2.000000,3.000000,4.000000" in q and "highway" in q and "footway" not in q


def test_download_falls_back_to_next_mirror(monkeypatch, tmp_path):
    """Chaque serveur est essayé RETRIES_PER_SERVER fois avant de passer au suivant."""
    calls = []
    def fake_post(url, **kw):
        calls.append(url)
        if url == "http://m1":
            raise requests.ConnectionError("down")
        return Resp(b"<osm><way id='1'/></osm>")
    monkeypatch.setattr(nd.requests, "post", fake_post)
    monkeypatch.setattr(nd.time, "sleep", lambda s: None)
    out = nd.download_osm(33.57, -7.59, 200, tmp_path / "a.osm", mirrors=["http://m1", "http://m2"])
    assert out.read_bytes().startswith(b"<osm>")
    assert calls == ["http://m1"] * nd.RETRIES_PER_SERVER + ["http://m2"]


def test_download_reports_all_failures(monkeypatch, tmp_path):
    monkeypatch.setattr(nd.requests, "post", lambda *a, **k: (_ for _ in ()).throw(requests.ConnectionError("x")))
    with pytest.raises(nd.DownloadError, match="m1"):
        nd.download_osm(0, 0, 100, tmp_path / "a.osm", mirrors=["http://m1"])


def test_download_empty_area(monkeypatch, tmp_path):
    monkeypatch.setattr(nd.requests, "post", lambda *a, **k: Resp(b"<osm/>"))
    with pytest.raises(nd.DownloadError, match="aucune route"):
        nd.download_osm(0, 0, 100, tmp_path / "a.osm", mirrors=["http://m1"])


def test_geocoder_parsing_and_failure(monkeypatch):
    monkeypatch.setattr("osm.geocoder.requests.get", lambda *a, **k: Resp(js=[{"lat": "33.5", "lon": "-7.6", "display_name": "Casablanca", "boundingbox": ["1", "2", "3", "4"]}]))
    assert search_place("casa")[0]["lat"] == 33.5
    monkeypatch.setattr("osm.geocoder.requests.get", lambda *a, **k: (_ for _ in ()).throw(requests.ConnectionError("x")))
    with pytest.raises(GeocodingError):
        search_place("casa")
