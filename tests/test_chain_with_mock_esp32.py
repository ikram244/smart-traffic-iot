"""Chaîne complète : SUMO réel + TraCI + contrôleur + (faux) ESP32 en temps réel.

Le faux ESP32 reproduit le contrat HTTP du firmware ; le firmware réel est testé à part
(tests/firmware_host). Durée réelle ≈ 50 s (vitesse 1x, comme avec la maquette).
"""
import time
from itertools import groupby
from pathlib import Path

import pytest

from config.settings import AppConfig
from esp32.mock_esp32_server import MockEsp32
from osm.network_converter import convert_osm
from simulation.runner import SimulationRunner

FIX = Path(__file__).resolve().parent.parent / "sumo_networks" / "fixture_cross"


@pytest.mark.slow
def test_sumo_decisions_reach_esp32_identically(tmp_path):
    net = convert_osm(FIX / "map.osm", tmp_path / "map.net.xml")
    mock = MockEsp32().start()
    try:
        cfg = AppConfig()
        cfg.sim.duration, cfg.sim.speed, cfg.sim.flow_a, cfg.sim.flow_b = 50, 1.0, 600, 400
        cfg.esp32.enabled, cfg.esp32.base_url, cfg.esp32.heartbeat, cfg.esp32.ttl_ms = True, mock.url, 0.5, 3000
        r = SimulationRunner(net, "1001", cfg, tmp_path)
        r.start()
        deadline = time.time() + 90
        while r.alive and time.time() < deadline:
            time.sleep(0.5)
        assert r.status == "finished", (r.status, r.error)
        time.sleep(0.5)
        hist = r.snapshot()["history"]
        fw = {"green": "green", "yellow": "amber", "red": "red"}
        want = [k for k, _ in groupby((fw[h["sig_a"]], fw[h["sig_b"]]) for h in hist)]
        got = [k for k, _ in groupby((a, b) for _, a, b in mock.log)]
        # Même suite d'états côté ESP32 que côté contrôleur/SUMO. Seule différence admise : la toute dernière
        # décision (prise au dernier pas) est aussitôt remplacée par le tout-rouge de fin de simulation.
        assert got == want or got == want[:-1], (want, got)
        # durées respectées côté ESP32 : le jaune dure ~3 s (config), mesuré sur les horodatages reçus
        runs = [(next(g)[0], k) for k, g in groupby(((t, (a, b)) for t, a, b in mock.log), key=lambda x: x[1])]
        amber = [t2 - t1 for (t1, k), (t2, _k2) in zip(runs, runs[1:]) if k in (("amber", "red"), ("red", "amber"))]
        assert amber and all(2.5 <= d <= 3.8 for d in amber), amber
        assert mock.error == "", mock.error                      # aucun conflit d'interlock, aucun TTL expiré
        assert not any(a != "red" and b != "red" for _, a, b in mock.log)
        assert (mock.road1, mock.road2) == ("red", "red")        # fin de simulation -> tout rouge
        assert any(a == "green" for _, a, _b in mock.log) and any(b == "green" for _, _a, b in mock.log)
    finally:
        mock.stop()
