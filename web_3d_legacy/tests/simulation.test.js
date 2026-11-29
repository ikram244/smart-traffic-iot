import test from 'node:test';
import assert from 'node:assert/strict';
import { TrafficSimulation, createRng } from '../src/simulation/trafficSimulation.js';

test('seeded RNG is reproducible',()=>{const a=createRng(99),b=createRng(99);for(let i=0;i<20;i++)assert.equal(a(),b());});
test('simulation resets deterministically',()=>{const a=new TrafficSimulation({seed:7,arrivalRate1:1,arrivalRate2:1});const b=new TrafficSimulation({seed:7,arrivalRate1:1,arrivalRate2:1});for(let i=0;i<100;i++){a.step(.05,{road1:'red',road2:'green'});b.step(.05,{road1:'red',road2:'green'});}assert.deepEqual(a.snapshot(),b.snapshot());});
test('red signal prevents approach vehicles crossing stop line',()=>{const s=new TrafficSimulation({seed:4,arrivalRate1:1.5,arrivalRate2:0});for(let i=0;i<500;i++)s.step(.05,{road1:'red',road2:'red'});assert.ok(s.vehicles.filter(v=>v.road==='road1'&&v.position<5).every(v=>v.position<=4.55));});
test('queue estimates stay nonnegative and bounded by vehicle count',()=>{const s=new TrafficSimulation({seed:1,arrivalRate1:1,arrivalRate2:1});for(let i=0;i<100;i++)s.step(.05,{road1:'red',road2:'red'});const m=s.metrics();assert.ok(m.queue1>=0&&m.queue2>=0);assert.ok(m.queue1+m.queue2<=m.totalVehicles);});
test('pause freezes simulation time',()=>{const s=new TrafficSimulation();s.pause=true;s.step(.05);assert.equal(s.time,0);});

test('each road generates traffic in both separated directions',()=>{const s=new TrafficSimulation({seed:13,arrivalRate1:1.5,arrivalRate2:1.5});for(let i=0;i<200;i++)s.step(.05,{road1:'green',road2:'green'});for(const road of ['road1','road2']){const dirs=new Set(s.vehicles.filter(v=>v.road===road).map(v=>v.direction));assert.ok(dirs.has(1),`${road} should have forward traffic`);assert.ok(dirs.has(-1),`${road} should have return traffic`);}});
test('red signal stops both directional streams before their stop lines',()=>{const s=new TrafficSimulation({seed:18,arrivalRate1:1.5,arrivalRate2:0});for(let i=0;i<700;i++)s.step(.05,{road1:'red',road2:'red'});const road1=s.vehicles.filter(v=>v.road==='road1');assert.ok(road1.filter(v=>v.direction>0&&v.position<0).every(v=>v.position<=-12.9));assert.ok(road1.filter(v=>v.direction<0&&v.position>0).every(v=>v.position>=12.9));});
