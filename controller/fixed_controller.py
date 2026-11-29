"""Contrôleur à temps fixe — UNIQUEMENT pour la comparaison (benchmark) avec l'adaptatif.
Même interface et mêmes phases (vert/jaune/tout-rouge) que AdaptiveController."""
from __future__ import annotations

from config.settings import ControllerConfig
from controller.adaptive_controller import AdaptiveController, ApproachMetrics, Phase, SignalCommand


class FixedTimeController(AdaptiveController):
    def __init__(self, green: float = 25.0, cfg: ControllerConfig | None = None):
        self.green = green
        super().__init__(cfg)

    def _decide(self, a: ApproachMetrics, b: ApproachMetrics) -> SignalCommand:
        c, el, ph = self.cfg, self.now - self.phase_start, self.phase
        if ph in (Phase.GREEN_A, Phase.GREEN_B):
            if el >= self.green:
                return self._to_yellow(f"Temps fixe : {self.green:.0f}s écoulées")
            return self._command(f"Temps fixe : vert {el:.0f}/{self.green:.0f}s")
        if ph in (Phase.YELLOW_A, Phase.YELLOW_B):
            if el >= c.yellow:
                self._enter(Phase.ALL_RED_A_TO_B if ph == Phase.YELLOW_A else Phase.ALL_RED_B_TO_A)
                return self._command("Jaune terminé -> tout-rouge")
            return self._command("Jaune")
        if el < c.all_red:
            return self._command("Tout-rouge")
        self._enter(Phase.GREEN_B if ph == Phase.ALL_RED_A_TO_B else Phase.GREEN_A)
        self.switches += 1
        return self._command("Temps fixe : vert suivant")
