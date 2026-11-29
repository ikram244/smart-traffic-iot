import * as THREE from 'three';
function material(color,roughness=.9){return new THREE.MeshStandardMaterial({color,roughness});}
function cube(scene,w,h,d,color,x,y,z,roughness=.9){const m=new THREE.Mesh(new THREE.BoxGeometry(w,h,d),material(color,roughness));m.position.set(x,y,z);m.castShadow=true;m.receiveShadow=true;scene.add(m);return m;}
export function buildIntersection(scene){
 const ground=new THREE.Mesh(new THREE.PlaneGeometry(150,150),material(0x7fa477));ground.rotation.x=-Math.PI/2;ground.position.y=-.18;ground.receiveShadow=true;scene.add(ground);
 cube(scene,14,.16,150,0x353b43,0,-.06,0);cube(scene,150,.16,14,0x353b43,0,-.05,0);
 // Raised sidewalks bordering both roads.
 for(const s of [-1,1]){cube(scene,2,.32,150,0xb9b7aa,s*8.2,.02,0);cube(scene,150,.32,2,0xb9b7aa,0,.02,s*8.2);}
 // Dashed lane markings. Each road is divided into two directional halves.
 for(let p=-70;p<=70;p+=6){if(Math.abs(p)>9){cube(scene,.12,.025,2.8,0xf5f1dc,0,.04,p);cube(scene,2.8,.025,.12,0xf5f1dc,p,.04,0);}}
 // Continuous center dividers make the two directions visually distinct.
 cube(scene,.16,.03,150,0xe7d8a0,0,.045,0);
 cube(scene,150,.03,.16,0xe7d8a0,0,.045,0);
 // Stop bars and zebra crossings on all four approaches.
 for(const s of [-1,1]){
  cube(scene,9,.035,.22,0xffffff,0,.05,s*7.1);cube(scene,.22,.035,9,0xffffff,s*7.1,.05,0);
  for(let i=0;i<7;i++){cube(scene,1.0,.03,.34,0xf6f6f0,(i-3)*1.25,.05,s*10.3);cube(scene,.34,.03,1.0,0xf6f6f0,s*10.3,.05,(i-3)*1.25);}
 }
 // Streetlights with arms and simple emissive lamps.
 for(const [x,z] of [[-10,-14],[10,-14],[-14,10],[14,10],[-10,14],[10,14]]){
  const pole=new THREE.Mesh(new THREE.CylinderGeometry(.08,.13,5,8),material(0x444c53));pole.position.set(x,2.5,z);pole.castShadow=true;scene.add(pole);
  const arm=cube(scene,.12,.12,1.2,0x444c53,x,4.7,z+(z<0?.5:-.5));
  const lamp=new THREE.Mesh(new THREE.SphereGeometry(.22,10,8),new THREE.MeshStandardMaterial({color:0xffefb0,emissive:0xffdf83,emissiveIntensity:.8}));lamp.position.set(x,4.6,z+(z<0?1:-1));scene.add(lamp);
 }
 // Procedural low-poly buildings, kept outside the road/sidewalk area.
 const rng=(()=>{let s=781;return()=>{s=(s*1664525+1013904223)>>>0;return s/4294967296;};})();
 for(let gx=-2;gx<=2;gx++)for(let gz=-2;gz<=2;gz++){
  if(Math.abs(gx)<=0&&Math.abs(gz)<=0)continue;
  const x=gx*22+(rng()-.5)*5,z=gz*22+(rng()-.5)*5;if(Math.abs(x)<13||Math.abs(z)<13)continue;
  const w=7+rng()*6,d=7+rng()*6,h=5+rng()*18;const colors=[0xc6cbd0,0xd8c9b6,0x9faeb9,0xd4d9d0,0xb7c4c9];
  cube(scene,w,h,d,colors[Math.floor(rng()*colors.length)],x,h/2-.02,z);
  // Window grid on the road-facing facade.
  const winMat=new THREE.MeshStandardMaterial({color:0x8bc1d7,emissive:0x274a5a,emissiveIntensity:.18,roughness:.35});
  const sideZ=z-Math.sign(z||1)*(d/2+.012);
  for(let yy=1.3;yy<h-1;yy+=2.2)for(let xx=-w/2+1;xx<w/2-0.5;xx+=1.7){const win=new THREE.Mesh(new THREE.BoxGeometry(.8,1.05,.035),winMat);win.position.set(x+xx,yy,sideZ);scene.add(win);}
 }
 // Trees on corners and sidewalk edges.
 for(const [x,z] of [[-12,-12],[12,-12],[-12,12],[12,12],[-18,-5],[18,5],[-5,18],[5,-18]]){
  const trunk=new THREE.Mesh(new THREE.CylinderGeometry(.18,.25,1.7,7),material(0x76563a));trunk.position.set(x,.85,z);scene.add(trunk);
  const crown=new THREE.Mesh(new THREE.IcosahedronGeometry(1.25,1),material(0x36794c));crown.position.set(x,2.15,z);crown.castShadow=true;scene.add(crown);
 }
}
