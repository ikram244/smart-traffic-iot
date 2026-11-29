
"""Lancement / arrêt de SUMO via TraCI.

La simulation est pilotée exclusivement par Python avec simulationStep().
SUMO-GUI sert uniquement à visualiser la simulation.
"""
from __future__ import annotations

import itertools
import os
from pathlib import Path

import traci

from config.settings import find_sumo_home, sumo_tool

_labels = itertools.count(1)


class SumoManager:
    def __init__(
        self,
        net_file: Path,
        route_file: Path,
        step_length: float = 1.0,
        seed: int = 42,
        gui: bool = False,
        tripinfo: Path | None = None,
        view_3d: bool = False,
    ):
        self.net_file = Path(net_file)
        self.route_file = Path(route_file)
        self.step_length = step_length
        self.seed = seed
        self.gui = gui
        self.view_3d = view_3d
        self.tripinfo = tripinfo

        self.label = f"sumo{next(_labels)}"
        self.conn = None

    def command(self) -> list[str]:
        cmd = [
            sumo_tool("sumo-gui" if self.gui else "sumo"),
            "-n", str(self.net_file),
            "-r", str(self.route_file),
            "--step-length", str(self.step_length),
            "--seed", str(self.seed),
            "--no-step-log", "true",
            "--no-warnings", "true",
            "--waiting-time-memory", "3600",
            "--time-to-teleport", "-1",
        ]

        # IMPORTANT :
        # Ne pas ajouter --start true.
        # Python doit être le seul à faire avancer la simulation
        # grâce aux appels TraCI simulationStep().

        if not self.gui:
            cmd += ["--quit-on-end", "true"]
        elif self.view_3d:
            cmd += ["--osg-view", "true"]      # vue 3D OpenSceneGraph (SUMO « extra » uniquement)

        if self.tripinfo:
            cmd += ["--tripinfo-output", str(self.tripinfo)]

        return cmd

    def start(self):
        home = find_sumo_home()

        if home:
            os.environ.setdefault("SUMO_HOME", home)

        traci.start(self.command(), label=self.label)
        self.conn = traci.getConnection(self.label)

        return self.conn

    def close(self) -> None:
        if self.conn is not None:
            try:
                self.conn.close()
            except Exception:
                pass
            finally:
                self.conn = None
