"""Connexion au broker MQTT (Mosquitto) : publier / s'abonner en JSON, avec mesures de QoS.

Exemple :
    bus = MqttBus(MqttConfig(enabled=True, host="127.0.0.1"), "controleur")
    bus.connect()
    bus.subscribe(topics.COMMANDS, lambda topic, data: print(data))
    bus.publish(topics.LIGHTS_STATE, {"a": "green", "b": "red"})
"""
from __future__ import annotations

import json
import threading
import time
import uuid
from typing import Callable

from config.settings import MqttConfig
from iot import topics as T
from iot.qos import QosTracker

Handler = Callable[[str, dict | str], None]


def paho_available() -> bool:
    try:
        import paho.mqtt.client  # noqa: F401
        return True
    except Exception:
        return False


def topic_matches(sub: str, topic: str) -> bool:
    """Filtre MQTT : '+' = un niveau, '#' = tous les niveaux suivants."""
    s, t = sub.split("/"), topic.split("/")
    for i, part in enumerate(s):
        if part == "#":
            return True
        if i >= len(t) or (part != "+" and part != t[i]):
            return False
    return len(s) == len(t)


class MqttBus:
    def __init__(self, cfg: MqttConfig, role: str, monitor: bool = True,
                 will: tuple[str, str, int, bool] | None = None):
        """role : nom court de l'émetteur (controleur, video, test...). monitor : mesurer la QoS de carrefour/#."""
        import paho.mqtt.client as mqtt
        self.mqtt = mqtt
        self.cfg, self.role = cfg, role
        cid = f"{cfg.client_prefix}-{role}-{uuid.uuid4().hex[:6]}"
        try:
            self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=cid)
        except AttributeError:                    # paho-mqtt 1.x
            self.client = mqtt.Client(client_id=cid)
        if will:
            self.client.will_set(*will)
        self.qos = QosTracker()
        self.monitor = monitor
        self._handlers: list[tuple[str, int, Handler]] = []
        self._seq: dict[str, int] = {}
        self._pending: dict[int, float] = {}       # mid -> instant d'envoi (messages QoS >= 1)
        self._early: dict[int, float] = {}         # mid -> instant du PUBACK arrivé avant la fin de publish()
        self._lock = threading.Lock()
        self.connected = threading.Event()
        self.last_error = ""
        self.sent = 0
        self.client.on_connect = self._on_connect
        self.client.on_disconnect = self._on_disconnect
        self.client.on_message = self._on_message
        self.client.on_publish = self._on_publish
        self.client.reconnect_delay_set(1, 5)

    # --- connexion -----------------------------------------------------------------
    def connect(self, timeout: float = 3.0) -> bool:
        try:
            self.client.connect_async(self.cfg.host, int(self.cfg.port), keepalive=10)
            self.client.loop_start()
        except Exception as exc:
            self.last_error = f"{exc.__class__.__name__}: {exc}"
            return False
        ok = self.connected.wait(timeout)
        if not ok and not self.last_error:
            self.last_error = f"broker injoignable sur {self.cfg.host}:{self.cfg.port} (Mosquitto lancé ?)"
        return ok

    def close(self) -> None:
        try:
            self.client.loop_stop()
            self.client.disconnect()
        except Exception:
            pass
        self.connected.clear()

    def _on_connect(self, client, userdata, flags, reason_code=0, properties=None):
        rc = getattr(reason_code, "value", reason_code)
        if rc == 0:
            self.last_error = ""
            # Avec le moniteur, un seul abonnement « carrefour/# » suffit (le tri se fait ici) :
            # deux abonnements qui se recouvrent feraient livrer chaque message en double.
            if self.monitor:
                client.subscribe(T.ALL, 1)
            else:
                for sub, qos, _ in list(self._handlers):
                    client.subscribe(sub, qos)
            self.connected.set()
        else:
            self.last_error = f"connexion refusée par le broker (code {reason_code})"

    def _on_disconnect(self, client, userdata, *args):
        self.connected.clear()

    def _on_publish(self, client, userdata, mid, *args):
        now = time.time()
        with self._lock:
            t0 = self._pending.pop(mid, None)
            if t0 is None:                          # acquittement plus rapide que le retour de publish()
                self._early[mid] = now
                return
        self.qos.record_puback((now - t0) * 1000.0)

    def _on_message(self, client, userdata, msg):
        recv = time.time()
        raw = msg.payload.decode("utf-8", errors="replace")
        try:
            data = json.loads(raw)
        except ValueError:
            data = raw
        if self.monitor:
            self.qos.observe(msg.topic, data if isinstance(data, dict) else None, msg.qos, recv)
        for sub, _, handler in list(self._handlers):
            if topic_matches(sub, msg.topic):
                try:
                    handler(msg.topic, data)
                except Exception as exc:          # un abonné défaillant ne doit pas casser le bus
                    self.last_error = f"abonné {sub} : {exc!r}"

    # --- publier / s'abonner ---------------------------------------------------------
    def subscribe(self, topic: str, handler: Handler, qos: int | None = None) -> None:
        qos = T.DEFAULT_QOS.get(topic, 0) if qos is None else qos
        self._handlers.append((topic, qos, handler))
        if self.connected.is_set() and not (self.monitor and topic_matches(T.ALL, topic)):
            self.client.subscribe(topic, qos)

    def publish(self, topic: str, payload: dict | str, qos: int | None = None, retain: bool = False) -> bool:
        qos = T.DEFAULT_QOS.get(topic, 0) if qos is None else qos
        if isinstance(payload, dict):
            with self._lock:
                self._seq[topic] = self._seq.get(topic, 0) + 1
                seq = self._seq[topic]
            body = json.dumps({**payload, "seq": seq, "ts": round(time.time(), 4), "src": self.role},
                              ensure_ascii=False)
        else:
            body = str(payload)
        if not self.connected.is_set():
            return False
        t0 = time.time()
        info = self.client.publish(topic, body, qos=qos, retain=retain)
        if qos > 0:
            acked = None
            with self._lock:
                acked = self._early.pop(info.mid, None)
                if acked is None:
                    self._pending[info.mid] = t0
                if len(self._pending) > 1000:          # messages jamais acquittés (broker coupé)
                    self._pending.clear()
                if len(self._early) > 1000:
                    self._early.clear()
            if acked is not None:
                self.qos.record_puback((acked - t0) * 1000.0)
        self.sent += 1
        return True

    def status(self) -> dict:
        return {"connecte": self.connected.is_set(), "broker": f"{self.cfg.host}:{self.cfg.port}",
                "envoyes": self.sent, "erreur": self.last_error}
