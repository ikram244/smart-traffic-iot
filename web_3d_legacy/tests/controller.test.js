import test from 'node:test';
import assert from 'node:assert/strict';
import { chooseRoad, demandScore, greenDurationSeconds, selectAdaptivePlan } from '../src/controller/adaptiveController.js';

test('demand increases with queue and waiting time',()=>{assert.ok(demandScore({queue:8,waitingSeconds:20})>demandScore({queue:2,waitingSeconds:0}));});
test('arrival demand contributes to the demand score',()=>{assert.ok(demandScore({queue:0,waitingSeconds:0,arrivalRate:1.2})>demandScore({queue:0,waitingSeconds:0,arrivalRate:0}));});
test('green duration is clamped to configured bounds',()=>{assert.equal(greenDurationSeconds(0),5);assert.ok(greenDurationSeconds(1e9)<=15);});
test('higher demand normally receives green',()=>{assert.equal(chooseRoad(8,2,2,0,0),1);});
test('fairness overrides demand when a road is near starvation limit',()=>{assert.equal(chooseRoad(20,1,1,0,50),2);});
test('equal demand alternates away from last served road',()=>{assert.equal(chooseRoad(3,3,1),2);});
test('adaptive plan is deterministic and explains decision',()=>{const roads={road1:{queue:8,waitingSeconds:12},road2:{queue:1,waitingSeconds:4}};const a=selectAdaptivePlan(roads,2),b=selectAdaptivePlan(roads,2);assert.deepEqual(a,b);assert.match(a.reason,/Road 1 selected/);});
