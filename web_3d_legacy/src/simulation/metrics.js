export function summarizeRun(samples = []) {
  if (!samples.length) return { meanQueue: 0, meanWait: 0, throughput: 0, stops: 0 };
  return { meanQueue: samples.reduce((s,x)=>s+x.queue1+x.queue2,0)/samples.length,
    meanWait: samples.reduce((s,x)=>s+x.averageWaitingSeconds,0)/samples.length,
    throughput: samples.at(-1).throughput || 0, stops: samples.at(-1).stops || 0 };
}
export function percentImprovement(baseline, candidate) {
  if (!Number.isFinite(baseline) || baseline <= 0) return null;
  return ((baseline-candidate)/baseline)*100;
}
