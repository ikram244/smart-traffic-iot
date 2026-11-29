"""Liaison contrôleur -> ESP32 par MQTT (alternative à l'API HTTP de esp32_client.py).

Même interface que Esp32Worker (start / send / stop / snapshot) : le reste du projet ne voit pas la différence.

- publie l'ordre sur carrefour/feux/commande en QoS 1, à chaque changement + toutes les `heartbeat` s
  (le firmware garde son watchdog : sans ordre pendant ttl_ms -> tout rouge) ;
- écoute carrefour/esp32/ack (accusé de chaque ordre -> aller-retour RTT, synchronisation),
  carrefour/esp32/etat (état périodique) et carrefour/esp32/en_ligne ("1"/"0", testament MQTT).
"""
from __future__ import annotations

import threading
import time

from config.settings import Esp32Config
from esp32.esp32_client import Esp32State, _TO_FW
from iot import topics as T
from iot.mqtt_bus import MqttBus


class Esp32MqttLink:
    def __init__(self, cfg: Esp32Config, bus: MqttBus):
        self.cfg, self.bus = cfg, bus
        self.state = Esp32State(enabled=cfg.enabled)
        self._lock = threading.Lock()
        self._cmd = ("red", "red")
        self._dirty = True
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._last_sent = 0.0
        self._last_seen = 0.0
        self._sent_at: dict[int, float] = {}          # seq de l'ordre -> instant d'envoi
        self._seq = 0
        self.online: bool | None = None
        self._offline_at: float | None = None        # dernier "0" reçu sur en_ligne (testament)
        bus.subscribe(T.ESP32_ACK, self._on_ack)
        bus.subscribe(T.ESP32_STATE, self._on_state)
        bus.subscribe(T.ESP32_ONLINE, self._on_online)

    # --- API commune avec Esp32Worker ----------------------------------------------------
    def start(self):
        if self._thread is None:
            self._thread = threading.Thread(target=self._run, name="esp32-mqtt", daemon=True)
            self._thread.start()

    def send(self, a: str, b: str) -> None:
        with self._lock:
            if (a, b) != self._cmd:
                self._cmd, self._dirty = (a, b), True
            self.state.commanded = (a, b)

    def stop(self) -> None:
        with self._lock:
            self._cmd, self._dirty = ("red", "red"), True
            self.state.commanded = ("red", "red")
        self._publish_now()
        time.sleep(0.2)
        self._stop.set()

    def snapshot(self) -> Esp32State:
        with self._lock:
            s = Esp32State(**{k: getattr(self.state, k) for k in self.state.__dataclass_fields__})
            s.firmware_status = dict(self.state.firmware_status)
        s.last_ok_age = (time.time() - self._last_seen) if self._last_seen else None
        # Connecté = l'ESP32 a parlé il y a moins de 5 s, et aucun « hors ligne » n'est arrivé APRÈS.
        # (Un vieux "0" retenu par le broker, laissé par une ancienne connexion, ne compte pas.)
        recent = s.last_ok_age is not None and s.last_ok_age < 5.0
        s.connected = recent and (self._offline_at is None or self._offline_at < self._last_seen)
        s.in_remote_mode = s.connected and s.firmware_status.get("mode") == "remote"
        return s

    # --- envoi ---------------------------------------------------------------------------
    def _swap(self, a: str, b: str) -> tuple[str, str]:
        return (b, a) if self.cfg.swap_roads else (a, b)

    def _publish_now(self) -> None:
        with self._lock:
            cmd = self._cmd
            self._seq += 1
            seq = self._seq
        r1, r2 = self._swap(*cmd)
        payload = {"cmd_seq": seq, "road1": _TO_FW[r1], "road2": _TO_FW[r2], "ttl_ms": int(self.cfg.ttl_ms)}
        with self._lock:                                 # noté AVANT l'envoi : l'accusé peut revenir très vite
            self._sent_at[seq] = time.time()
            if len(self._sent_at) > 200:
                for k in sorted(self._sent_at)[:100]:
                    del self._sent_at[k]
        if self.bus.publish(T.LIGHTS_COMMAND, payload, qos=1):
            with self._lock:
                self.state.sent += 1
                if cmd == self._cmd:
                    self._dirty = False
        else:
            with self._lock:
                self._sent_at.pop(seq, None)
                self.state.last_error = "broker MQTT non connecté"
        self._last_sent = time.time()

    def _run(self) -> None:
        while not self._stop.is_set():
            with self._lock:
                dirty = self._dirty
            if dirty or time.time() - self._last_sent >= self.cfg.heartbeat:
                self._publish_now()
            time.sleep(0.05)

    # --- réception -----------------------------------------------------------------------
    def _seen(self) -> None:
        self._last_seen = time.time()
        self.online = True

    def _on_ack(self, topic, data) -> None:
        if not isinstance(data, dict):
            return
        self._seen()
        seq = data.get("cmd_seq")
        with self._lock:
            t0 = self._sent_at.pop(seq, None) if isinstance(seq, int) else None
            if t0 is not None:
                rtt = (time.time() - t0) * 1000.0
                self.state.latency_ms = round(rtt, 1)
                self.bus.qos.record_rtt(rtt)
            code = data.get("code", 200)
            self.state.last_error = "" if code == 200 else f"ESP32 a refusé l'ordre ({code}) : {data.get('error', '')}"
            self.state.failures = 0 if code == 200 else self.state.failures + 1
            self._update_reported(data)

    def _on_state(self, topic, data) -> None:
        if not isinstance(data, dict):
            return
        self._seen()
        with self._lock:
            self.state.firmware_status = data
            self._update_reported(data)

    def _on_online(self, topic, data) -> None:
        self.online = str(data).strip() in ("1", "true", "online")
        if self.online:
            self._last_seen = time.time()
        else:
            self._offline_at = time.time()

    def _update_reported(self, data: dict) -> None:
        if "road1" in data and "road2" in data:
            self.state.reported = (data["road1"], data["road2"])
            r1, r2 = self._swap(*self.state.commanded)
            self.state.in_sync = (data["road1"], data["road2"]) == (_TO_FW[r1], _TO_FW[r2])
