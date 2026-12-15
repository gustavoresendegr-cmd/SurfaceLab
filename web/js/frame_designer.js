// SurfaceLab Frame Designer — experimental local CAD interface.
import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
const $=id=>document.getElementById(id);
const labels={
  a:["A — largura interna (mm)","optics",0.5],b:["B — altura interna (mm)","optics",0.5],dbl:["Ponte interna (mm)","optics",0.5],
  rim:["Largura do aro (mm)","structure",0.1],"variable-rim":["Espessura dos aros","structure",1],"rim-top":["Superior (mm)","structure",0.1],"rim-bottom":["Inferior (mm)","structure",0.1],"rim-nasal":["Nasal (mm)","structure",0.1],"rim-temporal":["Temporal (mm)","structure",0.1],depth:["Profundidade (mm)","structure",0.1],
  groove:["Profundidade do canal (mm)","structure",0.05],"groove-height":["Altura do canal (mm)","structure",0.05],
  "bridge-height":["Altura da ponte (mm)","design",0.5],"bridge-y":["Posição vertical da ponte (mm)","design",0.5],
  sag:["Flecha personalizada (mm)","curvature",0.1],base:["Curva base nominal","curvature",0.5],"face-form":["Envolvimento facial (° por lado)","curvature",0.5],shape:["Formato: oval → retangular","design",0.1],style:["Modelo","design",1],"bridge-arch":["Arco da ponte (mm)","design",0.25],
  pads:["Apoios integrados","pads",1],"pad-height":["Altura (mm)","pads",0.5],"pad-width":["Largura (mm)","pads",0.5],"pad-depth":["Profundidade (mm)","pads",0.5],"pad-y":["Posição vertical (mm)","pads",0.5],"pad-angle":["Inclinação (°)","pads",1],"pad-round":["Arredondamento (0–1)","pads",0.1],rounding:["Raio externo (mm)","design",0.05],lug:["Comprimento da charneira (mm)","hinge",0.5],"lug-y":["Posição vertical (mm)","hinge",0.5],"lug-height":["Altura da charneira (mm)","hinge",0.5]
};
let fields={},files=null,busy=false,available=false,timer=null,revision=0,queued=false,lastValues=null;
const scene=new THREE.Scene();scene.background=new THREE.Color(0x080f1c);
const camera=new THREE.PerspectiveCamera(36,1,0.1,3000);
const renderer=new THREE.WebGLRenderer({antialias:true});renderer.setPixelRatio(Math.min(devicePixelRatio,2));$("viewport").append(renderer.domElement);
const controls=new OrbitControls(camera,renderer.domElement);controls.enableDamping=true;
scene.add(new THREE.HemisphereLight(0xffffff,0x405064,2.2));
for(const [x,y,z,p] of [[-60,90,120,3],[90,-45,75,1.8]]){const l=new THREE.DirectionalLight(0xffffff,p);l.position.set(x,y,z);scene.add(l);}
const material=new THREE.MeshStandardMaterial({color:0x33a8c9,roughness:0.5,metalness:0.05});
let mesh=null,center=new THREE.Vector3(),size=140;
function view(dir){camera.up.set(0,Math.abs(dir[1])===1?0:1,Math.abs(dir[1])===1?1:0);const f=Math.tan(camera.fov*Math.PI/360),aspect=Math.max(.2,camera.aspect);const box=mesh?.geometry.boundingBox,dim=box?box.getSize(new THREE.Vector3()):new THREE.Vector3(size,size*.35,10);const frontal=Math.abs(dir[2])===1,top=Math.abs(dir[1])===1;const w=Math.abs(dir[0])===1?dim.z:dim.x,h=top?dim.z:dim.y;const distance=(frontal||top||Math.abs(dir[0])===1)?Math.max(w/(2*f*aspect),h/(2*f))*1.23+dim.z/2:size/(2*f*Math.min(1,aspect))*1.2;camera.position.copy(center).add(new THREE.Vector3(...dir).normalize().multiplyScalar(distance));controls.target.copy(center);controls.update();}
$("fit").onclick=()=>view(camera.position.clone().sub(controls.target).normalize().toArray());$("rear").onclick=()=>view([0,0,-1]);$("frameColor").oninput=e=>material.color.set(e.target.value);
$("topView").onclick=()=>view([0,-1,0]);$("front").onclick=()=>view([0,0,1]);$("side").onclick=()=>view([1,0,0]);$("iso").onclick=()=>view([0.6,0.6,1]);view([0.6,0.6,1]);
new ResizeObserver(()=>{const {clientWidth:w,clientHeight:h}=$("viewport");if(w&&h){renderer.setSize(w,h,false);camera.aspect=w/h;camera.updateProjectionMatrix();}}).observe($("viewport"));
renderer.setAnimationLoop(()=>{controls.update();renderer.render(scene,camera);});
function bytes(b64){return Uint8Array.from(atob(b64),c=>c.charCodeAt(0));}
function showStl(b64){
 const first=!mesh;
 const data=bytes(b64),dv=new DataView(data.buffer),n=dv.getUint32(80,true);
 if(data.length!==84+n*50)throw Error("STL inválido.");
 const positions=new Float32Array(n*9);
 for(let i=0;i<n;i++)for(let j=0;j<9;j++)positions[i*9+j]=dv.getFloat32(84+i*50+12+j*4,true);
 const g=new THREE.BufferGeometry();g.setAttribute("position",new THREE.BufferAttribute(positions,3));g.computeVertexNormals();g.computeBoundingBox();
 if(mesh){scene.remove(mesh);mesh.geometry.dispose();}
 mesh=new THREE.Mesh(g,material);scene.add(mesh);
 g.boundingBox.getCenter(center);const dim=g.boundingBox.getSize(new THREE.Vector3());size=Math.max(dim.x,dim.y,dim.z);if(first)view(["sag","base","face-form"].includes(guideKey)?[0,-1,0]:[0.45,0.55,1]);
 return [dim.x,dim.y,dim.z].map(v=>v.toFixed(2)).join(" × ");
}
async function api(path,options){const r=await fetch(path,options);const j=await r.json();if(!r.ok)throw Error(typeof j.detail==="string"?j.detail:JSON.stringify(j.detail));return j;}
function downloads(on){$("stl").disabled=$("blend").disabled=!on;}
const guides={
 pads:"Apoios integrados na face traseira junto ao nariz.",
 "pad-height":"Extensão vertical do apoio nasal.", "pad-width":"Largura em direção ao nariz, limitada pelo espaço disponível.", "pad-depth":"Projeção traseira do apoio.", "pad-y":"Posição vertical do centro do apoio.", "pad-angle":"Variação da projeção traseira ao longo da altura.", "pad-round":"Perfil de afunilamento dos extremos do apoio.",
 "variable-rim":"Escolha largura uniforme ou independente por região.",
 "rim-top":"Largura acima da abertura, sem alterar o contorno interno.",
 "rim-bottom":"Largura abaixo da abertura.",
 "rim-nasal":"Largura da região próxima ao nariz.",
 "rim-temporal":"Largura da região próxima às charneiras.",
 style:"Modelo do contorno interno. As dimensões A, B e ponte são preservadas.",
 "bridge-arch":"Elevação do centro da ponte, sem deslocar suas conexões com os aros.",
 ed:"ED interno: duas vezes a maior distância entre o centro geométrico e o contorno da abertura, na projeção frontal. Não inclui o canal em V. A linha destaca o raio máximo (ED = 2 × raio).",
 a:"A: maior largura horizontal da abertura interna de cada aro.",
 b:"B: maior altura vertical da abertura interna de cada aro.",
 dbl:"Ponte interna: menor distância horizontal entre as aberturas internas nasais dos dois aros, na vista frontal.",
 rim:"Largura do material ao redor de cada lente.",
 depth:"Profundidade da frente no eixo Z, antes da curvatura.",
 groove:"Profundidade radial do canal interno em V (região interna dos aros).",
 "groove-height":"Altura do canal em V no eixo Z (região interna dos aros).",
 "bridge-height":"Altura vertical da ponte que une os aros.",
 "bridge-y":"Posição vertical da ponte: valores maiores deslocam a ponte para cima.",
 sag:"Flecha parabólica personalizada (modo anterior).",
 base:"Curva esférica nominal por aro, calculada com índice de referência 1,530. Não garante encaixe da lente.",
 "face-form":"Inclinação adicional simétrica por lado, independente da curva base nominal.",
 shape:"Formato dos dois aros: 2 = elipse; valores maiores aproximam o contorno de um retângulo arredondado.",
 rounding:"Arredondamento das bordas externas dos aros.",
 lug:"Comprimento da base lateral da charneira, ainda sem encaixe de dobradiça.",
 "lug-y":"Posição vertical da charneira: zero no centro do aro, positivo para cima e negativo para baixo.",
 "lug-height":"Altura vertical da base da charneira, medida de baixo para cima."
};
let guideKey=null,guideLines=null;
function values(){return Object.fromEntries(Object.keys(fields).map(k=>[k,Number($("p-"+k).value)]));}
const styles={1:[[1,.55228475,.55228475],[1,.55228475,.55228475]],2:[[1,.82,.88],[1,.82,.88]],3:[[1,.91,.96],[1,.64,.63]],4:[[1,.78,.82],[1,.90,.48]],5:[[1,.68,.70],[1,.68,.70]],6:[[1,.42,.28],[1,.92,.91]]};
const styleNames=["Clássico ajustável","Oval","Retangular arredondado","Wayfarer inspirado","Panto inspirado","Quadrado suave","Geométrico suave"];
function bezier(u,[a,b,c]){const v=1-u;return [v**3+3*v*v*u*a+3*v*u*u*c,3*v*v*u*b+3*v*u*u+u**3];}
function profilePoint(t,rx,ry,p){const c=Math.cos(t),s=Math.sin(t);
 if(!p.style)return [Math.sign(c)*Math.abs(c)**(2/p.shape)*rx,Math.sign(s)*Math.abs(s)**(2/p.shape)*ry];
 const [x,y]=bezier(Math.atan2(Math.abs(s),Math.abs(c))/(Math.PI/2),styles[p.style][s>=0?0:1]);
 return [Math.sign(c)*x*rx,Math.sign(s)*y*ry];}
function profileEdge(y,rx,ry,p){const q=Math.min(1,Math.abs(y)/ry);
 if(!p.style)return rx*Math.max(0,1-q**p.shape)**(1/p.shape);
 const c=styles[p.style][y>=0?0:1];let lo=0,hi=1;
 for(let i=0;i<35;i++){const m=(lo+hi)/2;if(bezier(m,c)[1]<q)lo=m;else hi=m;}
 return rx*bezier((lo+hi)/2,c)[0];}
function rimWidth(p,t,side){if(!p["variable-rim"])return p.rim;const c=Math.cos(t)*side,s=Math.sin(t);return c*c*p[c>=0?"rim-temporal":"rim-nasal"]+s*s*p[s>=0?"rim-top":"rim-bottom"];}
function outerPoint(p,t,side){const w=rimWidth(p,t,side);return profilePoint(t,p.a/2+w,p.b/2+w,p);}
function outerEdge(p,y,temporal){const hits=[];let prev=outerPoint(p,0,1);for(let i=1;i<=192;i++){const cur=outerPoint(p,i*Math.PI*2/192,1);if(Math.min(prev[1],cur[1])<=y&&y<=Math.max(prev[1],cur[1])&&Math.abs(cur[1]-prev[1])>1e-10){const f=(y-prev[1])/(cur[1]-prev[1]);hits.push(prev[0]+f*(cur[0]-prev[0]));}prev=cur;}return temporal?Math.max(...hits):-Math.min(...hits);}
function effectiveDiameter(p){
 if(p.style){let best={x:0,y:0,ed:0};for(let i=0;i<2048;i++){const [x,y]=profilePoint(i*Math.PI*2/2048,p.a/2,p.b/2,p);const ed=2*Math.hypot(x,y);if(ed>best.ed)best={x,y,ed};}return best;}
 const a=p.a/2,b=p.b/2,n=p.shape;
 // Exact radial maximum for the symmetric superellipse; ellipse maximum lies on an axis.
 let x,y;
 if(n<=2){x=a>=b?a:0;y=b>a?b:0;}
 else{const ratio=Math.pow(b/a,2/(n-2)); const f=Math.pow(1+Math.pow(ratio,n),-1/n);x=a*f;y=b*ratio*f;}
 return {x,y,ed:2*Math.hypot(x,y)};
}
function syncED(){const p=values(),ed=effectiveDiameter(p).ed;$("edValue").value=Number.isFinite(ed)?ed.toFixed(2).replace(".",",")+" mm":"—";}
function clearGuide(){if(guideLines){scene.remove(guideLines);guideLines.geometry.dispose();guideLines.material.dispose();guideLines=null;}}
function highlight(key){
 guideKey=key;clearGuide();$("guide").textContent=guides[key]||"Passe o mouse ou selecione um parâmetro para localizar sua região.";
 if(!mesh||!lastValues||!key)return;
 const opening=lastValues,p={...opening,a:opening.a+2*opening.groove,b:opening.b+2*opening.groove},c=(p.a+p.dbl-2*p.groove)/2,span=c+p.a/2+(p["variable-rim"]?p["rim-temporal"]:p.rim),pts=[];
 const z=(x,y=0)=>{
 if(p.base<0)return p.sag*(x/span)**2;
 const u=Math.max(-p.a/2,Math.min(Math.abs(x)-c,p.a/2+(p["variable-rim"]?p["rim-temporal"]:p.rim)+p.lug));
 const r=p.base?530/p.base:Infinity,q=u*u+y*y,n=(p.a/2)**2;
 const sag=p.base?q/(r+Math.sqrt(Math.max(0,r*r-q))):0;
 const ref=p.base?n/(r+Math.sqrt(Math.max(0,r*r-n))):0;
 return ref-sag-Math.tan(p["face-form"]*Math.PI/180)*Math.max(0,Math.abs(x)-(p.dbl-2*p.groove)/2);
 };
 function line(x1,y1,z1,x2,y2,z2){pts.push(x1,y1,z1,x2,y2,z2);}
 function contour(rx,ry,level){for(const side of [-1,1]){let prev=null;for(let i=0;i<=120;i++){const [u,y]=profilePoint(i*Math.PI*2/120,rx,ry,p),x=side*c+u;const q=[x,y,level+z(x,y)];if(prev)line(...prev,...q);prev=q;}}}
 const top=(x)=>p.depth+z(x)+0.2;
 if(key==="a"||key==="b"||key==="ed"){
 const rx=opening.a/2,ry=opening.b/2;
 for(const side of [-1,1]){
 const x=side*c;
 if(key==="a"){const y=0;line(x-rx,y,p.depth+z(x-rx,y)+0.3,x+rx,y,p.depth+z(x+rx,y)+0.3);for(const u of [x-rx,x+rx])line(u,-2,top(u),u,2,top(u));}
 else if(key==="b"){line(x,-ry,p.depth+z(x,-ry)+0.3,x,ry,p.depth+z(x,ry)+0.3);for(const y of [-ry,ry])line(x-2,y,p.depth+z(x-2,y)+0.3,x+2,y,p.depth+z(x+2,y)+0.3);}
 else{const d=effectiveDiameter(opening),u=d.x,v=d.y;line(x,0,p.depth+z(x,0)+0.3,x+u,v,p.depth+z(x+u,v)+0.3);}
 }}
 else if(key==="dbl"){
 const x=p.dbl/2,y=0,z0=p.depth+z(x,y)+0.3;
 line(-x,y,z0,x,y,z0);
 for(const v of [-x,x])line(v,-2,z0,v,2,z0);
 }
 else if(key.startsWith("bridge")){
 const y=p["bridge-y"],h=p["bridge-height"]/2;
 const extent=v=>{
 const edge=(rx,ry)=>profileEdge(v,rx,ry,p);
 const inner=c-edge(p.a/2,p.b/2),outer=c-outerEdge(p,v,false);
 return outer+0.55*(inner-outer);
 };
 const level=(x,v)=>p.depth+z(x,v)+0.3;
 for(const v of [y-h,y+h]){const e=extent(v),gap=Math.max(.1,(p.dbl-2*p.groove)/2-(p["variable-rim"]?p["rim-nasal"]:p.rim)-.3);const arch=x=>v+p["bridge-arch"]*Math.max(0,1-(x/gap)**2)**2;for(let i=0;i<80;i++){const x=-e+2*e*i/80,u=-e+2*e*(i+1)/80;line(x,arch(x),level(x,arch(x)),u,arch(u),level(u,arch(u)));}}
 for(const side of [-1,1])for(let i=0;i<32;i++){const v=y-h+2*h*i/32,w=y-h+2*h*(i+1)/32,x=side*extent(v),u=side*extent(w);line(x,v,level(x,v),u,w,level(u,w));}
 }
 else if(["sag","base","face-form"].includes(key)){for(let i=0;i<100;i++){const x=-span+2*span*i/100,u=x+2*span/100;line(x,0,top(x),u,0,top(u));}line(-span,0,p.depth,span,0,p.depth);line(span,0,p.depth,span,0,top(span));}
 else if(["lug","lug-y","lug-height"].includes(key)){
 const y=p["lug-y"],h=p["lug-height"]/2;
 const ys=[y-h,y+h,y];if(y-h<=0&&y+h>=0)ys.push(0);
 const edge=(v,rx,ry)=>c+profileEdge(v,rx,ry,p);
 const outer=v=>c+outerEdge(p,v,true);
 const inner=v=>edge(v,p.a/2,p.b/2);
 const u=outer(y)+p.lug;
 const start=inner(y)+0.45*(outer(y)-inner(y));
 const level=(x,v)=>p.depth+z(x,v)+0.3;
 for(const side of [-1,1]){
  const x=side*start,w=side*u;
  if(key==="lug"){line(x,y,level(x,y),w,y,level(w,y));for(const t of [x,w])line(t,y-1.5,level(t,y-1.5),t,y+1.5,level(t,y+1.5));}
  else if(key==="lug-height"){const t=w+side*2;line(t,y-h,level(w,y-h),t,y+h,level(w,y+h));for(const v of [y-h,y+h])line(w,v,level(w,v),t+side,v,level(w,v));}
  else{const t=w+side*3;line(t,0,level(w,0),t,y,level(w,y));line(x,y,level(x,y),t,y,level(w,y));line(t-1,0,level(w,0),t+1,0,level(w,0));}
 }
 }
 else if(key==="pads"||key.startsWith("pad-")){
 if(p.pads){for(const side of [-1,1]){let prev=null;for(let i=0;i<=40;i++){const t=i/40,y=p["pad-y"]+p["pad-height"]*(t-.5),outer=c-outerEdge(p,y,false),inner=c-profileEdge(y,p.a/2,p.b/2,p),anchor=outer+.48*(inner-outer),reach=Math.min(p["pad-width"],Math.max(.2,anchor-.6)),taper=Math.sin(Math.PI*t)**(.5+1.5*p["pad-round"]),x=side*(anchor-reach*taper/2),depth=Math.max(.3,p["pad-depth"]+Math.tan(p["pad-angle"]*Math.PI/180)*(y-p["pad-y"])),q=[x,y,z(x,y)-depth*taper-.15];if(prev)line(...prev,...q);prev=q;}}}
 }
 else if(key==="depth"){const x=span+5;line(x,0,z(span),x,0,p.depth+z(span));for(const q of [z(span),p.depth+z(span)])line(x-2,0,q,x+2,0,q);}
 else if(key.startsWith("groove")){contour(p.a/2,p.b/2,p.depth/2);contour(p.a/2-p.groove,p.b/2-p.groove,(p.depth+p["groove-height"])/2);}
 else{
 const region={"rim-top":Math.PI/2,"rim-bottom":-Math.PI/2,"rim-nasal":Math.PI,"rim-temporal":0}[key];
 for(const side of [-1,1]){let prev=null;for(let i=0;i<=192;i++){const t=2*Math.PI*i/192,local=side>0?t:Math.PI-t;
 if(region!==undefined&&Math.cos(local-region)<Math.SQRT1_2){prev=null;continue;}
 const [u,y]=outerPoint(p,t,side),x=side*c+u,q=[x,y,p.depth+z(x,y)+.2];if(prev)line(...prev,...q);prev=q;}}
 if(key==="rim"||key==="shape"||key==="style")contour(p.a/2-p.groove,p.b/2-p.groove,p.depth+.2);
 }
 if(pts.length){const g=new THREE.BufferGeometry();g.setAttribute("position",new THREE.Float32BufferAttribute(pts,3));guideLines=new THREE.LineSegments(g,new THREE.LineBasicMaterial({color:0xffbe55,depthTest:false}));guideLines.renderOrder=10;scene.add(guideLines);}
}
// SurfaceLab: persist the working draft independently of explicit project exports.
const draftKey="surfacelab-frame-draft-v1";
function saveDraft(){
 if(!Object.keys(fields).length)return;
 try{
 const params={};for(const k of Object.keys(fields)){const el=$("p-"+k);params[k]=el.value;}
 localStorage.setItem(draftKey,JSON.stringify({params,color:$("frameColor").value,auto:$("auto").checked,savedAt:Date.now()}));
 $("draftStatus").textContent="Rascunho salvo automaticamente neste navegador.";
 }catch(e){$("draftStatus").textContent="Não foi possível salvar o rascunho. Use Salvar projeto.";}
}
function restoreDraft(){
 try{
 const raw=localStorage.getItem(draftKey);if(!raw)return false;
 const d=JSON.parse(raw);if(!d.params||typeof d.params!=="object")return false;
 for(const k of Object.keys(fields)){
 const v=d.params[k],el=$("p-"+k);
 if(typeof v!=="string")continue;
 if(el.tagName==="SELECT"){if([...el.options].some(o=>o.value===v))el.value=v;}
 else if(v===""||Number.isFinite(Number(v)))el.value=v;
 }
 if(/^#[0-9a-f]{6}$/i.test(d.color||"")){$("frameColor").value=d.color;material.color.set(d.color);}
 if(typeof d.auto==="boolean")$("auto").checked=d.auto;
 $("draftStatus").textContent="Último rascunho recuperado deste navegador.";
 return true;
 }catch(e){$("draftStatus").textContent="Não foi possível recuperar o rascunho.";return false;}
}
$("frameColor").addEventListener("input",saveDraft);
window.addEventListener("pagehide",()=>{if(Object.keys(fields).length&&Object.keys(fields).every(k=>$("p-"+k)))saveDraft();});
function schedule(){clearTimeout(timer);if(available&&$("auto").checked&&$("form").checkValidity())timer=setTimeout(()=>run(),450);}
function syncCurve(){const enabled=Number($("p-pads").value)===1;for(const k of ["pad-height","pad-width","pad-depth","pad-y","pad-angle","pad-round"]){const el=$("p-"+k);el.disabled=!enabled;el.closest("label").hidden=!enabled;}const vr=Number($("p-variable-rim").value)===1;for(const k of ["rim","rim-top","rim-bottom","rim-nasal","rim-temporal"]){const el=$("p-"+k),hide=k==="rim"?vr:!vr;el.closest("label").hidden=hide;el.disabled=hide;}const st=Number($("p-style").value);$("p-shape").closest("label").hidden=st!==0;$("p-shape").disabled=st!==0;const b=Number($("p-base").value);$("p-sag").closest("label").hidden=b>=0;$("p-sag").disabled=b>=0;$("p-face-form").closest("label").hidden=b<0;$("p-face-form").disabled=b<0;$("curveInfo").textContent=b<0?"Modo parabólico anterior":b===0?"Raio de referência: infinito":"Raio de referência: "+(530/b).toFixed(2).replace(".",",")+" mm (n = 1,530)";}
function markErrors(keys=[]){for(const k of Object.keys(fields))$("p-"+k).classList.toggle("frame-invalid",keys.includes(k));}
function syncLimits(){const p=values();for(const [key,height] of [["bridge-y","bridge-height"],["lug-y","lug-height"]]){const el=$("p-"+key),[_,lo,hi]=fields[key],lim=Math.max(0,Math.floor((p.b/2-p[height]/2-0.01)*2)/2);el.min=Math.max(lo,-lim);el.max=Math.min(hi,lim);el.classList.toggle("frame-invalid",!el.validity.valid);}}
function invalidate(){saveDraft();syncED();syncCurve();markErrors();syncLimits();revision++;files=null;downloads(false);$("message").textContent="Parâmetros alterados; prévia anterior até a nova geração.";if(!$("form").checkValidity())$("message").textContent="Ajuste os campos destacados ou os limites indicados no controle. O último modelo válido permanece visível.";schedule();}
$("form").addEventListener("input",e=>{if(e.target.id.startsWith("p-"))invalidate();});
$("form").addEventListener("reset",()=>setTimeout(invalidate,0));
$("auto").onchange=()=>{saveDraft();if($("auto").checked&&!files)schedule();else{clearTimeout(timer);queued=false;}};
async function run(){
 clearTimeout(timer);if(!available||!$("form").checkValidity())return;
 if(busy){queued=true;return;}busy=true;queued=false;files=null;downloads(false);$("generate").disabled=true;
 const rev=revision,p=values();$("message").textContent="Atualizando geometria no Blender…";
 try{const j=await api("/api/frame/generate",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(p)});
 if(rev===revision){const dims=showStl(j.stl);lastValues=p;highlight(guideKey);files=j;downloads(true);$("message").textContent="Frente gerada • dimensões externas X × Y × Z: "+dims+" mm • "+(p.base<0?"Flecha personalizada: "+p.sag+" mm":"Base "+p.base+" • Envolvimento: "+p["face-form"]+"° por lado")+". Protótipo experimental.";}}
 catch(err){if(rev===revision){const msg=err.message;markErrors(/Apoio nasal:/.test(msg)?["pad-height","pad-width","pad-y"]: /Ponte:/.test(msg)?["bridge-y","bridge-height"]:/Charneira:/.test(msg)?["lug-y","lug-height"]:/Canal/.test(msg)?["groove","groove-height","depth"]:[]);$("message").textContent=msg+" • Último modelo válido mantido; exportação bloqueada.";}}
 finally{busy=false;$("generate").disabled=!available;if(queued&&$("auto").checked)schedule();}
}
$("form").onsubmit=e=>{e.preventDefault();run();};
for(const type of ["stl","blend"])$(type).onclick=()=>{if(!files)return;const url=URL.createObjectURL(new Blob([bytes(files[type])],{type:"application/octet-stream"}));const a=document.createElement("a");a.href=url;a.download="SurfaceLab_frente."+type;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);};
try{const j=await api("/api/frame/status");fields=j.fields;for(const [k,[def,min,max]] of Object.entries(fields)){const [label,group,step]=labels[k];const l=document.createElement("label");l.textContent=label;const i=document.createElement(["base","style","variable-rim","pads"].includes(k)?"select":"input");i.id="p-"+k;
 if(k==="pads"){["Desativados","Integrados"].forEach((name,v)=>{const o=document.createElement("option");o.value=v;o.textContent=name;o.defaultSelected=v===def;i.append(o);});}
 else if(k==="variable-rim"){["Uniforme","Por região"].forEach((name,v)=>{const o=document.createElement("option");o.value=v;o.textContent=name;o.defaultSelected=v===def;i.append(o);});}
 else if(k==="style"){styleNames.forEach((name,v)=>{const o=document.createElement("option");o.value=v;o.textContent=name;o.defaultSelected=v===def;i.append(o);});}
 else if(k==="base"){for(const v of [0,2,4,4.5,5,6,7,8,9,10,-1]){const o=document.createElement("option");o.value=v;o.textContent=v<0?"Personalizada (flecha)":"Base "+String(v).replace(".",",");o.defaultSelected=v===def;i.append(o);}}
 else{i.type="number";i.min=min;i.max=max;i.step=step;i.defaultValue=def;i.required=true;}l.append(i);$(group).append(l);l.addEventListener("mouseenter",()=>highlight(k));i.addEventListener("focus",()=>highlight(k));i.addEventListener("focus",()=>{if(["sag","base","face-form"].includes(k))view([0,-1,0]);else if(k==="pads"||k.startsWith("pad-"))view([0,0,-1]);});}
 const restored=restoreDraft();syncCurve();syncLimits();syncED();$("saveProject").disabled=$("openProject").disabled=false;$("edValue").addEventListener("focus",()=>highlight("ed"));$("edValue").closest("label").addEventListener("mouseenter",()=>highlight("ed"));available=j.available;$("generate").disabled=!j.available;$("message").textContent=j.available?"Blender localizado. Clique em Gerar armação.":"Blender não localizado. Instale-o ou configure SURFACELAB_BLENDER.";if(available){if(restored){$("message").textContent="Último projeto recuperado. Gerando prévia…";run();}else schedule();}
}catch(e){$("message").textContent=e.message;}

$("saveProject").onclick=()=>{
 const data={format:"SurfaceLabFrame",version:1,params:values(),color:$("frameColor").value};
 const url=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:"application/json"}));
 const a=document.createElement("a");a.href=url;a.download="SurfaceLab_projeto.json";a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
};
$("openProject").onclick=()=>$("projectFile").click();
$("projectFile").onchange=async e=>{
 const f=e.target.files[0];e.target.value="";if(!f)return;
 try{if(f.size>100000)throw Error("Arquivo muito grande.");const j=JSON.parse(await f.text());
 if(j.format!=="SurfaceLabFrame"||j.version!==1||!j.params||typeof j.params!=="object")throw Error("Projeto incompatível.");
 const next={};for(const [k,[def,lo,hi]] of Object.entries(fields)){const v=j.params[k]??def,el=$("p-"+k);if(typeof v!=="number"||!Number.isFinite(v)||v<lo||v>hi||(el.tagName==="SELECT"&&![...el.options].some(o=>Number(o.value)===v)))throw Error("Parâmetro inválido: "+k);next[k]=v;}
 for(const [k,v] of Object.entries(next))$("p-"+k).value=v;
 if(/^#[0-9a-f]{6}$/i.test(j.color||"")){$("frameColor").value=j.color;material.color.set(j.color);}
 invalidate();if(!$("auto").checked)run();
 }catch(err){$("message").textContent=err.message;}
};
