// SurfaceLab Frame Designer — experimental local CAD interface.
import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
const $=id=>document.getElementById(id);
const labels={
  a:["Medida A (mm)","optics",0.5],b:["Medida B (mm)","optics",0.5],dbl:["Ponte DBL (mm)","optics",0.5],
  rim:["Largura do aro (mm)","structure",0.1],depth:["Profundidade (mm)","structure",0.1],
  groove:["Profundidade do canal (mm)","structure",0.05],"groove-height":["Altura do canal (mm)","structure",0.05],
  "bridge-height":["Altura da ponte (mm)","design",0.5],"bridge-y":["Posição vertical da ponte (mm)","design",0.5],
  sag:["Flecha frontal (mm)","design",0.1],shape:["Formato: oval → retangular","design",0.1],
  rounding:["Raio externo (mm)","design",0.05],lug:["Talão lateral (mm)","design",0.5]
};
let fields={},files=null,busy=false;
const scene=new THREE.Scene();scene.background=new THREE.Color(0x080f1c);
const camera=new THREE.PerspectiveCamera(36,1,0.1,3000);
const renderer=new THREE.WebGLRenderer({antialias:true});renderer.setPixelRatio(Math.min(devicePixelRatio,2));$("viewport").append(renderer.domElement);
const controls=new OrbitControls(camera,renderer.domElement);controls.enableDamping=true;
scene.add(new THREE.HemisphereLight(0xffffff,0x405064,2.2));
for(const [x,y,z,p] of [[-60,90,120,3],[90,-45,75,1.8]]){const l=new THREE.DirectionalLight(0xffffff,p);l.position.set(x,y,z);scene.add(l);}
const material=new THREE.MeshStandardMaterial({color:0x33a8c9,roughness:0.5,metalness:0.05});
let mesh=null,center=new THREE.Vector3(),size=140;
function view(dir){camera.up.set(0,1,0);camera.position.copy(center).add(new THREE.Vector3(...dir).normalize().multiplyScalar(size*2.2));controls.target.copy(center);controls.update();}
$("front").onclick=()=>view([0,0,1]);$("side").onclick=()=>view([1,0,0]);$("iso").onclick=()=>view([0.6,0.6,1]);view([0.6,0.6,1]);
new ResizeObserver(()=>{const {clientWidth:w,clientHeight:h}=$("viewport");if(w&&h){renderer.setSize(w,h,false);camera.aspect=w/h;camera.updateProjectionMatrix();}}).observe($("viewport"));
renderer.setAnimationLoop(()=>{controls.update();renderer.render(scene,camera);});
function bytes(b64){return Uint8Array.from(atob(b64),c=>c.charCodeAt(0));}
function showStl(b64){
 const data=bytes(b64),dv=new DataView(data.buffer),n=dv.getUint32(80,true);
 if(data.length!==84+n*50)throw Error("STL inválido.");
 const positions=new Float32Array(n*9);
 for(let i=0;i<n;i++)for(let j=0;j<9;j++)positions[i*9+j]=dv.getFloat32(84+i*50+12+j*4,true);
 const g=new THREE.BufferGeometry();g.setAttribute("position",new THREE.BufferAttribute(positions,3));g.computeVertexNormals();g.computeBoundingBox();
 if(mesh){scene.remove(mesh);mesh.geometry.dispose();}
 mesh=new THREE.Mesh(g,material);scene.add(mesh);
 g.boundingBox.getCenter(center);const dim=g.boundingBox.getSize(new THREE.Vector3());size=Math.max(dim.x,dim.y,dim.z);view([0.45,0.55,1]);
 return [dim.x,dim.y,dim.z].map(v=>v.toFixed(2)).join(" × ");
}
async function api(path,options){const r=await fetch(path,options);const j=await r.json();if(!r.ok)throw Error(typeof j.detail==="string"?j.detail:JSON.stringify(j.detail));return j;}
function downloads(on){$("stl").disabled=$("blend").disabled=!on;}
function invalidate(){files=null;downloads(false);if(!busy)$("message").textContent="Parâmetros alterados. Gere novamente para atualizar a prévia e exportar.";}
$("form").addEventListener("input",invalidate);$("form").addEventListener("reset",invalidate);
$("form").onsubmit=async e=>{
 e.preventDefault();if(busy)return;busy=true;files=null;downloads(false);$("generate").disabled=true;
 const values=Object.fromEntries(Object.keys(fields).map(k=>[k,Number($("p-"+k).value)]));
 const inputs=Array.from($("form").querySelectorAll("input,button"));inputs.forEach(i=>i.disabled=true);
 $("message").textContent="Gerando geometria no Blender…";
 try{const j=await api("/api/frame/generate",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(values)});
 const dims=showStl(j.stl);files=j;downloads(true);$("message").textContent="Frente gerada • dimensões externas X × Y × Z: "+dims+" mm. Protótipo experimental; ainda sem validação mecânica ou óptica.";
 }catch(err){$("message").textContent=err.message;}
 finally{busy=false;inputs.forEach(i=>i.disabled=false);}
};
for(const type of ["stl","blend"])$(type).onclick=()=>{if(!files)return;const url=URL.createObjectURL(new Blob([bytes(files[type])],{type:"application/octet-stream"}));const a=document.createElement("a");a.href=url;a.download="SurfaceLab_frente."+type;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);};
try{const j=await api("/api/frame/status");fields=j.fields;for(const [k,[def,min,max]] of Object.entries(fields)){const [label,group,step]=labels[k];const l=document.createElement("label");l.textContent=label;const i=document.createElement("input");i.type="number";i.id="p-"+k;i.min=min;i.max=max;i.step=step;i.defaultValue=def;i.required=true;l.append(i);$(group).append(l);}
 $("generate").disabled=!j.available;$("message").textContent=j.available?"Blender localizado. Clique em Gerar armação.":"Blender não localizado. Instale-o ou configure SURFACELAB_BLENDER.";
}catch(e){$("message").textContent=e.message;}
