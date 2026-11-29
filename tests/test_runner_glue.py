"""Chaîne complète vidéo -> SUMO -> contrôleur -> MQTT -> ESP32, avec une connexion TraCI SIMULÉE et un broker
MQTT simulé : vérifie l'assemblage (runner) sans SUMO ni Mosquitto. Les tests avec le vrai SUMO sont dans
test_simulation.py."""
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from config.settings import AppConfig
from controller.adaptive_controller import is_safe_pair
from iot import topics as T
from tests import fake_paho

ROUTES = """<routes><vType id="car"/>
<route id="route_A_s_1" edges="inA outB"/><route id="route_B_s_2" edges="inB outA"/></routes>"""


class FakeTraci:
    """Assez de TraCI pour le runner : véhicules ajoutés -> présents sur l'approche, arrêtés si leur feu est rouge."""

    def __init__(self):
        self.t = 0.0
        self.veh = {}                       # id -> [edge, temps d'attente]
        self.lights = []
        self.departed_step = 0
        conn = self
        self.simulation = SimpleNamespace(getTime=lambda: conn.t, getDepartedNumber=lambda: conn.departed_step,
                                          getArrivedIDList=lambda: [])
        self.edge = SimpleNamespace(getLastStepVehicleIDs=lambda e: [v for v, d in conn.veh.items() if d[0] == e])
        self.vehicle = SimpleNamespace(add=self._add, getSpeed=lambda v: 0.0, getWaitingTime=lambda v: conn.veh[v][1],
                                       getAccumulatedWaitingTime=lambda v: conn.veh[v][1],
                                       getIDCount=lambda: len(conn.veh))
        self.trafficlight = SimpleNamespace(setRedYellowGreenState=lambda tls, s: conn.lights.append(s))

    def _add(self, vid, route, **kw):
        self.veh[vid] = ["inA" if "_A_" in route else "inB", 0.0]
        self.departed_step += 1

    def simulationStep(self):
        self.t += 1.0
        self.departed_step = 0
        state = self.lights[-1] if self.lights else "rr"
        for v, d in list(self.veh.items()):
            green = (d[0] == "inA" and state[0] in "Gg") or (d[0] == "inB" and state[1] in "Gg")
            if green:
                del self.veh[v]             # le véhicule franchit le carrefour
            else:
                d[1] += 1.0

    def close(self):
        pass


@pytest.fixture
def patched(monkeypatch, tmp_path):
    import simulation.runner as R
    from simulation.traci_controller import JunctionTopology
    topo = JunctionTopology("J", 2, ["A", "B"], ["s", "s"], {"A": ["inA"], "B": ["inB"]},
                            {"A": ["inA"], "B": ["inB"]}, ["outA", "outB"], {"A": "Ouest", "B": "Nord"})
    conn = FakeTraci()
    routes_seen = {}

    def fake_generate(net, topo_, out, duration, fa, fb, scenario="equilibre", with_flows=True):
        routes_seen["with_flows"] = with_flows
        Path(out).write_text(ROUTES)
        return Path(out)

    class FakeSumo:
        def __init__(self, *a, **k):
            pass

        def start(self):
            return conn

        def close(self):
            pass

    monkeypatch.setattr(R, "build_topology", lambda *a, **k: topo)
    monkeypatch.setattr(R, "generate_routes", fake_generate)
    monkeypatch.setattr(R, "SumoManager", FakeSumo)
    saved = {k: sys.modules.get(k) for k in ("paho", "paho.mqtt", "paho.mqtt.client")}
    broker = fake_paho.install()
    yield SimpleNamespace(R=R, conn=conn, routes=routes_seen, broker=broker, tmp=tmp_path)
    for k, v in saved.items():
        if v is None:
            sys.modules.pop(k, None)
        else:
            sys.modules[k] = v


RECORDS = [{"t": i, "a_presents": 3, "a_arret": 2, "a_arrivees": 1 if i % 2 == 0 else 0, "a_total": 0,
            "b_presents": 1, "b_arret": 0, "b_arrivees": 1 if i % 5 == 0 else 0, "b_total": 0, "pietons": 0}
           for i in range(20)]


def test_core_video_mode_injects_and_decides_safely(patched):
    cfg = AppConfig()
    cfg.video.enabled = True
    cfg.sim.duration = 120
    res = patched.R.run_headless(Path("x.net.xml"), "J", cfg, patched.tmp, "adaptive", video_records=RECORDS)
    rows = res["rows"]
    assert patched.routes["with_flows"] is False                    # mode vidéo : pas de flux synthétiques
    assert len(rows) == 120 and all(is_safe_pair(r["sig_a"], r["sig_b"]) for r in rows)
    assert rows[-1]["inj_a"] == 60 and rows[-1]["inj_b"] == 24       # 10 + 4 arrivées par 20 s, sur 120 s
    assert rows[-1]["source"] == "video" and "cam_a" in rows[-1]
    assert {r["phase"] for r in rows} >= {"green_a", "green_b"}
    greens_a = sum(r["sig_a"] == "green" for r in rows)
    greens_b = sum(r["sig_b"] == "green" for r in rows)
    assert greens_a > greens_b                                        # l'axe A, plus chargé dans la vidéo, a plus de vert


def test_runner_publishes_on_mqtt_drives_esp32_and_obeys_node_red(patched):
    from iot.mqtt_bus import MqttBus
    cfg = AppConfig()
    cfg.video.enabled = True
    cfg.sim.duration = 60
    cfg.sim.speed = 50.0                                              # 50x plus vite que le temps réel
    cfg.mqtt.enabled = True
    cfg.esp32.enabled, cfg.esp32.transport = True, "mqtt"
    esp_orders = []
    esp = MqttBus(cfg.mqtt, "esp32", monitor=False)
    assert esp.connect(1.0)
    esp.subscribe(T.LIGHTS_COMMAND, lambda t, d: esp_orders.append(d), 1)
    watcher = MqttBus(cfg.mqtt, "node-red")
    assert watcher.connect(1.0)
    seen = {}
    watcher.subscribe(T.ALL, lambda t, d: seen.setdefault(t, []).append(d))

    r = patched.R.SimulationRunner(Path("x.net.xml"), "J", cfg, patched.tmp, "adaptive", video_records=RECORDS)
    r.start()
    time.sleep(0.4)
    watcher.publish(T.COMMANDS, {"action": "urgence"})
    time.sleep(0.2)
    snap_urg = r.snapshot()
    watcher.publish(T.COMMANDS, {"action": "reprendre"})
    t0 = time.time()
    while r.status == "running" and time.time() - t0 < 10:
        time.sleep(0.05)
    snap = r.snapshot()
    assert snap["status"] == "finished", snap["error"]
    assert snap_urg["row"]["phase"] == "safe" and (snap_urg["row"]["sig_a"], snap_urg["row"]["sig_b"]) == ("red", "red")
    assert [e["action"] for e in snap["remote_events"]] == ["urgence", "reprendre"]
    for topic in (T.LIGHTS_STATE, T.VIDEO_COUNTS, T.STATS, T.QOS, T.LIGHTS_COMMAND):
        assert seen.get(topic), f"rien reçu sur {topic}"
    assert all(isinstance(d, dict) and d["src"] == "controleur" for d in seen[T.LIGHTS_STATE])
    assert esp_orders and esp_orders[-1]["road1"] == "red" and esp_orders[-1]["road2"] == "red"   # fin -> tout rouge
    assert snap["mqtt"]["qos"]["sujets"][T.LIGHTS_STATE]["perdus"] == 0
    assert snap["video"]["injectes"]["A"] > 0
