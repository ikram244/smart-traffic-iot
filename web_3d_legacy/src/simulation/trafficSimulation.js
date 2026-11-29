const DEFAULTS = { seed: 12345, arrivalRate1: 0.22, arrivalRate2: 0.2, vehicleLength: 4.5, gap: 2.2, speed: 8, stopPosition: 0, maxVehicles: 160 };

export function createRng(seed = 12345) {
  let state = seed >>> 0;
  return () => { state = (1664525 * state + 1013904223) >>> 0; return state / 4294967296; };
}

export class TrafficSimulation {
  constructor(options = {}) {
    this.config = { ...DEFAULTS, ...options };
    this.reset(this.config.seed);
  }
  reset(seed = this.config.seed) {
    this.rng = createRng(seed); this.time = 0; this.nextId = 1; this.vehicles = [];
    this.totalDeparted = 0; this.totalStops = 0; this.waitingSeconds = { road1: 0, road2: 0 };
    this.maxWaitingSeconds = { road1: 0, road2: 0 }; this.arrivalAcc = { road1: 0, road2: 0 };
    this.lastSignals = { road1: 'red', road2: 'red' }; this.pause = false; this.directionTurn = { road1: 1, road2: 1 };
  }
  setDemand(road1, road2) {
    this.config.arrivalRate1 = Math.max(0, Math.min(1.5, Number(road1) || 0));
    this.config.arrivalRate2 = Math.max(0, Math.min(1.5, Number(road2) || 0));
  }
  setSignals(signals) { this.lastSignals = { road1: signals.road1, road2: signals.road2 }; }
  spawn(road) {
    if (this.vehicles.length >= this.config.maxVehicles) return;
    // Each road is two-way, but each direction has its own half of the road.
    // Alternate directions so traffic appears on both approaches without changing total demand.
    const direction = this.directionTurn[road];
    this.directionTurn[road] *= -1;
    const laneOffset = (this.rng() * 0.24 - 0.12);
    this.vehicles.push({ id: this.nextId++, road, direction, position: direction > 0 ? -45 - this.rng() * 8 : 45 + this.rng() * 8, speed: this.config.speed * (0.8 + this.rng() * 0.35), laneOffset, wait: 0, stopped: false, stops: 0, length: this.config.vehicleLength * (this.rng() < 0.18 ? 1.35 : 1) });
  }
  step(dt, signals = this.lastSignals) {
    if (this.pause) return this.metrics();
    const delta = Math.max(0, Math.min(0.05, dt)); this.time += delta; this.setSignals(signals);
    for (const road of ['road1', 'road2']) {
      this.arrivalAcc[road] += this.config[road === 'road1' ? 'arrivalRate1' : 'arrivalRate2'] * delta;
      while (this.arrivalAcc[road] >= 1) { this.spawn(road); this.arrivalAcc[road] -= 1; }
    }
    for (const road of ['road1', 'road2']) {
      // Keep opposite-direction streams in separate lanes and process each stream from front to back.
      for (const direction of [1, -1]) {
        const list = this.vehicles.filter(v => v.road === road && v.direction === direction)
          .sort((a,b) => direction > 0 ? b.position-a.position : a.position-b.position);
        for (let i=0; i<list.length; i++) {
          const v = list[i]; const leader = list[i-1];
          const followingLimit = leader ? leader.position - direction * (leader.length + this.config.gap) : (direction > 0 ? Infinity : -Infinity);
          const stopLimit = direction > 0 ? -13 : 13;
          let target = v.position + direction * v.speed * delta;
          // Red and amber require stopping before the conflict zone; green permits crossing.
          if (signals[road] !== 'green') {
            if (direction > 0 && v.position < stopLimit && target >= stopLimit) target = stopLimit - 0.02;
            if (direction < 0 && v.position > stopLimit && target <= stopLimit) target = stopLimit + 0.02;
            if (direction > 0 && v.position < stopLimit) target = Math.min(target, stopLimit - 0.02);
            if (direction < 0 && v.position > stopLimit) target = Math.max(target, stopLimit + 0.02);
          }
          if (leader) target = direction > 0 ? Math.min(target, followingLimit) : Math.max(target, followingLimit);
          const wasStopped = v.stopped;
          v.position = direction > 0 ? Math.max(v.position, target) : Math.min(v.position, target);
          v.stopped = Math.abs(v.position - stopLimit) <= 0.15 && signals[road] !== 'green';
          if (v.stopped) { v.wait += delta; this.waitingSeconds[road] += delta; this.maxWaitingSeconds[road] = Math.max(this.maxWaitingSeconds[road], v.wait); }
          if (v.stopped && !wasStopped) v.stops++;
          if ((direction > 0 && v.position > 48) || (direction < 0 && v.position < -48)) { this.totalDeparted++; this.totalStops += v.stops; v.departed = true; }
        }
      }
    }
    this.vehicles = this.vehicles.filter(v => !v.departed);
    return this.metrics();
  }
  metrics() {
    const queues = { road1: 0, road2: 0 };
    const waits = { road1: 0, road2: 0 }; const maxQueueWaits = { road1: 0, road2: 0 };
    for (const v of this.vehicles) if ((v.direction > 0 && v.position <= -10.8 && v.position >= -30) || (v.direction < 0 && v.position >= 10.8 && v.position <= 30)) { queues[v.road]++; waits[v.road] += v.wait; maxQueueWaits[v.road] = Math.max(maxQueueWaits[v.road], v.wait); }
    const allWaits = this.vehicles.map(v => v.wait);
    return { simulationTime: this.time, queue1: queues.road1, queue2: queues.road2, totalVehicles: this.vehicles.length,
      averageWaitingSeconds: allWaits.length ? allWaits.reduce((a,b)=>a+b,0)/allWaits.length : 0,
      maxWaitingSeconds: allWaits.length ? Math.max(...allWaits) : 0, throughput: this.totalDeparted,
      stops: this.totalStops, waitingRoad1: this.waitingSeconds.road1, waitingRoad2: this.waitingSeconds.road2, queueWait1: maxQueueWaits.road1, queueWait2: maxQueueWaits.road2 };
  }
  snapshot() { return { time:this.time, nextId:this.nextId, vehicles:this.vehicles.map(v=>({...v})), departed:this.totalDeparted, stops:this.totalStops }; }
}
