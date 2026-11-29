import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { buildIntersection } from './intersection.js';
import { createTrafficLights, updateTrafficLights } from './trafficLights.js';
import { VehicleRenderer } from './vehicles.js';

export function createScene(container) {
  const scene = new THREE.Scene(); scene.background = new THREE.Color(0xa8c6d8); scene.fog = new THREE.Fog(0xa8c6d8, 75, 160);
  const camera = new THREE.PerspectiveCamera(48, container.clientWidth/container.clientHeight, 0.1, 300); camera.position.set(32, 38, 40);
  const renderer = new THREE.WebGLRenderer({ antialias:true, powerPreference:'high-performance' }); renderer.setPixelRatio(Math.min(window.devicePixelRatio||1, 1.75)); renderer.setSize(container.clientWidth,container.clientHeight); renderer.shadowMap.enabled=true; renderer.shadowMap.type=THREE.PCFSoftShadowMap; renderer.outputColorSpace=THREE.SRGBColorSpace; container.appendChild(renderer.domElement);
  const controls = new OrbitControls(camera,renderer.domElement); controls.target.set(0,0,0); controls.enableDamping=true; controls.maxPolarAngle=Math.PI/2.05; controls.minDistance=18; controls.maxDistance=95;
  scene.add(new THREE.HemisphereLight(0xe8f5ff,0x68715d,2.0)); const sun=new THREE.DirectionalLight(0xfff3dc,3); sun.position.set(-25,45,22); sun.castShadow=true; sun.shadow.mapSize.set(1024,1024); scene.add(sun);
  buildIntersection(scene); const lights=createTrafficLights(scene); const vehicles=new VehicleRenderer(scene);
  function resize(){const w=container.clientWidth,h=container.clientHeight;if(!w||!h)return;camera.aspect=w/h;camera.updateProjectionMatrix();renderer.setSize(w,h);}
  const observer=new ResizeObserver(resize);observer.observe(container);
  function render(simulation, status){vehicles.update(simulation.vehicles);updateTrafficLights(lights,status);controls.update();renderer.render(scene,camera);}
  function dispose(){observer.disconnect();controls.dispose();renderer.dispose();container.replaceChildren();}
  return {render,dispose,scene,camera,renderer,vehicles};
}
