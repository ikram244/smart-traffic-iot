"""Tests d'intégration avec un VRAI SUMO (binaire installé) sur le réseau de test."""
import time
from pathlib import Path

import pytest
import sumolib

from config.settings import AppConfig
from controller.adaptive_controller import is_safe_pair
from osm.network_converter import convert_osm, ensure_traffic_light, nearest_junction, validate_network
from simulation.runner import SimulationRunner, run_headless
from simulation.traci_controller import build_topology

ROOT = Path(__file__).resolve().parent.parent
FIX = ROOT / "sumo_networks" / "fixture_cross"


@pytest.fixture(scope="module")
def net(tmp_path_factory):
    out = tmp_path_factory.mktemp("net")
    return convert_osm(FIX / "map.osm", out / "map.net.xml")


def test_nearest_junction_and_validation(net):
    j = nearest_junction(net, 33.5731, -7.5898)
    assert j.id == "1001" and j.distance_m < 1
    assert validate_network(net, j.id)["ok"]


def test_ensure_tls_on_unsignalised_junction(net):
    # 1005 (carrefour secondaire) : on force un feu avec --tls.set
    new = ensure_traffic_light(net, "1005")
    assert validate_network(new, "1005")["ok"]


def test_topology_two_axes(net):
    topo = build_topology(net, "1001")
    assert set(topo.group_of_link) == {"A", "B"} and len(topo.incoming["A"]) == 2 and len(topo.incoming["B"]) == 2
    s = topo.state_string("green", "red")
    assert len(s) == topo.n_signals and "G" in s and "y" not in s
    # les combinaisons incompatibles sont refusées, les autres ne donnent jamais de vert sur A et B ensemble
    for a in ("green", "yellow", "red"):
        for b in ("green", "yellow", "red"):
            if a != "red" and b != "red":
                with pytest.raises(ValueError):
                    topo.state_string(a, b)
                continue
            st = topo.state_string(a, b)
            ga = {i for i, c in enumerate(st) if c in "Gg" and topo.group_of_link[i] == "A"}
            gb = {i for i, c in enumerate(st) if c in "Gg" and topo.group_of_link[i] == "B"}
            assert not (ga and gb)


def test_full_chain_headless_traci_applies_decisions(net, tmp_path):
    cfg = AppConfig(); cfg.sim.duration = 400; cfg.sim.flow_a = 500; cfg.sim.flow_b = 300
    res = run_headless(net, "1001", cfg, tmp_path, "adaptive")
    rows = res["rows"]
    assert len(rows) >= 300
    assert all(is_safe_pair(r["sig_a"], r["sig_b"]) for r in rows)
    assert {r["phase"] for r in rows} >= {"green_a", "green_b", "yellow_a", "yellow_b"}
    assert rows[-1]["departed"] > 20 and rows[-1]["arrived"] > 0           # SUMO a bien généré/fait circuler des véhicules
    assert max(r["queue_a"] + r["queue_b"] for r in rows) > 0             # TraCI remonte des files
    # l'état des feux effectivement relu dans SUMO == celui calculé (vérifié à chaque pas dans le Core via apply)
    assert all(len(r["sumo_state"]) == 16 for r in rows)


def test_runner_start_pause_resume_stop(net, tmp_path):
    cfg = AppConfig(); cfg.sim.duration = 300; cfg.sim.speed = 20.0
    r = SimulationRunner(net, "1001", cfg, tmp_path)
    r.start(); time.sleep(1.5)
    assert r.status in ("running", "finished")
    r.pause(); time.sleep(0.3); n = len(r.snapshot()["history"]); time.sleep(0.5)
    if r.status == "paused":
        assert len(r.snapshot()["history"]) == n          # figé en pause
        r.resume(); time.sleep(0.8)
        assert len(r.snapshot()["history"]) > n
    r.stop()
    assert not r.alive and r.status in ("stopped", "finished")


def test_generated_flows_sorted_and_effective(net, tmp_path):
    """Régression : des flux non triés étaient ignorés par SUMO (≈10 % des véhicules attendus)."""
    import re
    from simulation.traffic_generator import generate_routes
    topo = build_topology(net, "1001")
    rou = generate_routes(net, topo, tmp_path / "r.rou.xml", 1800, 500, 500, "alterne_5min")
    begins = [int(b) for b in re.findall(r'begin="(\d+)"', rou.read_text())]
    assert begins == sorted(begins)
    cfg = AppConfig(); cfg.sim.duration, cfg.sim.scenario, cfg.sim.flow_a, cfg.sim.flow_b = 1800, "alterne_5min", 500, 500
    rows = run_headless(net, "1001", cfg, tmp_path, "adaptive")["rows"]
    # attendu ≈ (500+500) veh/h * 0,5 h = 500 ; on exige au moins 60 % pour absorber l'aléa
    assert rows[-1]["departed"] >= 300


def test_roundabout_nodes_are_not_proposed_first(tmp_path):
    """Régression (capture d'Ikram) : le carrefour retenu était un nœud de rond-point au lieu du vrai carrefour."""
    import subprocess, sys
    from osm.network_converter import candidate_junctions
    osm = tmp_path / "map.osm"
    subprocess.run([sys.executable, str(ROOT / "scripts" / "make_fixture_roundabout.py")], cwd=ROOT, check=True)
    osm.write_text((ROOT / "sumo_networks" / "fixture_roundabout" / "map.osm").read_text())
    net = convert_osm(osm, tmp_path / "map.net.xml")
    cands = candidate_junctions(net, 33.2420, -8.4981, k=8)
    assert cands and not cands[0].in_roundabout and cands[0].n_incoming == 4
    from osm.network_converter import list_junctions
    ring = [j for j in list_junctions(net, min_incoming=2) if j.in_roundabout]
    assert len(ring) == 4                                   # les 4 nœuds du rond-point sont bien détectés
    tls = ensure_traffic_light(net, cands[0].id)
    assert validate_network(tls, cands[0].id)["ok"]
    cfg = AppConfig(); cfg.sim.duration, cfg.sim.flow_a, cfg.sim.flow_b = 300, 600, 600
    rows = run_headless(tls, cands[0].id, cfg, tmp_path, "adaptive")["rows"]
    assert rows[-1]["departed"] > 20 and max(r["queue_a"] for r in rows) > 0 and max(r["queue_b"] for r in rows) > 0
