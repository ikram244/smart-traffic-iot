import '../styles/main.css';
import { mountDashboard } from './ui/dashboard.js';
import { createScene } from './scene/createScene.js';
import { TrafficSimulation } from './simulation/trafficSimulation.js';
import { SCENARIOS } from './simulation/scenarios.js';
import { createCharts } from './ui/charts.js';
import { Esp32Client } from './communication/esp32Client.js';
import { selectAdaptivePlan } from './controller/adaptiveController.js';

const app=mountDashboard(document.querySelector('#app'));
const params=new URLSearchParams(location.search);const espUrl=params.get('esp32')||'';
const client=new Esp32Client(espUrl);const host=document.querySelector('#sceneHost');
const scene=createScene(host);let sim=new TrafficSimulation({seed:SCENARIOS.balanced.seed});
const charts=createCharts(document.querySelector('#queueChart'),document.querySelector('#waitChart'));
let status={mode:'adaptive',phase:'unknown',road1:'red',road2:'red',remaining_ms:0,queue_estimate:{road1:0,road2:0},wifi_connected:false,decision:'Waiting for ESP32'};
let lastFrame=performance.now(),lastPoll=0,lastQueueSend=0,lastChart=0,paused=false,comparisonBusy=false;let ambulanceRoad=null;let ambulanceId=null;
const el=id=>document.getElementById(id);const setMessage=t=>el('uiMessage').textContent=t;
function setConnection(ok,text){el('connectionDot').classList.toggle('online',ok);el('connectionText').textContent=text;el('wifiState').textContent=ok?'Online':'Offline';}
async function pollStatus(){try{status=await client.status();setConnection(true,'ESP32 connected');el('controllerPill').textContent=`Controller: ${status.mode}`;el('phaseValue').textContent=status.phase;el('remainingValue').textContent=(status.remaining_ms/1000).toFixed(1)+' s';el('decisionText').textContent=status.decision||'No decision reported';document.querySelectorAll('[data-mode]').forEach(b=>b.classList.toggle('selected',b.dataset.mode===status.mode));}catch(e){setConnection(false,'ESP32 unavailable');setMessage(`ESP32 connection error: ${e.message}. Check Wi-Fi and the URL.`);}}
async function sendMode(mode){try{await client.mode(mode);await pollStatus();setMessage(`Mode changed to ${mode}.`);}catch(e){setMessage(`Could not change mode: ${e.message}`);}}
document.querySelectorAll('[data-mode]').forEach(b=>b.addEventListener('click',()=>sendMode(b.dataset.mode)));
function setDemand(r1,r2){sim.setDemand(r1,r2);el('rate1Value').textContent=Number(r1).toFixed(2)+' veh/s';el('rate2Value').textContent=Number(r2).toFixed(2)+' veh/s';}
el('rate1').addEventListener('input',e=>setDemand(+e.target.value,+el('rate2').value));el('rate2').addEventListener('input',e=>setDemand(+el('rate1').value,+e.target.value));
el('scenario').addEventListener('change',e=>{const s=SCENARIOS[e.target.value];setDemand(s.road1,s.road2);resetSimulation(s.seed);});
function resetSimulation(seed=12345){sim.reset(seed);setMessage(`Simulation reset with deterministic seed ${seed}.`);}
el('resetBtn').addEventListener('click',()=>resetSimulation(SCENARIOS[el('scenario').value].seed));
async function requestAmbulance(road){ambulanceRoad=road;const v=sim.spawn(road);if(v){v.isAmbulance=true;v.speed=sim.config.speed*1.18;ambulanceId=v.id;}el('ambulanceStatus').textContent=`Ambulance requested on ${road==='road1'?'Road 1':'Road 2'}; requesting ESP32 priority…`;try{await client.ambulance(road==='road1'?1:2);await pollStatus();el('ambulanceStatus').textContent=`Priority request queued for ${road==='road1'?'Road 1':'Road 2'}. The current phase completes before the next green selection.`;setMessage('Virtual ambulance created and priority request sent to ESP32.');}catch(e){el('ambulanceStatus').textContent='Virtual ambulance shown, but ESP32 priority request failed: '+e.message;setMessage('Check the ESP32 connection; priority was not confirmed.');}}
el('ambulance1Btn').addEventListener('click',()=>requestAmbulance('road1'));el('ambulance2Btn').addEventListener('click',()=>requestAmbulance('road2'));el('clearAmbulanceBtn').addEventListener('click',async()=>{ambulanceRoad=null;ambulanceId=null;try{await client.ambulance(0);el('ambulanceStatus').textContent='Ambulance priority request cleared.';}catch(e){el('ambulanceStatus').textContent='Could not clear ESP32 request: '+e.message;} });
el('pauseBtn').addEventListener('click',()=>{paused=!paused;sim.pause=paused;el('pauseBtn').textContent=paused?'Resume simulation':'Pause simulation';});
function updateMetrics(m){el('queue1').textContent=m.queue1;el('queue2').textContent=m.queue2;el('vehicleCount').textContent=m.totalVehicles;el('avgWait').textContent=m.averageWaitingSeconds.toFixed(1)+' s';el('maxWait').textContent=m.maxWaitingSeconds.toFixed(1)+' s';el('throughput').textContent=m.throughput;el('stops').textContent=m.stops;}
async function runComparison(){if(comparisonBusy)return;comparisonBusy=true;el('compareBtn').disabled=true;el('comparisonText').textContent='Running deterministic paired simulations…';
 try{const seed=SCENARIOS[el('scenario').value].seed,r1=+el('rate1').value,r2=+el('rate2').value;const fixed=await evaluateController('fixed',seed,r1,r2);const adaptive=await evaluateController('adaptive',seed,r1,r2);charts.setComparison(fixed.meanWait,adaptive.meanWait);const improvement=fixed.meanWait>0?((fixed.meanWait-adaptive.meanWait)/fixed.meanWait*100):0;el('comparisonText').textContent=`Fixed-time mean waiting: ${fixed.meanWait.toFixed(2)} s; adaptive: ${adaptive.meanWait.toFixed(2)} s; relative change: ${improvement.toFixed(1)}%. Same seed (${seed}), demand and simulated duration (180 s). These are browser simulation results, not measured road performance.`;}catch(e){el('comparisonText').textContent=`Comparison failed: ${e.message}`;}finally{comparisonBusy=false;el('compareBtn').disabled=false;}}
el('compareBtn').addEventListener('click',runComparison);
async function evaluateController(kind,seed,r1,r2){const test=new TrafficSimulation({seed,arrivalRate1:r1,arrivalRate2:r2});let phaseRoad=2,phase='green',phaseLeft=8,amber=2,clear=1,green=8,lastServed=2;const samples=[];let starve1=0,starve2=0;
 for(let t=0;t<180;t+=.05){let signals={road1:'red',road2:'red'};
  if(phase==='green')signals[phaseRoad===1?'road1':'road2']='green';else if(phase==='amber')signals[phaseRoad===1?'road1':'road2']='amber';
  test.step(.05,signals);if(phaseRoad===1&&phase==='green'){starve1=0;starve2+=.05;}else if(phaseRoad===2&&phase==='green'){starve2=0;starve1+=.05;}else{starve1+=.05;starve2+=.05;}phaseLeft-=.05;
  if(phaseLeft<=0){if(phase==='green'){phase='amber';phaseLeft=amber;}else if(phase==='amber'){phase='clear';phaseLeft=clear;}else{if(kind==='fixed'){phaseRoad=phaseRoad===1?2:1;green=8;}else{const m=test.metrics();const plan=selectAdaptivePlan({road1:{queue:m.queue1,waitingSeconds:starve1,arrivalRate:r1},road2:{queue:m.queue2,waitingSeconds:starve2,arrivalRate:r2}},lastServed);phaseRoad=plan.road;green=plan.greenSeconds;}lastServed=phaseRoad;phase='green';phaseLeft=green;}}
  if(Math.round(t*20)%20===0)samples.push(test.metrics());
 }
 return {meanWait:samples.reduce((a,b)=>a+b.averageWaitingSeconds,0)/Math.max(1,samples.length),final:test.metrics()};}
function frame(now){const dt=Math.min((now-lastFrame)/1000,.05);lastFrame=now;const signals={road1:status.road1||'red',road2:status.road2||'red'};const m=sim.step(dt,signals);updateMetrics(m);scene.render(sim,status);
 if(now-lastPoll>500){lastPoll=now;pollStatus();}
 if(now-lastQueueSend>1500){lastQueueSend=now;client.traffic(Math.min(20,m.queue1),Math.min(20,m.queue2),Math.min(60000,Math.round(m.queueWait1*1000)),Math.min(60000,Math.round(m.queueWait2*1000)),Math.round(sim.config.arrivalRate1*1000),Math.round(sim.config.arrivalRate2*1000)).catch(()=>{});}
 if(now-lastChart>1500){lastChart=now;charts.addQueue(Math.floor(sim.time)+'s',m.queue1,m.queue2);}
 requestAnimationFrame(frame);}
setDemand(SCENARIOS.balanced.road1,SCENARIOS.balanced.road2);pollStatus();requestAnimationFrame(frame);
window.addEventListener('beforeunload',()=>{scene.dispose();charts.destroy();});
