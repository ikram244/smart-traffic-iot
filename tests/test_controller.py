import itertools
from controller.adaptive_controller import AdaptiveController, ApproachMetrics as M, Phase, is_safe_pair
from config.settings import ControllerConfig

CFG = ControllerConfig(min_green=5, max_green=15, yellow=3, all_red=2)


def run(ctl, seq):
    """seq: liste de (a, b) par seconde. Retourne la liste des commandes."""
    return [ctl.step(float(t), a, b) for t, (a, b) in enumerate(seq)]


def test_never_two_conflicting_non_red():
    ctl = AdaptiveController(CFG)
    import random
    rnd = random.Random(1)
    for t in range(3000):
        a = M(queue=rnd.randint(0, 8), count=rnd.randint(0, 10), max_wait=rnd.random() * 60)
        b = M(queue=rnd.randint(0, 8), count=rnd.randint(0, 10), max_wait=rnd.random() * 60)
        cmd = ctl.step(float(t), a, b)
        assert is_safe_pair(cmd.a, cmd.b), cmd


def test_green_always_preceded_by_yellow_then_all_red():
    ctl = AdaptiveController(CFG)
    heavy_a, heavy_b = M(6, 8, 30), M(6, 8, 30)
    cmds = run(ctl, [(heavy_a, heavy_b)] * 400)
    states = [(c.a, c.b) for c in cmds]
    for prev, cur in zip(states, states[1:]):
        # jamais vert -> (rouge,vert) directement, ni vert -> rouge sans jaune
        if prev[0] == "green":
            assert cur[0] in ("green", "yellow") and cur[1] == "red"
        if prev[1] == "green":
            assert cur[1] in ("green", "yellow") and cur[0] == "red"
        if prev[0] == "yellow":
            assert cur[0] in ("yellow", "red") and cur[1] == "red"
        if prev[1] == "yellow":
            assert cur[1] in ("yellow", "red") and cur[0] == "red"


def test_min_green_respected():
    ctl = AdaptiveController(CFG)
    # A n a plus de demande dès le début du vert, B attend : on doit quand même tenir min_green
    cmds = []
    for t in range(60):
        a = M(3, 4, 5) if t < 3 else M(0, 0, 0)
        cmds.append(ctl.step(float(t), a, M(5, 6, 20)))
    greens_a = [i for i, c in enumerate(cmds) if c.phase == Phase.GREEN_A]
    if greens_a:
        first, last = greens_a[0], greens_a[-1]
        assert last - first + 1 >= CFG.min_green


def test_max_green_when_other_waits():
    ctl = AdaptiveController(CFG)
    # A a une demande permanente mais B attend : A ne doit pas dépasser max_green (+1 pas de marge)
    cmds = run(ctl, [(M(5, 6, 2), M(3, 4, 10))] * 200)
    run_len = best = 0
    for c in cmds:
        run_len = run_len + 1 if c.phase == Phase.GREEN_A else 0
        best = max(best, run_len)
    assert best <= CFG.max_green + 1


def test_gap_out_when_no_demand():
    ctl = AdaptiveController(CFG)
    cmds = []
    for t in range(80):
        a = M(0, 0, 0)               # A vide
        b = M(4, 5, 12)              # B demande
        cmds.append(ctl.step(float(t), a, b))
    # B doit obtenir le vert rapidement (on ne donne pas de vert à un axe vide)
    first_b = next(i for i, c in enumerate(cmds) if c.phase == Phase.GREEN_B)
    assert first_b <= CFG.all_red + 2
    assert all(c.phase != Phase.GREEN_A for c in cmds)


def test_more_green_to_heavier_direction():
    ctl = AdaptiveController(CFG)
    cmds = run(ctl, [(M(10, 12, 20), M(1, 1, 3))] * 300)
    ga = sum(c.phase == Phase.GREEN_A for c in cmds)
    gb = sum(c.phase == Phase.GREEN_B for c in cmds)
    assert ga > gb > 0


def test_fail_safe_is_latched_all_red():
    ctl = AdaptiveController(CFG)
    run(ctl, [(M(5, 5, 5), M(0, 0, 0))] * 12)
    cmd = ctl.fail_safe("capteur invalide")
    assert (cmd.a, cmd.b) == ("red", "red") and cmd.phase == Phase.SAFE
    cmd2 = ctl.step(99.0, M(9, 9, 9), M(0, 0, 0))
    assert (cmd2.a, cmd2.b) == ("red", "red")        # verrouillé
    ctl.reset()
    assert not ctl.in_safe_state


def test_exception_goes_safe():
    ctl = AdaptiveController(CFG)
    cmd = ctl.step(0.0, None, None)                    # entrée invalide -> état sûr, pas d exception
    assert cmd.phase == Phase.SAFE and (cmd.a, cmd.b) == ("red", "red")
