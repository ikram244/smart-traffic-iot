"""Logique MQTT du projet testée avec un broker en mémoire (tests/fake_paho.py) : sans réseau ni Mosquitto.
Le dernier test utilise un VRAI Mosquitto s'il tourne sur 127.0.0.1:1883 (sinon il est ignoré)."""
import json
import socket
import sys
import threading
import time
from collections import deque
from types import SimpleNamespace

import pytest

from config.settings import Esp32Config, MqttConfig
from controller.adaptive_controller import AdaptiveController, ApproachMetrics as M
from iot import topics as T
from iot.qos import QosTracker
from tests import fake_paho


@pytest.fixture
def broker(monkeypatch):
    saved = {k: sys.modules.get(k) for k in ("paho", "paho.mqtt", "paho.mqtt.client")}
    b = fake_paho.install()
    yield b
    for k, v in saved.items():
        if v is None:
            sys.modules.pop(k, None)
        else:
            sys.modules[k] = v


def _bus(role, monitor=True, will=None):
    from iot.mqtt_bus import MqttBus
    bus = MqttBus(MqttConfig(enabled=True), role, monitor=monitor, will=will)
    assert bus.connect(1.0)
    return bus


def test_publish_subscribe_json_with_seq_ts_and_no_duplicates(broker):
    a, b = _bus("a"), _bus("b")
    got = []
    b.subscribe(T.LIGHTS_STATE, lambda t, d: got.append(d))
    for i in range(5):
        a.publish(T.LIGHTS_STATE, {"sig_a": "green", "i": i})
    assert [d["i"] for d in got] == [0, 1, 2, 3, 4]            # une seule livraison malgré carrefour/# + abonnement
    assert [d["seq"] for d in got] == [1, 2, 3, 4, 5] and all(d["src"] == "a" for d in got)
    snap = b.qos.snapshot()["sujets"][T.LIGHTS_STATE]
    assert snap["recus"] == 5 and snap["perdus"] == 0 and snap["doublons"] == 0
    assert snap["latence_moy_ms"] is not None and snap["latence_moy_ms"] < 100


def test_qos1_puback_measured_and_default_qos_per_topic(broker):
    a = _bus("a")
    a.publish(T.LIGHTS_COMMAND, {"road1": "red", "road2": "red"})      # QoS 1 par défaut
    a.publish(T.LIGHTS_STATE, {"x": 1})                                 # QoS 0 : pas d'acquittement
    assert a.qos.snapshot()["puback_moy_ms"] is not None
    qos = {t: q for t, _, q in broker.log}
    assert qos[T.LIGHTS_COMMAND] == 1 and qos[T.LIGHTS_STATE] == 0


def test_qos_tracker_detects_losses_and_duplicates():
    q = QosTracker()
    now = time.time()
    for s in (1, 2, 3, 6, 6, 7):
        q.observe("x", {"seq": s, "ts": now - 0.02, "src": "e"}, 0, now)
    st = q.snapshot()["sujets"]["x"]
    assert st["perdus"] == 2 and st["doublons"] == 1
    assert st["perte_pct"] == pytest.approx(100 * 2 / 7, abs=0.01)
    assert 15 <= st["latence_moy_ms"] <= 25


class FakeEsp32:
    """Reproduit la réponse du firmware : ack {cmd_seq, code, road1, road2} + interlock."""

    def __init__(self):
        from iot.mqtt_bus import MqttBus
        self.bus = MqttBus(MqttConfig(enabled=True), "esp32", monitor=False, will=(T.ESP32_ONLINE, "0", 1, True))
        assert self.bus.connect(1.0)
        self.bus.client.publish(T.ESP32_ONLINE, "1", qos=1, retain=True)
        self.roads = ["red", "red"]
        self.orders = []
        self.bus.subscribe(T.LIGHTS_COMMAND, self.on_cmd, 1)

    def on_cmd(self, topic, d):
        self.orders.append(d)
        r1, r2 = d["road1"], d["road2"]
        code = 200
        if (r1 == "green" and self.roads[1] != "red") or (r2 == "green" and self.roads[0] != "red") or (r1 == r2 == "green"):
            self.roads, code = ["red", "red"], 409
        else:
            self.roads = [r1, r2]
        self.bus.client.publish(T.ESP32_ACK, json.dumps({"cmd_seq": d["cmd_seq"], "code": code, "road1": self.roads[0],
                                                         "road2": self.roads[1], "seq": len(self.orders), "src": "esp32"}))


def test_esp32_link_commands_acks_rtt_sync_and_last_will(broker):
    from esp32.esp32_mqtt import Esp32MqttLink
    esp = FakeEsp32()
    ctl = _bus("controleur")
    link = Esp32MqttLink(Esp32Config(enabled=True, transport="mqtt", heartbeat=0.2, ttl_ms=3000), ctl)
    link.start()
    try:
        link.send("green", "red")
        time.sleep(0.3)
        s = link.snapshot()
        assert esp.roads == ["green", "red"]
        assert s.connected and s.in_sync and s.latency_ms is not None and s.reported == ("green", "red")
        assert ctl.qos.snapshot()["rtt_esp32_n"] >= 1
        # battement de coeur : l'ordre est renvoyé même sans changement (alimente le watchdog du firmware)
        n = len(esp.orders)
        time.sleep(0.5)
        assert len(esp.orders) > n
        # séquence normale jusqu'au vert de l'autre voie
        for a, b in (("yellow", "red"), ("red", "red"), ("red", "green")):
            link.send(a, b)
            time.sleep(0.12)
        assert esp.roads == ["red", "amber"] or esp.roads == ["red", "green"]
        time.sleep(0.2)
        assert esp.roads == ["red", "green"] and link.snapshot().in_sync
        # testament : l'ESP32 disparaît -> le broker publie "0" -> liaison marquée hors ligne
        esp.bus.client.crash()
        time.sleep(0.05)
        assert link.snapshot().connected is False
    finally:
        link.stop()


def test_esp32_link_ignores_stale_offline_flag(broker):
    """Un vieux « 0 » retenu (testament d'une ancienne connexion) ne doit pas masquer un ESP32 qui répond."""
    from esp32.esp32_mqtt import Esp32MqttLink
    stale = _bus("ancien")
    stale.client.publish(T.ESP32_ONLINE, "0", qos=1, retain=True)
    link = Esp32MqttLink(Esp32Config(enabled=True, transport="mqtt"), _bus("controleur"))
    link._on_online(T.ESP32_ONLINE, 0)                 # le « 0 » retenu arrive en premier
    time.sleep(0.01)
    esp = FakeEsp32()                                  # puis l'ESP32 répond
    esp.bus.client.publish(T.ESP32_STATE, json.dumps({"mode": "remote", "road1": "red", "road2": "red", "seq": 1}))
    s = link.snapshot()
    assert s.connected and s.in_remote_mode


def test_esp32_link_swap_roads(broker):
    from esp32.esp32_mqtt import Esp32MqttLink
    esp = FakeEsp32()
    link = Esp32MqttLink(Esp32Config(enabled=True, transport="mqtt", swap_roads=True), _bus("controleur"))
    link.start()
    try:
        link.send("green", "red")
        time.sleep(0.2)
        assert esp.roads == ["red", "green"] and link.snapshot().in_sync
    finally:
        link.stop()


def test_node_red_commands_drive_the_runner(broker):
    """carrefour/cmd : urgence -> tout rouge verrouillé ; reprendre -> tout-rouge de dégagement puis reprise."""
    from simulation.runner import SimulationRunner
    r = object.__new__(SimulationRunner)
    r.lock = threading.Lock()
    r.remote_events = deque(maxlen=10)
    r.core = SimpleNamespace(controller=AdaptiveController())
    r.status = "running"
    r._run_flag = threading.Event()
    r._run_flag.set()
    ctl = r.core.controller
    for t in range(30):
        ctl.step(float(t), M(5, 5, 10), M(0, 0, 0))
    r._on_command(T.COMMANDS, {"action": "urgence"})
    cmd = ctl.step(30.0, M(5, 5, 10), M(5, 5, 10))
    assert ctl.in_safe_state and (cmd.a, cmd.b) == ("red", "red")
    r._on_command(T.COMMANDS, {"action": "reprendre"})
    cmds = [ctl.step(float(t), M(5, 5, 10), M(5, 5, 10)) for t in range(31, 45)]
    assert (cmds[0].a, cmds[0].b) == ("red", "red")                    # dégagement d'abord
    assert any("green" in (c.a, c.b) for c in cmds)                    # puis reprise normale
    r._on_command(T.COMMANDS, {"action": "pause"})
    assert r.status == "paused"
    r._on_command(T.COMMANDS, {"action": "continuer"})
    assert r.status == "running"
    assert [e["action"] for e in r.remote_events] == ["urgence", "reprendre", "pause", "continuer"]


def _mosquitto_running() -> bool:
    try:
        with socket.create_connection(("127.0.0.1", 1883), timeout=0.3):
            return True
    except OSError:
        return False


@pytest.mark.skipif(not _mosquitto_running(), reason="Mosquitto ne tourne pas sur 127.0.0.1:1883")
def test_real_mosquitto_roundtrip():
    pytest.importorskip("paho.mqtt.client")
    from iot.mqtt_bus import MqttBus
    a = MqttBus(MqttConfig(enabled=True), "test-a")
    b = MqttBus(MqttConfig(enabled=True), "test-b")
    assert a.connect() and b.connect()
    got = []
    b.subscribe("carrefour/test", lambda t, d: got.append(d), 1)
    time.sleep(0.3)
    for i in range(20):
        a.publish("carrefour/test", {"i": i}, qos=1)
    t0 = time.time()
    while len(got) < 20 and time.time() - t0 < 3:
        time.sleep(0.05)
    a.close(); b.close()
    assert [d["i"] for d in got] == list(range(20))
    s = b.qos.snapshot()["sujets"]["carrefour/test"]
    assert s["perdus"] == 0 and s["latence_moy_ms"] < 200
