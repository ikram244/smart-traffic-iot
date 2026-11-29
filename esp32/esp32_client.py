"""Client HTTP de l'ESP32 + thread d'envoi non bloquant pour la boucle de simulation.

API firmware utilisée (voir docs/api_esp32.md) :
  GET  /api/v1/status            (existant)
  POST /api/v1/mode  {"mode":"remote"}                (mode ajouté au firmware)
  POST /api/v1/signal {"road1":"green|amber|red","road2":...,"ttl_ms":3000}   (ajouté)
Le firmware repasse seul en TOUT-ROUGE si aucune commande n'arrive avant `ttl_ms`.
"""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field

import requests

from config.settings import Esp32Config

_TO_FW = {"green": "green", "yellow": "amber", "red": "red"}   # vocabulaire contrôleur -> firmware


class Esp32Error(RuntimeError):
    pass


class Esp32Client:
    def __init__(self, base_url: str, timeout: float = 0.8):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.session = requests.Session()

    def _req(self, method: str, path: str, **kw) -> dict:
        try:
            r = self.session.request(method, self.base_url + path, timeout=self.timeout, **kw)
        except requests.RequestException as exc:
            raise Esp32Error(f"connexion impossible : {exc.__class__.__name__}") from exc
        try:
            data = r.json()
        except ValueError:
            data = {}
        if r.status_code >= 400:
            raise Esp32Error(f"HTTP {r.status_code} : {data.get('error', r.text[:80])}")
        return data

    def status(self) -> dict:
        return self._req("GET", "/api/v1/status")

    def set_mode(self, mode: str) -> dict:
        return self._req("POST", "/api/v1/mode", json={"mode": mode})

    def set_signal(self, road1: str, road2: str, ttl_ms: int = 3000) -> dict:
        return self._req("POST", "/api/v1/signal",
                         json={"road1": _TO_FW[road1], "road2": _TO_FW[road2], "ttl_ms": int(ttl_ms)})


@dataclass
class Esp32State:
    enabled: bool = False
    connected: bool = False
    in_remote_mode: bool = False
    last_error: str = ""
    last_ok_age: float | None = None
    latency_ms: float | None = None
    commanded: tuple[str, str] = ("red", "red")        # vocabulaire contrôleur (A, B)
    reported: tuple[str, str] | None = None             # ce que l'ESP32 dit afficher (road1, road2)
    in_sync: bool | None = None
    sent: int = 0
    failures: int = 0
    firmware_status: dict = field(default_factory=dict)


class Esp32Worker:
    """Envoie la dernière décision à l'ESP32 depuis un thread (ne bloque jamais SUMO).

    - envoi à chaque changement + battement de coeur (heartbeat) pour alimenter le watchdog du firmware ;
    - reconnexion automatique (remise en mode `remote` si besoin) ;
    - à l'arrêt : commande tout-rouge.
    """

    def __init__(self, cfg: Esp32Config, client: Esp32Client | None = None):
        self.cfg = cfg
        self.client = client or Esp32Client(cfg.base_url, cfg.timeout)
        self.state = Esp32State(enabled=cfg.enabled)
        self._lock = threading.Lock()
        self._cmd = ("red", "red")
        self._dirty = True
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._last_ok = 0.0
        self._last_sent = 0.0
        self._last_poll = 0.0

    # --- API publique (appelée depuis la boucle de simulation) --------------
    def start(self):
        if self._thread is None:
            self._thread = threading.Thread(target=self._run, name="esp32-worker", daemon=True)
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
        time.sleep(0.3)                      # laisse partir la commande tout-rouge
        self._stop.set()

    def snapshot(self) -> Esp32State:
        with self._lock:
            s = Esp32State(**{k: getattr(self.state, k) for k in self.state.__dataclass_fields__})
            s.firmware_status = dict(self.state.firmware_status)
        s.last_ok_age = (time.time() - self._last_ok) if self._last_ok else None
        return s

    # --- thread --------------------------------------------------------------
    def _swap(self, a: str, b: str) -> tuple[str, str]:
        return (b, a) if self.cfg.swap_roads else (a, b)

    def _fail(self, exc: Exception) -> None:
        with self._lock:
            self.state.failures += 1
            self.state.last_error = str(exc)
            if self.state.failures >= 2:
                self.state.connected = False
                self.state.in_remote_mode = False
                self.state.in_sync = None

    def _ok(self, latency: float) -> None:
        self._last_ok = time.time()
        with self._lock:
            self.state.connected, self.state.failures, self.state.last_error = True, 0, ""
            self.state.latency_ms = round(latency * 1000, 1)

    def _ensure_remote(self) -> bool:
        if self.state.in_remote_mode:
            return True
        t0 = time.time()
        try:
            st = self.client.status()
            if st.get("mode") != "remote":
                self.client.set_mode("remote")
            self._ok(time.time() - t0)
            with self._lock:
                self.state.in_remote_mode = True
                self.state.firmware_status = st
            return True
        except Esp32Error as exc:
            self._fail(exc)
            return False

    def _run(self) -> None:
        while not self._stop.is_set() or self._dirty:
            now = time.time()
            if not self.state.in_remote_mode:
                if not self._ensure_remote():
                    if self._stop.is_set():
                        return
                    time.sleep(1.0)               # attente avant nouvelle tentative
                    continue
            with self._lock:
                cmd, dirty = self._cmd, self._dirty
            if dirty or now - self._last_sent >= self.cfg.heartbeat:
                r1, r2 = self._swap(*cmd)
                t0 = time.time()
                try:
                    self.client.set_signal(r1, r2, self.cfg.ttl_ms)
                    self._ok(time.time() - t0)
                    with self._lock:
                        self.state.sent += 1
                        if cmd == self._cmd:
                            self._dirty = False
                    self._last_sent = now
                except Esp32Error as exc:
                    self._fail(exc)
                    self._last_sent = now
                    with self._lock:
                        if "HTTP 409" in str(exc):
                            self._dirty = False         # conflit d'interlock : on attend la prochaine décision
            if now - self._last_poll >= 2.0 and self.state.connected:
                self._last_poll = now
                try:
                    st = self.client.status()
                    with self._lock:
                        self.state.firmware_status = st
                        self.state.reported = (st.get("road1"), st.get("road2"))
                        exp = self._swap(*_fw_pair(self.state.commanded))
                        self.state.in_sync = (st.get("road1"), st.get("road2")) == exp
                        if st.get("mode") != "remote":
                            self.state.in_remote_mode = False
                except Esp32Error as exc:
                    self._fail(exc)
            if self._stop.is_set() and not self._dirty:
                return
            time.sleep(0.1)


def _fw_pair(cmd: tuple[str, str]) -> tuple[str, str]:
    return _TO_FW[cmd[0]], _TO_FW[cmd[1]]
