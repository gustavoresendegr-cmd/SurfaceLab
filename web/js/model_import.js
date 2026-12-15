// SPDX-License-Identifier: AGPL-3.0-or-later
const $=id=>document.getElementById(id),svg=$("canvas"),ns="http://www.w3.org/2000/svg";
let model=null,undo=[],drag=null,calibrated=false;
const roles=["outer","left","right"],status=s=>$("status").textContent=s;
const node=(tag,attrs)=>{const e=document.createElementNS(ns,tag);for(const [k,v] of Object.entries(attrs))e.setAttribute(k,v);return e;};
function bounds(p){const x=p.map(q=>q[0]),y=p.map(q=>q[1]);return {x:Math.min(...x),y:Math.min(...y),w:Math.max(...x)-Math.min(...x),h:Math.max(...y)-Math.min(...y)};}
function valid(m){return m&&roles.every(k=>Array.isArray(m[k])&&m[k].length>=3&&m[k].length<=512&&m[k].every(p=>Array.isArray(p)&&p.length===2&&p.every(v=>typeof v==="number"&&Number.isFinite(v)&&Math.abs(v)<1e6))&&bounds(m[k]).w>0&&bounds(m[k]).h>0);}
function snapshot(){undo.push(JSON.stringify({model,calibrated}));if(undo.length>40)undo.shift();}
function render(){svg.replaceChildren();if(!model)return;const selected=$("role").value,box=svg.viewBox.baseVal,r=Math.max(box.width,box.height)/220;
for(const k of roles){const p=model[k];svg.append(node("polygon",{points:p.map(q=>q.join(",")).join(" "),fill:k==="outer"?"#263e52":"#101b2b",stroke:k===selected?"#ffbc55":"#48c7e8","stroke-width":r*.7}));}
model[selected].forEach((p,i)=>{const e=node("circle",{cx:p[0],cy:p[1],r:r*1.3,fill:"#ffbc55",stroke:"#101b2b","stroke-width":r*.4});e.dataset.index=i;svg.append(e);});
const l=bounds(model.left),rr=bounds(model.right),o=bounds(model.outer),unit=calibrated?"mm":"unidades SVG";
$("measure").textContent="A esquerda: "+l.w.toFixed(2)+" • B: "+l.h.toFixed(2)+" | A direita: "+rr.w.toFixed(2)+" • B: "+rr.h.toFixed(2)+" | DBL (boxing): "+(rr.x-l.x-l.w).toFixed(2)+" | Frontal: "+o.w.toFixed(2)+" "+unit;
}
function fit(){if(!model)return;const b=bounds(roles.flatMap(k=>model[k])),pad=Math.max(b.w,b.h)*.12;svg.setAttribute("viewBox",[b.x-pad,b.y-pad,b.w+2*pad,b.h+2*pad].join(" "));render();}
function load(m,c=false){if(!valid(m))throw Error("Contornos inválidos.");model=m;calibrated=c;undo=[];fit();status(c?"Projeto calibrado carregado.":"Modelo importado. Calibre a escala antes de exportar.");}
function parse(text){const doc=new DOMParser().parseFromString(text,"image/svg+xml");if(doc.querySelector("parsererror")||doc.documentElement.localName!=="svg")throw Error("SVG inválido.");
if(doc.querySelector("[transform],svg svg"))throw Error("Remova transformações e SVGs aninhados antes de importar.");
const els=[...doc.querySelectorAll("path,polygon,ellipse")].filter(e=>!e.closest("defs,clipPath,mask,symbol,pattern"));
if(els.length!==3)throw Error("O SVG deve ter exatamente três contornos separados.");
const paths=els.map(e=>{const tag=e.localName;let g;
if(tag==="path"){const d=e.getAttribute("d")||"";if((d.match(/[mM]/g)||[]).length!==1||!/[zZ]\s*$/.test(d))throw Error("Cada path deve ter um único contorno fechado.");g=node(tag,{d});}
else if(tag==="polygon"){g=node(tag,{points:e.getAttribute("points")||""});}
else{g=node(tag,Object.fromEntries(["cx","cy","rx","ry"].map(k=>[k,e.getAttribute(k)||0])));}
svg.append(g);try{const len=g.getTotalLength();if(!Number.isFinite(len)||len<=0)throw Error("Contorno vazio.");const n=Math.max(32,Math.min(120,Math.ceil(len/2)));return Array.from({length:n},(_,i)=>{const p=g.getPointAtLength(len*i/n);return [p.x,p.y];});}finally{g.remove();}});
paths.sort((a,b)=>bounds(b).w*bounds(b).h-bounds(a).w*bounds(a).h);const outer=paths.shift();paths.sort((a,b)=>bounds(a).x-bounds(b).x);return {outer,left:paths[0],right:paths[1]};}
$("source").onchange=async e=>{try{const f=e.target.files[0];if(!f)return;if(f.size>2e6)throw Error("SVG muito grande.");load(parse(await f.text()));}catch(err){status(err.message);}};
$("role").onchange=render;$("fit").onclick=fit;
svg.addEventListener("pointerdown",e=>{if(!model||e.target.dataset.index===undefined)return;snapshot();drag={role:$("role").value,i:Number(e.target.dataset.index)};svg.setPointerCapture(e.pointerId);});
svg.addEventListener("pointermove",e=>{if(!drag)return;const matrix=svg.getScreenCTM();if(!matrix)return;const p=new DOMPoint(e.clientX,e.clientY).matrixTransform(matrix.inverse());model[drag.role][drag.i]=[p.x,p.y];render();});
for(const ev of ["pointerup","pointercancel","lostpointercapture"])svg.addEventListener(ev,()=>{drag=null;});
$("undo").onclick=()=>{if(!undo.length)return;const d=JSON.parse(undo.pop());model=d.model;calibrated=d.calibrated;fit();};
$("calibrate").onclick=()=>{if(!model)return;const a=Number($("scale").value),w=bounds(model.left).w;if(!Number.isFinite(a)||a<=0||a>200||w<=0){status("Medida inválida.");return;}snapshot();for(const k of roles)model[k]=model[k].map(([x,y])=>[x*a/w,y*a/w]);calibrated=true;fit();status("Escala calibrada pela largura interna esquerda.");};
function download(name,data,type){const u=URL.createObjectURL(new Blob([data],{type}));const a=document.createElement("a");a.href=u;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(u),1000);}
$("save").onclick=()=>{if(model)download("SurfaceLab_contorno.json",JSON.stringify({format:"SurfaceLabContour",version:1,calibrated,model},null,2),"application/json");};
$("project").onchange=async e=>{try{const f=e.target.files[0];if(!f)return;if(f.size>2e6)throw Error("Projeto muito grande.");const d=JSON.parse(await f.text());if(d.format!=="SurfaceLabContour"||d.version!==1)throw Error("Projeto incompatível.");load(d.model,d.calibrated===true);}catch(err){status(err.message);}};
$("export").onclick=()=>{if(!model||!calibrated){status("Calibre o modelo primeiro.");return;}if(!valid(model)){status("Contornos inválidos.");return;}const b=bounds(model.outer);const points=k=>model[k].map(p=>p.map(v=>v.toFixed(4)).join(",")).join(" ");download("SurfaceLab_contorno.svg",'<svg xmlns="http://www.w3.org/2000/svg" width="'+b.w+'mm" height="'+b.h+'mm" viewBox="'+[b.x,b.y,b.w,b.h].join(" ")+'">'+roles.map(k=>'<polygon id="'+k+'" points="'+points(k)+'" fill="none" stroke="black"/>').join("")+'</svg>',"image/svg+xml");status("SVG exportado. Ainda não validado para fabricação.");};
$("example").onclick=()=>{const e=(cx,cy,rx,ry)=>Array.from({length:64},(_,i)=>{const t=i*Math.PI/32;return [cx+rx*Math.cos(t),cy+ry*Math.sin(t)];});load({outer:[[-66,-20],[-60,-25],[-12,-25],[0,-20],[12,-25],[60,-25],[66,-20],[66,14],[60,24],[12,24],[6,5],[-6,5],[-12,24],[-60,24],[-66,14]],left:e(-35,0,26,19),right:e(35,0,26,19)},true);status("Exemplo didático, não destinado à fabricação.");};
