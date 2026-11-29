"""Mesures du trafic via TraCI : files d'attente, comptages, attentes, vitesses."""
from __future__ import annotations

from dataclasses import dataclass, field

from controller.adaptive_controller import ApproachMetrics

HALT_SPEED = 0.1   # m/s : en dessous, le véhicule est considéré à l'arrêt


def measure_approach(conn, edge_ids: list[str]) -> ApproachMetrics:
    queue = count = 0
    max_wait, speeds = 0.0, []
    for e in edge_ids:
        vids = conn.edge.getLastStepVehicleIDs(e)
        count += len(vids)
        for v in vids:
            sp = conn.vehicle.getSpeed(v)
            speeds.append(sp)
            if sp < HALT_SPEED:
                queue += 1
                max_wait = max(max_wait, conn.vehicle.getWaitingTime(v))
    return ApproachMetrics(queue=queue, count=count, max_wait=max_wait,
                           mean_speed=(sum(speeds) / len(speeds)) if speeds else 0.0)


@dataclass
class GlobalStats:
    """Statistiques cumulées sur toute la simulation."""
    departed: int = 0
    arrived: int = 0
    passed_junction: int = 0
    _seen_out: set = field(default_factory=set)
    _max_wait: dict = field(default_factory=dict)
    finished_waits: list = field(default_factory=list)

    def update(self, conn, outgoing_edges: list[str], approach_edges: list[str]) -> dict:
        self.departed += conn.simulation.getDepartedNumber()
        for v in conn.simulation.getArrivedIDList():
            self.arrived += 1
            self.finished_waits.append(self._max_wait.pop(v, 0.0))
        for e in approach_edges:
            for v in conn.edge.getLastStepVehicleIDs(e):
                self._max_wait[v] = conn.vehicle.getAccumulatedWaitingTime(v)
        for e in outgoing_edges:
            for v in conn.edge.getLastStepVehicleIDs(e):
                if v not in self._seen_out:
                    self._seen_out.add(v)
                    self.passed_junction += 1
        n = len(self.finished_waits)
        return {"departed": self.departed, "arrived": self.arrived,
                "passed_junction": self.passed_junction,
                "in_network": conn.vehicle.getIDCount(),
                "mean_wait_s": round(sum(self.finished_waits) / n, 2) if n else 0.0}
