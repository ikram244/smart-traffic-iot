export const DEFAULTS = Object.freeze({
  minGreenSeconds: 5, maxGreenSeconds: 15, amberSeconds: 2, allRedSeconds: 1,
  queueWeight: 1, waitingWeight: 0.5, arrivalWeight: 2, waitNormalizationSeconds: 60, starvationSeconds: 45
});

export function demandScore({ queue = 0, waitingSeconds = 0, arrivalRate = 0 }, cfg = DEFAULTS) {
  const q = Math.max(0, Number(queue) || 0);
  const normalizedWait = Math.min(Math.max(0, Number(waitingSeconds) || 0), cfg.waitNormalizationSeconds) / cfg.waitNormalizationSeconds;
  const normalizedArrival = Math.min(Math.max(0, Number(arrivalRate) || 0), 1.5);
  return cfg.queueWeight * q + cfg.waitingWeight * normalizedWait * 10 + cfg.arrivalWeight * normalizedArrival;
}

export function chooseRoad(d1, d2, lastServed = 2, wait1 = 0, wait2 = 0, cfg = DEFAULTS) {
  if (wait1 >= cfg.starvationSeconds && wait2 < cfg.starvationSeconds) return 1;
  if (wait2 >= cfg.starvationSeconds && wait1 < cfg.starvationSeconds) return 2;
  if (Math.abs(d1 - d2) < 1e-9) return lastServed === 1 ? 2 : 1;
  return d1 > d2 ? 1 : 2;
}

export function greenDurationSeconds(score, cfg = DEFAULTS) {
  // Score is dimensionless; saturation maps demand monotonically into [min,max].
  const ratio = Math.max(0, score) / (Math.max(0, score) + 6);
  return Math.round((cfg.minGreenSeconds + ratio * (cfg.maxGreenSeconds - cfg.minGreenSeconds)) * 10) / 10;
}

export function selectAdaptivePlan(roads, lastServed = 2, cfg = DEFAULTS) {
  const s1 = demandScore(roads.road1, cfg), s2 = demandScore(roads.road2, cfg);
  const selected = chooseRoad(s1, s2, lastServed, roads.road1.waitingSeconds, roads.road2.waitingSeconds, cfg);
  const score = selected === 1 ? s1 : s2;
  return { road: selected, score, greenSeconds: greenDurationSeconds(score, cfg), reason: `Road ${selected} selected (scores R1=${s1.toFixed(2)}, R2=${s2.toFixed(2)})` };
}
