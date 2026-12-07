"""Apprentissage de l'IA des feux DANS le jumeau numérique SUMO (carrefour OpenStreetMap + demande vidéo).

Méthode : apprentissage par renforcement par recherche de politique, méthode de l'entropie croisée (CEM).
  1. on tire une population de réglages autour de la moyenne actuelle ;
  2. chaque réglage pilote une simulation SUMO complète (mêmes arrivées, même graine) ;
  3. récompense = - (véhicules arrêtés aux feux + 0,5 x piétons en attente), moyennée sur la simulation ;
  4. on garde les meilleurs (élite) et on recentre la moyenne sur eux ; on recommence.
Puis on compare, sur d'autres graines : temps fixe, adaptatif (réglage manuel) et IA. Résultat : models/ia_feux.json.
"""
from __future__ import annotations

import json
import random
import statistics
import tempfile
import time
from copy import deepcopy
from pathlib import Path

from config.settings import AppConfig
from controller.ai_controller import MODEL_PATH, PARAM_SPACE, clamp_params
from simulation import runner as R


def _cost(rows: list[dict]) -> float:
    if not rows:
        return 1e9
    s = 0.0
    for r in rows:
        s += r["queue_a"] + r["queue_b"]
        if r["phase"] != "pietons":
            s += 0.5 * r.get("pietons", 0)
    return s / len(rows)


def evaluate(net: Path, tls: str, cfg: AppConfig, kind: str, records, params: dict | None = None,
             seed: int = 1) -> dict:
    """Une simulation SUMO complète, sans affichage. Retourne les indicateurs."""
    c = deepcopy(cfg)
    c.sim.seed, c.sim.gui = seed, False
    model = {"parametres": params} if params else None
    old = R.make_controller
    if kind == "ai":
        from controller.ai_controller import AIController
        R.make_controller = lambda k, cf: AIController(cf.controller, model)
    try:
        with tempfile.TemporaryDirectory() as d:
            res = R.run_headless(Path(net), tls, c, Path(d), "fixed" if kind == "fixed" else "adaptive",
                                 video_records=records)
    finally:
        R.make_controller = old
    rows = res["rows"]
    passed = rows[-1].get("passed_junction", 0) if rows else 0
    stopped = sum(r["queue_a"] + r["queue_b"] for r in rows)          # véhicules·secondes à l'arrêt aux feux
    return {"cout": round(_cost(rows), 3), "vehicules": passed,
            "attente_moy_s": round(stopped / passed, 1) if passed else round(stopped / max(len(rows), 1), 1),
            "file_moy": round(statistics.mean(r["queue_a"] + r["queue_b"] for r in rows), 2) if rows else 0,
            "pietons_attente": round(statistics.mean(r.get("pietons", 0) for r in rows if r["phase"] != "pietons"), 2)
            if any(r["phase"] != "pietons" for r in rows) else 0,
            "changements": res["switches"]}


def train(net: Path, tls: str, cfg: AppConfig, records, iterations: int = 6, population: int = 8,
          elite: int = 3, duration: int = 420, progress=None, rng_seed: int = 7) -> dict:
    rnd = random.Random(rng_seed)
    c = deepcopy(cfg)
    c.sim.duration = duration
    keys = list(PARAM_SPACE)
    base = clamp_params({k: getattr(c.controller, k) for k in keys})       # départ : le réglage manuel
    mu = {k: float(base[k]) for k in keys}
    sd = {k: (PARAM_SPACE[k][1] - PARAM_SPACE[k][0]) / 4 for k in keys}
    best, curve, done, total = (1e9, base), [], 0, iterations * population
    t0 = time.time()
    for it in range(iterations):
        pop = []
        for j in range(population):
            p = clamp_params(mu if j == 0 else {k: rnd.gauss(mu[k], sd[k]) for k in keys})
            cost = evaluate(net, tls, c, "ai", records, p, seed=1)["cout"]
            pop.append((cost, p))
            if cost < best[0]:
                best = (cost, p)
            done += 1
            if progress:
                progress(done / total, f"Itération {it + 1}/{iterations} — réglage {j + 1}/{population} — "
                                       f"meilleur coût {best[0]:.2f}")
        pop.sort(key=lambda x: x[0])
        el = [p for _, p in pop[:elite]]
        mu = {k: statistics.mean(e[k] for e in el) for k in keys}
        sd = {k: max(statistics.pstdev(e[k] for e in el), (PARAM_SPACE[k][1] - PARAM_SPACE[k][0]) / 50) for k in keys}
        curve.append(round(pop[0][0], 3))
    # comparaison sur des graines non vues pendant l'apprentissage
    comp = {}
    for kind in ("fixed", "adaptive", "ai"):
        runs = [evaluate(net, tls, c, kind, records, best[1] if kind == "ai" else None, seed=s) for s in (11, 12)]
        comp[kind] = {k: round(statistics.mean(r[k] for r in runs), 2) for k in runs[0]}
    # garde-fou : si l'IA apprise n'est pas meilleure que le réglage manuel sur ces simulations de test,
    # on garde le réglage manuel (on ne déploie jamais une IA moins bonne)
    note = "IA apprise retenue"
    if comp["ai"]["cout"] > comp["adaptive"]["cout"]:
        best = (best[0], base)
        comp["ai"] = dict(comp["adaptive"])
        note = "aucune amélioration fiable trouvée : l'IA garde le réglage manuel"
    model = {"methode": "recherche de politique par entropie croisée (CEM) dans le jumeau SUMO",
             "parametres": best[1], "reglage_manuel": base, "courbe_apprentissage": curve,
             "comparaison": comp, "reseau": str(net), "feu": tls,
             "demande": "vidéo" if cfg.video.enabled else "flux simulés",
             "duree_simulee_s": duration, "temps_calcul_s": round(time.time() - t0),
             "date": time.strftime("%Y-%m-%d %H:%M"), "note": note}
    MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)
    MODEL_PATH.write_text(json.dumps(model, ensure_ascii=False, indent=2), encoding="utf-8")
    return model
