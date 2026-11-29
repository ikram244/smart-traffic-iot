"""Faux module `paho.mqtt.client` + broker en mémoire, pour tester la logique MQTT du projet sans réseau.

Reproduit ce qu'utilise le projet : Client(CallbackAPIVersion.VERSION2, client_id), connect_async, loop_start,
subscribe, publish (-> on_publish pour QoS>0), will_set, disconnect (-> testament si déconnexion brutale).
"""
from __future__ import annotations

import sys
import types
from dataclasses import dataclass


def _match(sub: str, topic: str) -> bool:
    s, t = sub.split("/"), topic.split("/")
    for i, part in enumerate(s):
        if part == "#":
            return True
        if i >= len(t) or (part != "+" and part != t[i]):
            return False
    return len(s) == len(t)


class FakeBroker:
    def __init__(self):
        self.clients: list = []
        self.retained: dict[str, bytes] = {}
        self.up = True
        self.log: list[tuple[str, bytes, int]] = []

    def deliver(self, topic: str, payload: bytes, qos: int, retain: bool):
        self.log.append((topic, payload, qos))
        if retain:
            self.retained[topic] = payload
        for c in list(self.clients):
            subs = [q for s, q in c._subs.items() if _match(s, topic)]
            for q in subs:                          # un message par abonnement correspondant (comme Mosquitto 2)
                c._receive(topic, payload, min(q, qos))


BROKER = FakeBroker()


@dataclass
class MQTTMessage:
    topic: str
    payload: bytes
    qos: int


class _Info:
    def __init__(self, mid):
        self.mid = mid
        self.rc = 0


class CallbackAPIVersion:
    VERSION1 = 1
    VERSION2 = 2


class Client:
    def __init__(self, api=None, client_id=""):
        self.client_id = client_id
        self._subs: dict[str, int] = {}
        self._mid = 0
        self._will = None
        self.connected = False
        self.on_connect = self.on_disconnect = self.on_message = self.on_publish = None

    def will_set(self, topic, payload=None, qos=0, retain=False):
        self._will = (topic, payload, qos, retain)

    def reconnect_delay_set(self, *a):
        pass

    def connect_async(self, host, port, keepalive=60):
        self._host = host

    def loop_start(self):
        if not BROKER.up:
            return
        BROKER.clients.append(self)
        self.connected = True
        if self.on_connect:
            self.on_connect(self, None, {}, 0, None)

    def loop_stop(self):
        pass

    def disconnect(self):
        if self in BROKER.clients:
            BROKER.clients.remove(self)
        self.connected = False

    def crash(self):
        """Déconnexion brutale : le broker publie le testament."""
        self.disconnect()
        if self._will:
            t, p, q, r = self._will
            BROKER.deliver(t, (p or "").encode() if isinstance(p, str) else (p or b""), q, r)

    def subscribe(self, topic, qos=0):
        self._subs[topic] = qos
        for t, p in BROKER.retained.items():
            if _match(topic, t):
                self._receive(t, p, qos)
        return (0, 1)

    def publish(self, topic, payload=None, qos=0, retain=False):
        self._mid += 1
        mid = self._mid
        data = payload.encode() if isinstance(payload, str) else (payload or b"")
        BROKER.deliver(topic, data, qos, retain)
        if qos > 0 and self.on_publish:
            self.on_publish(self, None, mid, 0, None)
        return _Info(mid)

    def _receive(self, topic, payload, qos):
        if self.on_message:
            self.on_message(self, None, MQTTMessage(topic, payload, qos))


def install() -> FakeBroker:
    """Remplace paho par ce faux module et retourne un broker vierge."""
    global BROKER
    BROKER = FakeBroker()
    mod_client = types.ModuleType("paho.mqtt.client")
    for name in ("Client", "CallbackAPIVersion", "MQTTMessage"):
        setattr(mod_client, name, globals()[name])
    mod_mqtt = types.ModuleType("paho.mqtt")
    mod_mqtt.client = mod_client
    mod_paho = types.ModuleType("paho")
    mod_paho.mqtt = mod_mqtt
    sys.modules.update({"paho": mod_paho, "paho.mqtt": mod_mqtt, "paho.mqtt.client": mod_client})
    return BROKER
