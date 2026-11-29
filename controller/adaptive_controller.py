"""Contrôleur adaptatif déterministe et explicable — UNIQUE source de décision.

Deux groupes de mouvements incompatibles : A et B (deux axes qui se croisent).
Cycle imposé : VERT(g) -> JAUNE(g) -> TOUT-ROUGE -> VERT(autre) -> ...
Le contrôleur ne dépend ni de SUMO ni de l ESP32 : il reçoit des mesures, renvoie une commande.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

from config.settings import ControllerConfig


class Phase(str, Enum):
    GREEN_A = "green_a"
    YELLOW_A = "yellow_a"
    ALL_RED_A_TO_B = "all_red_a_to_b"
    GREEN_B = "green_b"
    YELLOW_B = "yellow_b"
    ALL_RED_B_TO_A = "all_red_b_to_a"
    PEDESTRIANS = "pietons"  # phase piétons : tous les feux voitures au rouge, les piétons traversent
    SAFE = "safe"            # état sûr : tout rouge, verrouillé jusqu à reset()


@dataclass(frozen=True)
class ApproachMetrics:
    """Mesures d un groupe d approches (axe)."""
    queue: int = 0            # véhicules à l arrêt (vitesse < 0.1 m/s)
    count: int = 0            # véhicules présents sur l approche
    max_wait: float = 0.0     # s, attente du véhicule qui attend le plus
    mean_speed: float = 0.0   # m/s


@dataclass(frozen=True)
class SignalCommand:
    """Décision unique envoyée à SUMO ET à l ESP32. Valeurs : green | yellow | red."""
    a: str
    b: str
    phase: Phase
    time_in_phase: float
    reason: str
    sim_time: float = 0.0

    def as_dict(self) -> dict:
        return {"a": self.a, "b": self.b, "phase": self.phase.value,
                "time_in_phase": round(self.time_in_phase, 1), "reason": self.reason,
                "sim_time": round(self.sim_time, 1)}


def is_safe_pair(a: str, b: str) -> bool:
    """Invariant de sécurité : jamais deux mouvements incompatibles non-rouges en même temps."""
    return a == "red" or b == "red"


_SIGNALS = {
    Phase.GREEN_A: ("green", "red"), Phase.YELLOW_A: ("yellow", "red"),
    Phase.ALL_RED_A_TO_B: ("red", "red"), Phase.GREEN_B: ("red", "green"),
    Phase.YELLOW_B: ("red", "yellow"), Phase.ALL_RED_B_TO_A: ("red", "red"),
    Phase.PEDESTRIANS: ("red", "red"), Phase.SAFE: ("red", "red"),
}


class AdaptiveController:
    def __init__(self, cfg: ControllerConfig | None = None):
        self.cfg = cfg or ControllerConfig()
        self.reset()

    # --- état ---------------------------------------------------------------
    def reset(self) -> None:
        # Démarrage sûr : tout-rouge, puis le premier vert part vers l axe le plus demandeur.
        self.phase = Phase.ALL_RED_B_TO_A
        self.phase_start = 0.0
        self.now = 0.0
        self.fault: str | None = None
        self.history: list[dict] = []
        self.switches = 0
        self.pedestrians = 0
        self.ped_phases = 0
        self._ped_end = -1e9          # fin de la dernière phase piétons (pour le délai entre deux phases)
        self._ped_after = Phase.ALL_RED_A_TO_B

    @property
    def in_safe_state(self) -> bool:
        return self.phase == Phase.SAFE

    def fail_safe(self, reason: str) -> SignalCommand:
        """Bascule en tout-rouge verrouillé (erreur capteur, exception, incohérence...)."""
        self.fault = reason
        self._enter(Phase.SAFE)
        return self._command(f"ÉTAT SÛR : {reason}")

    def release(self) -> None:
        """Sortie de l'état sûr (ex. fin d'urgence demandée depuis Node-RED) : on repart par un tout-rouge
        complet de dégagement, puis le cycle normal reprend."""
        if self.phase == Phase.SAFE:
            self.fault = None
            self.phase = Phase.ALL_RED_B_TO_A
            self.phase_start = self.now

    # --- logique ------------------------------------------------------------
    def score(self, m: ApproachMetrics) -> float:
        c = self.cfg
        return c.queue_weight * m.queue + c.count_weight * m.count + c.wait_weight * m.max_wait

    @staticmethod
    def _demand(m: ApproachMetrics) -> bool:
        return m.queue > 0 or m.count > 0

    def _enter(self, phase: Phase) -> None:
        self.phase = phase
        self.phase_start = self.now

    def _command(self, reason: str) -> SignalCommand:
        a, b = _SIGNALS[self.phase]
        assert is_safe_pair(a, b), "violation d invariant de sécurité"
        cmd = SignalCommand(a, b, self.phase, self.now - self.phase_start, reason, self.now)
        self.history.append(cmd.as_dict())
        if len(self.history) > 500:
            del self.history[:100]
        return cmd

    def step(self, now: float, a: ApproachMetrics, b: ApproachMetrics, pedestrians: int = 0) -> SignalCommand:
        """Appelé une fois par pas de simulation. Ne lève jamais : toute erreur -> état sûr.

        pedestrians : piétons en attente vus par la caméra ; à partir de `ped_threshold`, une PHASE PIÉTONS
        est insérée dès que le vert en cours a fait sa durée minimale : jaune, tout-rouge, puis tous les feux
        voitures restent rouges `ped_phase` secondes. Au moins `ped_cooldown` s entre deux phases piétons.
        """
        try:
            self.now = now
            self.pedestrians = int(pedestrians or 0)
            if self.in_safe_state:
                return self._command(f"ÉTAT SÛR maintenu ({self.fault})")
            return self._decide(a, b)
        except Exception as exc:  # pragma: no cover - filet de sécurité
            return self.fail_safe(f"exception contrôleur: {exc!r}")

    def _decide(self, a: ApproachMetrics, b: ApproachMetrics) -> SignalCommand:
        c, el = self.cfg, self.now - self.phase_start
        sa, sb = self.score(a), self.score(b)
        ph = self.phase

        if ph in (Phase.GREEN_A, Phase.GREEN_B):
            cur, oth = (a, b) if ph == Phase.GREEN_A else (b, a)
            scur, soth = (sa, sb) if ph == Phase.GREEN_A else (sb, sa)
            name, other = ("A", "B") if ph == Phase.GREEN_A else ("B", "A")
            if el < c.min_green:
                return self._command(f"Vert {name} maintenu : durée minimale ({el:.0f}/{c.min_green:.0f}s)")
            if self._demand(oth) and el >= c.max_green:
                return self._to_yellow(f"Durée max atteinte ({c.max_green:.0f}s) et {other} attend")
            if self._ped_ready():
                return self._to_yellow(f"{self.pedestrians} piétons attendent : fin du vert {name} pour les laisser traverser")
            if self._demand(oth) and not self._demand(cur):
                return self._to_yellow(f"Plus de demande sur {name} ; {other} attend (file={oth.queue})")
            if self._demand(oth) and soth > scur * c.switch_ratio:
                return self._to_yellow(f"Demande {other} ({soth:.1f}) > {c.switch_ratio}x demande {name} ({scur:.1f})")
            if not self._demand(oth):
                return self._command(f"Vert {name} maintenu : aucune demande sur {other}")
            return self._command(f"Vert {name} prolongé : file={cur.queue}, score {scur:.1f} vs {soth:.1f}")

        if ph in (Phase.YELLOW_A, Phase.YELLOW_B):
            if el >= c.yellow:
                self._enter(Phase.ALL_RED_A_TO_B if ph == Phase.YELLOW_A else Phase.ALL_RED_B_TO_A)
                return self._command("Jaune terminé -> tout-rouge de dégagement")
            return self._command(f"Jaune {el:.0f}/{c.yellow:.0f}s")

        if ph == Phase.PEDESTRIANS:
            if el < c.ped_phase:
                return self._command(f"Phase piétons : feux voitures au rouge, les piétons traversent "
                                     f"({el:.0f}/{c.ped_phase:.0f}s)")
            # fin : on reprend comme après un tout-rouge déjà dégagé (le vert va à l'axe qui attendait)
            self._ped_end = self.now
            self.phase, self.phase_start = self._ped_after, self.now - c.all_red
            return self._command("Fin de la phase piétons -> reprise du cycle")

        # Tout-rouge : on attend le dégagement, puis phase piétons si demandée, sinon vert à l axe retenu.
        if el < c.all_red:
            return self._command(f"Tout-rouge de dégagement {el:.0f}/{c.all_red:.0f}s")
        if self._ped_ready():
            self._ped_after = ph
            self.ped_phases += 1
            self._enter(Phase.PEDESTRIANS)
            return self._command(f"Phase piétons : {self.pedestrians} piétons attendent, tous les feux voitures "
                                 f"au rouge pendant {c.ped_phase:.0f}s")
        last_was_a = ph == Phase.ALL_RED_A_TO_B
        # Équité : on sert d'abord l'axe qui vient d'attendre (l'autre que celui qui vient de passer)
        # s'il a de la demande. L'adaptation porte sur la DURÉE des verts et sur le saut des phases
        # sans demande. Au tout premier vert, on prend le score le plus fort.
        if self._demand(a) and not self._demand(b):
            target = Phase.GREEN_A
        elif self._demand(b) and not self._demand(a):
            target = Phase.GREEN_B
        elif self.switches == 0 and sa != sb:
            target = Phase.GREEN_A if sa > sb else Phase.GREEN_B
        else:
            target = Phase.GREEN_B if last_was_a else Phase.GREEN_A
        self._enter(target)
        self.switches += 1
        n = "A" if target == Phase.GREEN_A else "B"
        return self._command(f"Vert {n} : scores A={sa:.1f} B={sb:.1f} (files A={a.queue}, B={b.queue})")

    def _ped_ready(self) -> bool:
        c = self.cfg
        return self.pedestrians >= c.ped_threshold and self.now - self._ped_end >= c.ped_cooldown

    def _to_yellow(self, reason: str) -> SignalCommand:
        self._enter(Phase.YELLOW_A if self.phase == Phase.GREEN_A else Phase.YELLOW_B)
        return self._command(reason + " -> jaune")
