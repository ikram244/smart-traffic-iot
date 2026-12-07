"""Boucle de simulation : (vidéo) -> SUMO (TraCI) -> mesures -> contrôleur -> SUMO + ESP32 (+ MQTT).

SimulationCore  : un pas de la chaîne complète (utilisable en direct ou en test/benchmark).
SimulationRunner: exécute le Core dans un thread (démarrer / pause / reprise / arrêt), pour Streamlit,
                  publie tout sur MQTT et écoute les commandes de Node-RED.
"""
from __future__ import annotations

import threading
import time
import traceback
from collections import deque
from pathlib import Path

from config.settings import AppConfig
from controller.adaptive_controller import AdaptiveController, SignalCommand
from controller.fixed_controller import FixedTimeController
from controller.traffic_metrics import GlobalStats, measure_approach
from esp32.esp32_client import Esp32Worker
from simulation.sumo_manager import SumoManager
from simulation.traci_controller import JunctionTopology, build_topology
from simulation.traffic_generator import generate_routes
from simulation.video_demand import VideoDemand


def make_controller(kind: str, cfg: AppConfig):
    if kind == "fixed":
        return FixedTimeController(25.0, cfg.controller)
    if kind == "ai":
        from controller.ai_controller import AIController
        return AIController(cfg.controller)
    return AdaptiveController(cfg.controller)


class SimulationCore:
    """Un seul contrôleur décide ; SUMO et l'ESP32 reçoivent EXACTEMENT la même commande."""

    def __init__(self, net_file: Path, tls_id: str, cfg: AppConfig, workdir: Path,
                 controller_kind: str = "adaptive", esp32=None,
                 tripinfo: Path | None = None, video_records: list[dict] | None = None, bus=None):
        self.cfg, self.tls_id, self.esp32 = cfg, tls_id, esp32
        self.topo: JunctionTopology = build_topology(net_file, tls_id, cfg.sim.approach_depth)
        workdir = Path(workdir)
        workdir.mkdir(parents=True, exist_ok=True)
        video = cfg.video.enabled
        self.source = "video" if video else "simulee"
        self.routes = generate_routes(net_file, self.topo, workdir / "routes.rou.xml", cfg.sim.duration,
                                      cfg.sim.flow_a, cfg.sim.flow_b, cfg.sim.scenario, with_flows=not video)
        self.demand = VideoDemand(self.routes, cfg.video, video_records, bus, cfg.sim.seed) if video else None
        self.sumo = SumoManager(net_file, self.routes, cfg.sim.step_length, cfg.sim.seed, gui=cfg.sim.gui,
                                tripinfo=tripinfo, view_3d=cfg.sim.gui and cfg.sim.view_3d)
        self.controller = make_controller(controller_kind, cfg)
        self.stats = GlobalStats()
        self.conn = None
        self.last_cmd: SignalCommand | None = None

    def open(self) -> None:
        self.conn = self.sumo.start()
        self.conn.trafficlight.setRedYellowGreenState(self.tls_id, self.topo.all_red())   # départ sûr
        if self.esp32:
            self.esp32.start()
            self.esp32.send("red", "red")

    def apply(self, cmd: SignalCommand) -> str:
        state = self.topo.state_string(cmd.a, cmd.b)
        self.conn.trafficlight.setRedYellowGreenState(self.tls_id, state)
        if self.esp32:
            self.esp32.send(cmd.a, cmd.b)
        return state

    def step(self) -> dict:
        self.conn.simulationStep()
        t = self.conn.simulation.getTime()
        cam = self.demand.step(self.conn, t) if self.demand else None      # vidéo -> véhicules injectés dans SUMO
        ma = measure_approach(self.conn, self.topo.approach_edges["A"])   # mesures du jumeau numérique
        mb = measure_approach(self.conn, self.topo.approach_edges["B"])
        peds = self.demand.pedestrians if self.demand else 0
        if self.demand and self.cfg.video.camera_decides:
            da, db = self.demand.camera_metrics()                         # décision sur ce que voit la caméra
        else:
            da, db = ma, mb
        cmd = self.controller.step(t, da, db, peds)       # <- l'unique décision
        state = self.apply(cmd)                           # <- appliquée à SUMO (et envoyée à l'ESP32)
        g = self.stats.update(self.conn, self.topo.outgoing,
                              self.topo.approach_edges["A"] + self.topo.approach_edges["B"])
        self.last_cmd = cmd
        row = {"t": t, "phase": cmd.phase.value, "sig_a": cmd.a, "sig_b": cmd.b, "sumo_state": state,
               "reason": cmd.reason, "queue_a": ma.queue, "queue_b": mb.queue,
               "count_a": ma.count, "count_b": mb.count, "wait_a": round(ma.max_wait, 1),
               "wait_b": round(mb.max_wait, 1), "speed_a": round(ma.mean_speed, 2),
               "speed_b": round(mb.mean_speed, 2), "pietons": peds, "source": self.source, **g}
        if self.demand:
            row.update({"cam_a": int((cam or {}).get("a_presents", 0)), "cam_b": int((cam or {}).get("b_presents", 0)),
                        "cam_file_a": int((cam or {}).get("a_arret", 0)), "cam_file_b": int((cam or {}).get("b_arret", 0)),
                        "inj_a": self.demand.injected["A"], "inj_b": self.demand.injected["B"]})
        return row

    def finished(self) -> bool:
         return self.conn.simulation.getTime() >= self.cfg.sim.duration

    def close(self) -> None:
        try:
            if self.conn is not None:
                self.conn.trafficlight.setRedYellowGreenState(self.tls_id, self.topo.all_red())
        except Exception:
            pass
        if self.esp32:
            self.esp32.stop()
        self.sumo.close()


def run_headless(net_file: Path, tls_id: str, cfg: AppConfig, workdir: Path, controller_kind: str,
                 max_steps: int | None = None, video_records: list[dict] | None = None) -> dict:
    """Simulation complète sans pacing (tests / benchmark). Retourne un résumé."""
    tripinfo = Path(workdir) / f"tripinfo_{controller_kind}.xml"
    core = SimulationCore(net_file, tls_id, cfg, workdir, controller_kind, None, tripinfo, video_records=video_records)
    core.open()
    rows, steps = [], 0
    try:
        while not core.finished() and (max_steps is None or steps < max_steps):
            rows.append(core.step())
            steps += 1
    finally:
        core.close()
    return {"rows": rows, "tripinfo": tripinfo, "switches": core.controller.switches}


class SimulationRunner:
    """Exécute le Core dans un thread. États : idle | running | paused | finished | error | stopped."""

    def __init__(self, net_file: Path, tls_id: str, cfg: AppConfig, workdir: Path, controller_kind: str = "adaptive",
                 video_records: list[dict] | None = None):
        self.cfg = cfg
        self.bus = None
        self.bus_error = ""
        needs_bus = cfg.mqtt.enabled or (cfg.esp32.enabled and cfg.esp32.transport == "mqtt") or \
            (cfg.video.enabled and cfg.video.live_mqtt)
        if needs_bus:
            from iot.mqtt_bus import MqttBus
            self.bus = MqttBus(cfg.mqtt, "controleur")
            if not self.bus.connect(3.0):
                self.bus_error = self.bus.last_error
                if (cfg.esp32.enabled and cfg.esp32.transport == "mqtt") or (cfg.video.enabled and cfg.video.live_mqtt):
                    self.bus.close()
                    raise ConnectionError(f"MQTT : {self.bus_error}")
        if cfg.esp32.enabled and cfg.esp32.transport == "mqtt":
            from esp32.esp32_mqtt import Esp32MqttLink
            self.esp32 = Esp32MqttLink(cfg.esp32, self.bus)
        else:
            self.esp32 = Esp32Worker(cfg.esp32) if cfg.esp32.enabled else None
        self.core = SimulationCore(net_file, tls_id, cfg, workdir, controller_kind, self.esp32,
                                   video_records=video_records, bus=self.bus)
        self.remote_events: deque = deque(maxlen=50)
        # jumeau vu en 3D : centre du carrefour (coordonnées SUMO) pour exporter les véhicules proches
        try:
            import sumolib
            self._twin_center = sumolib.net.readNet(str(net_file)).getNode(tls_id).getCoord()
        except Exception:
            self._twin_center = None
        if self.bus:
            from iot import topics as T
            self.bus.subscribe(T.COMMANDS, self._on_command)
        self.lock = threading.Lock()
        self._run_flag = threading.Event()
        self._stop_flag = threading.Event()
        self._thread: threading.Thread | None = None
        self.status = "idle"
        self.error = ""
        self.history: deque = deque(maxlen=3000)
        self.decisions: deque = deque(maxlen=200)
        self.last_row: dict | None = None
        self.controller_kind = controller_kind

    # --- commandes -----------------------------------------------------------
    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop_flag.clear()
        self._run_flag.set()
        self.status = "running"
        self._thread = threading.Thread(target=self._loop, name="sumo-runner", daemon=True)
        self._thread.start()

    def pause(self) -> None:
        if self.status == "running":
            self._run_flag.clear()
            self.status = "paused"

    def resume(self) -> None:
        if self.status == "paused":
            self._run_flag.set()
            self.status = "running"

    def stop(self) -> None:
        self._stop_flag.set()
        self._run_flag.set()                  # débloque une éventuelle pause
        if self._thread:
            self._thread.join(timeout=10)
        if self.status not in ("finished", "error"):
            self.status = "stopped"

    @property
    def alive(self) -> bool:
        return bool(self._thread and self._thread.is_alive())

    def emergency(self, on: bool, origin: str = "interface") -> None:
        """Urgence : tout rouge verrouillé (ex. passage d'une ambulance), puis reprise."""
        with self.lock:
            if on:
                self.core.controller.fail_safe(f"urgence demandée ({origin})")
            else:
                self.core.controller.release()
            self.remote_events.append({"t": time.strftime("%H:%M:%S"), "origine": origin,
                                       "action": "urgence" if on else "reprendre"})

    def _on_command(self, topic, data) -> None:
        """Commandes reçues de Node-RED sur carrefour/cmd : {"action": "urgence"|"reprendre"|"pause"|"continuer"}."""
        action = (data.get("action") if isinstance(data, dict) else str(data)).strip().lower()
        if action == "urgence":
            self.emergency(True, "Node-RED")
        elif action == "reprendre":
            self.emergency(False, "Node-RED")
        elif action == "pause":
            self.pause()
            self.remote_events.append({"t": time.strftime("%H:%M:%S"), "origine": "Node-RED", "action": "pause"})
        elif action == "continuer":
            self.resume()
            self.remote_events.append({"t": time.strftime("%H:%M:%S"), "origine": "Node-RED", "action": "continuer"})

    def _publish(self, row: dict) -> None:
        from iot import topics as T
        b = self.bus
        if not (b and b.connected.is_set()):
            return
        b.publish(T.LIGHTS_STATE, {k: row[k] for k in ("t", "phase", "sig_a", "sig_b", "reason", "queue_a", "queue_b",
                                                       "count_a", "count_b", "wait_a", "wait_b", "pietons", "source")}
                  | {"controleur": self.controller_kind})
        if self.core.demand and not self.cfg.video.live_mqtt and self.core.demand.last:
            d = self.core.demand
            b.publish(T.VIDEO_COUNTS, {**d.last, "pietons": d.pedestrians, "pietons_brut": d.pedestrians_raw,
                                       "mode": "relecture"})
        n = int(row["t"])
        if n % 5 == 0:
            b.publish(T.STATS, {k: row[k] for k in ("t", "in_network", "passed_junction", "arrived", "mean_wait_s",
                                                    "departed")})
        if n % 2 == 0:
            b.publish(T.QOS, b.qos.snapshot())

    def _export_twin(self, row: dict) -> None:
        """État du jumeau pour la vue 3D (static/jumeau.json). Jamais bloquant pour la simulation."""
        if self._twin_center is None:
            return
        try:
            from simulation.twin_export import live_state, write_state
            d = self.core.demand
            write_state(live_state(self.core.conn, self._twin_center, 140.0, row, self.controller_kind,
                                   d.pedestrians if d else 0))
        except Exception:
            pass

    # --- thread ---------------------------------------------------------------
    def _loop(self) -> None:
        sim = self.cfg.sim
        period = sim.step_length / max(sim.speed, 0.01)
        try:
            self.core.open()
            while not self._stop_flag.is_set():
                self._run_flag.wait()
                if self._stop_flag.is_set():
                    break
                t0 = time.time()
                with self.lock:
                    row = self.core.step()
                    self._export_twin(row)
                self._publish(row)
                with self.lock:
                    self.history.append(row)
                    if not self.decisions or self.decisions[-1]["phase"] != row["phase"]:
                        self.decisions.append({k: row[k] for k in ("t", "phase", "sig_a", "sig_b", "reason", "queue_a", "queue_b")})
                    self.last_row = row
                if self.core.finished():
                    self.status = "finished"
                    break
                dt = period - (time.time() - t0)
                if dt > 0:
                    time.sleep(dt)
        except Exception as exc:
            self.error = f"{exc.__class__.__name__}: {exc}"
            self.status = "error"
            self.error_trace = traceback.format_exc()
        finally:
            try:
                # filet de sécurité : toute fin de simulation -> tout rouge (SUMO + ESP32)
                if self.esp32:
                    self.esp32.send("red", "red")
            finally:
                self.core.close()
                if self.bus:
                    self.bus.close()

    # --- lecture pour l'interface -----------------------------------------------
    def snapshot(self) -> dict:
        with self.lock:
            hist = list(self.history)
            return {"status": self.status, "error": self.error, "row": self.last_row, "history": hist,
                    "decisions": list(self.decisions), "controller": self.controller_kind,
                    "esp32": self.esp32.snapshot() if self.esp32 else None,
                    "topology": self.core.topo, "duration": self.cfg.sim.duration,
                    "source": self.core.source, "remote_events": list(self.remote_events),
                    "mqtt": (self.bus.status() | {"qos": self.bus.qos.snapshot()}) if self.bus else None,
                    "mqtt_error": self.bus_error,
                    "video": ({"injectes": dict(self.core.demand.injected), "echecs": self.core.demand.failed,
                               "dernier": dict(self.core.demand.last), "direct": self.core.demand.live}
                              if self.core.demand else None)}
