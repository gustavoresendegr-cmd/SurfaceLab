# SurfaceLab Frame Designer — independent experimental geometry, 2026-12-14.
# SPDX-License-Identifier: AGPL-3.0-or-later
# Run with Blender in background mode. All mesh coordinates and STL values are mm.
import argparse
import math
import struct
import sys
from pathlib import Path
import bpy
import bmesh

def args():
    p = argparse.ArgumentParser()
    p.add_argument("--output", required=True)
    for name, default in [("a",52),("b",40),("dbl",18),("rim",3.5),
                          ("depth",4.5),("groove",0.65),("groove-height",1.5),
                          ("bridge-height",5),("bridge-y",8),("sag",2),("base",-1),("face-form",0),("shape",3),("rounding",0.45),("lug",3),("lug-y",0),("lug-height",6),("style",0),("bridge-arch",1.5),("variable-rim",0),("rim-top",4),("rim-bottom",2.5),("rim-nasal",3),("rim-temporal",4.5),("pads",0),("pad-height",12),("pad-width",4),("pad-depth",3),("pad-y",-3),("pad-angle",12),("pad-round",0.8)]:
        p.add_argument("--"+name, type=float, default=default)
    return p.parse_args(sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else [])

def check(p):
    ranges = {"a":(40,65),"b":(25,55),"dbl":(12,26),"rim":(2.5,6),
              "depth":(3,7),"groove":(0.2,1),"groove_height":(0.6,2.5),
              "bridge_height":(3,8),"bridge_y":(-10,14),"sag":(0,5),"base":(-1,10),"face_form":(0,20),"shape":(2,4),
              "rounding":(0,0.8),"lug":(0,6),"lug_y":(-22,22),"lug_height":(3,10),"style":(0,6),"bridge_arch":(0,4),"variable_rim":(0,1),"rim_top":(2,6),"rim_bottom":(2,6),"rim_nasal":(2,6),"rim_temporal":(2,6),"pads":(0,1),"pad_height":(6,18),"pad_width":(2,6),"pad_depth":(1,5),"pad_y":(-15,10),"pad_angle":(-25,25),"pad_round":(0,1)}
    for k,(lo,hi) in ranges.items():
        v=getattr(p,k)
        if not math.isfinite(v) or not lo<=v<=hi:
            raise ValueError(f"{k}: intervalo experimental {lo}–{hi} mm (shape sem unidade)")
    if p.style != int(p.style):
        raise ValueError("Formato inválido.")
    if p.groove >= min(p.a,p.b)/2 or p.groove_height >= p.depth-0.8:
        raise ValueError("Canal incompatível com a profundidade do aro.")

# Cubic Bezier controls: upper and lower half, from widest point to pole.
# Each pair is (first control x, first control y magnitude, second control x).
STYLE = {
    1: ((1.0,.55228475,.55228475),(1.0,.55228475,.55228475)), # oval
    2: ((1.0,.82,.88),(1.0,.82,.88)), # rounded rectangular
    3: ((1.0,.91,.96),(1.0,.64,.63)), # wayfarer
    4: ((1.0,.78,.82),(1.0,.90,.48)), # panto
    5: ((1.0,.68,.70),(1.0,.68,.70)), # soft square
    6: ((1.0,.42,.28),(1.0,.92,.91)), # inverted / soft geometric
}
def bezier(u, controls):
    a,b,c=controls
    v=1-u
    return (v**3+3*v*v*u*a+3*v*u*u*c,
            3*v*v*u*b+3*v*u*u+u**3)

def xy(t, rx, ry, exponent, style=0):
    c,s=math.cos(t),math.sin(t)
    if not style:
        return (math.copysign(abs(c)**(2/exponent),c)*rx,
                math.copysign(abs(s)**(2/exponent),s)*ry)
    u=math.atan2(abs(s),abs(c))/(math.pi/2)
    x,y=bezier(u,STYLE[int(style)][0 if s>=0 else 1])
    return math.copysign(x,c)*rx,math.copysign(y,s)*ry

def rim_width(p,t,side):
    if not p.variable_rim:
        return p.rim
    c,s=math.cos(t)*side,math.sin(t)
    return c*c*(p.rim_temporal if c>=0 else p.rim_nasal)+s*s*(p.rim_top if s>=0 else p.rim_bottom)

def outer_point(p,t,side,round_inset=0):
    w=rim_width(p,t,side)-round_inset
    return xy(t,p.a/2+w,p.b/2+w,p.shape,p.style)

def make_ring(p, center, name, n=192):
    # A/B describe the widest seat (groove root), not the front opening.
    a,b=p.a/2,p.b/2
    d,g,h=p.depth,p.groove,p.groove_height
    # Traverse closed radial cross-section: inner opening, V seat, outer wall.
    r=min(p.rounding,(d-h)/4,(min(p.rim_top,p.rim_bottom,p.rim_nasal,p.rim_temporal) if p.variable_rim else p.rim)/3)
    profile=[(a-g,b-g,0),(a-g,b-g,(d-h)/2),(a,b,d/2),
             (a-g,b-g,(d+h)/2),(a-g,b-g,d)]
    if r>0:
        for i in range(5):
            t=math.pi/2*(1-i/4)
            profile.append((a+p.rim-r+r*math.cos(t),b+p.rim-r+r*math.cos(t),d-r+r*math.sin(t)))
        for i in range(5):
            t=-math.pi/2*i/4
            profile.append((a+p.rim-r+r*math.cos(t),b+p.rim-r+r*math.cos(t),r+r*math.sin(t)))
    else:
        profile.extend([(a+p.rim,b+p.rim,d),(a+p.rim,b+p.rim,0)])
    verts=[]
    for j,(rx,ry,z) in enumerate(profile):
        for i in range(n):
            t=2*math.pi*i/n
            if j>=5:
                x,y=outer_point(p,t,1 if center>0 else -1,p.a/2+p.rim-rx)
            else:
                x,y=xy(t,rx,ry,p.shape,p.style)
            verts.append((center+x,y,z))
    faces=[]
    for j in range(len(profile)):
        k=(j+1)%len(profile)
        for i in range(n):
            q=(i+1)%n
            faces.append((j*n+i,j*n+q,k*n+q,k*n+i))
    mesh=bpy.data.meshes.new(name)
    mesh.from_pydata(verts,[],faces)
    mesh.update()
    obj=bpy.data.objects.new(name,mesh)
    bpy.context.collection.objects.link(obj)
    bm=bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.recalc_face_normals(bm,faces=list(bm.faces))
    bm.to_mesh(mesh)
    bm.free()
    return obj

def active(obj):
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active=obj

def union(obj, other):
    active(obj)
    mod=obj.modifiers.new("União estrutural","BOOLEAN")
    mod.operation="UNION"
    mod.solver="EXACT"
    mod.object=other
    bpy.ops.object.modifier_apply(modifier=mod.name)
    bpy.data.objects.remove(other,do_unlink=True)

def strip(name, rows, depth):
    # Closed solid with a section at every sampled height.
    verts=[]
    for y,lo,hi in rows:
        verts.extend([(lo,y,0.2),(hi,y,0.2),(hi,y,depth-0.2),(lo,y,depth-0.2)])
    faces=[(3,2,1,0)]
    for i in range(len(rows)-1):
        for j in range(4):
            k=(j+1)%4
            faces.append((4*i+j,4*i+k,4*(i+1)+k,4*(i+1)+j))
    n=4*(len(rows)-1)
    faces.append((n,n+1,n+2,n+3))
    mesh=bpy.data.meshes.new(name)
    mesh.from_pydata(verts,[],faces)
    mesh.update()
    obj=bpy.data.objects.new(name,mesh)
    bpy.context.collection.objects.link(obj)
    bm=bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.recalc_face_normals(bm,faces=list(bm.faces))
    bm.to_mesh(mesh)
    bm.free()
    return obj

def edge(p,y,rx,ry):
    q=min(1,abs(y)/ry)
    if not p.style:
        return rx*max(0,1-q**p.shape)**(1/p.shape)
    controls=STYLE[int(p.style)][0 if y>=0 else 1]
    lo,hi=0.,1.
    for _ in range(35):
        mid=(lo+hi)/2
        if bezier(mid,controls)[1]<q: lo=mid
        else: hi=mid
    return rx*bezier((lo+hi)/2,controls)[0]

def outer_edge(p,y,temporal):
    # Intersect the same sampled outer contour used by the mesh with a
    # horizontal line; avoids a separate approximate attachment geometry.
    hits=[]
    prev=outer_point(p,0,1)
    for i in range(1,193):
        cur=outer_point(p,2*math.pi*i/192,1)
        if min(prev[1],cur[1])<=y<=max(prev[1],cur[1]) and abs(cur[1]-prev[1])>1e-10:
            f=(y-prev[1])/(cur[1]-prev[1])
            hits.append(prev[0]+f*(cur[0]-prev[0]))
        prev=cur
    if not hits:
        raise ValueError("Aro: contorno externo incompatível com a posição.")
    return max(hits) if temporal else -min(hits)

def bridge(p,center):
    y0=p.bridge_y-p.bridge_height/2
    y1=p.bridge_y+p.bridge_height/2
    if max(abs(y0),abs(y1))>=p.b/2:
        raise ValueError("Ponte: reduza a altura ou ajuste a posição vertical para ficar dentro do aro.")
    rows=[]
    for i in range(65):
        y=y0+(y1-y0)*i/64
        inner=center-edge(p,y,p.a/2,p.b/2)
        outer=center-outer_edge(p,y,False)
        if inner-outer<0.8 or inner<=0:
            raise ValueError("Ponte: material insuficiente para união sem invadir o canal.")
        extent=outer+0.55*(inner-outer)
        rows.append((y,-extent,extent))
    obj=strip("Ponte adaptativa",rows,p.depth)
    # Arch rises only inside the free nasal gap; attachment and lens seat
    # remain untouched. Subdivide across X before applying the smooth arch.
    if p.bridge_arch>0:
        bm=bmesh.new()
        bm.from_mesh(obj.data)
        bmesh.ops.subdivide_edges(bm,edges=list(bm.edges),cuts=5,use_grid_fill=True)
        gap=max(0.1,(p.dbl-2*p.groove)/2-(p.rim_nasal if p.variable_rim else p.rim)-0.3)
        for v in bm.verts:
            u=abs(v.co.x)/gap
            if u<1: v.co.y+=p.bridge_arch*(1-u*u)**2
        bmesh.ops.recalc_face_normals(bm,faces=list(bm.faces))
        bm.to_mesh(obj.data)
        bm.free()
        obj.data.update()
    return obj

def lug(p,center,side):
    y0=p.lug_y-p.lug_height/2
    y1=p.lug_y+p.lug_height/2
    if max(abs(y0),abs(y1))>=p.b/2:
        raise ValueError("Charneira: reduza a altura ou ajuste a posição vertical para ficar dentro do aro.")
    rows=[]
    for i in range(49):
        y=y0+(y1-y0)*i/48
        inner=center+edge(p,y,p.a/2,p.b/2)
        outer=center+outer_edge(p,y,True)
        if outer-inner<0.8:
            raise ValueError("Charneira: material insuficiente para união sem invadir o canal.")
        start=inner+0.45*(outer-inner)
        end=outer+p.lug*(0.65+0.35*math.sin(math.pi*i/48)**2)
        rows.append((y,start,end) if side>0 else (y,-end,-start))
    return strip("Charneira adaptativa",rows,p.depth)

def nasal_pad(p,center,side):
    # Rear-facing pad, attached to the nasal rim; positive Z is front.
    # Horizontal sections follow the opening, so no material enters the
    # projected lens aperture or groove. Width extends toward the nose.
    y0=p.pad_y-p.pad_height/2
    y1=p.pad_y+p.pad_height/2
    if max(abs(y0),abs(y1)) >= p.b/2-p.groove:
        raise ValueError("Apoio nasal: reduza a altura ou ajuste a posição vertical.")
    verts=[]
    n,m=40,32
    # Rounded ends are closed by triangle fans. Each elliptical section
    # overlaps the rear rim but stays nasal to the groove root.
    for i in range(1,n):
        t=i/n
        y=y0+(y1-y0)*t
        inner=center-edge(p,y,p.a/2,p.b/2)
        outer=center-outer_edge(p,y,False)
        wall=inner-outer
        if wall<0.9:
            raise ValueError("Apoio nasal: largura nasal insuficiente.")
        taper=math.sin(math.pi*t)**(0.5+1.5*p.pad_round)
        anchor=outer+0.48*wall
        reach=min(p.pad_width, max(0.2,anchor-0.6))
        shift=math.tan(math.radians(p.pad_angle))*(y-p.pad_y)
        depth=max(0.3,p.pad_depth+shift)
        # Preserve a positive overlap with the original rear face.
        xmid=anchor-reach*taper/2
        xr=reach*taper/2+0.22*taper
        zmid=(0.55-depth*taper)/2
        zr=(0.55+depth*taper)/2
        if xmid-xr<0.2 or xmid+xr>inner-0.15:
            raise ValueError("Apoio nasal: largura incompatível com a ponte ou canal.")
        for j in range(m):
            a=2*math.pi*j/m
            verts.append((side*(xmid+xr*math.cos(a)),y,zmid+zr*math.sin(a)))
    faces=[]
    for i in range(n-2):
        for j in range(m):
            k=(j+1)%m
            faces.append((i*m+j,i*m+k,(i+1)*m+k,(i+1)*m+j))
    # Close ends at the anchor inside the rim.
    for y,offset,reverse in [(y0,0,True),(y1,(n-2)*m,False)]:
        outer=center-outer_edge(p,y,False)
        inner=center-edge(p,y,p.a/2,p.b/2)
        idx=len(verts)
        verts.append((side*(outer+0.48*(inner-outer)),y,0.25))
        for j in range(m):
            a,b=offset+j,offset+(j+1)%m
            faces.append((idx,b,a) if reverse else (idx,a,b))
    mesh=bpy.data.meshes.new("Apoio nasal")
    mesh.from_pydata(verts,[],faces)
    mesh.update()
    obj=bpy.data.objects.new("Apoio nasal integrado",mesh)
    bpy.context.collection.objects.link(obj)
    bm=bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.recalc_face_normals(bm,faces=list(bm.faces))
    bm.to_mesh(mesh)
    bm.free()
    return obj

def validate(obj):
    bm=bmesh.new()
    bm.from_mesh(obj.data)
    bmesh.ops.recalc_face_normals(bm,faces=list(bm.faces))
    if not bm.faces or any(not e.is_manifold for e in bm.edges):
        bm.free()
        raise RuntimeError("Malha não estanque; exportação interrompida.")
    unseen=set(bm.verts)
    count=0
    while unseen:
        count+=1
        stack=[unseen.pop()]
        while stack:
            for e in stack.pop().link_edges:
                for v in e.verts:
                    if v in unseen:
                        unseen.remove(v);stack.append(v)
    if count!=1 or bm.calc_volume(signed=True)<=0:
        bm.free()
        raise RuntimeError("Frente desconectada ou volume inválido.")
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()

def stl(obj,path):
    mesh=obj.data
    mesh.calc_loop_triangles()
    with path.open("wb") as f:
        f.write(b"SurfaceLab experimental front - mm".ljust(80,b" "))
        f.write(struct.pack("<I",len(mesh.loop_triangles)))
        for tri in mesh.loop_triangles:
            coords=[obj.matrix_world@mesh.vertices[i].co for i in tri.vertices]
            normal=(coords[1]-coords[0]).cross(coords[2]-coords[0]).normalized()
            f.write(struct.pack("<12fH",*normal,*coords[0],*coords[1],*coords[2],0))

def curved_z(p, x, y):
    # Nominal spherical lens-seat sag plus independent symmetric wrap.
    # x/y remain boxing coordinates (projected dimensions).
    c=(p.a+p.dbl-2*p.groove)/2
    span=c+p.a/2+(p.rim_temporal if p.variable_rim else p.rim)
    if p.base < 0:
        return p.sag*(x/span)**2
    # Use nearest eye centre outside the nasal gap; smoothly blend to the
    # bridge across the gap by holding the radial coordinate at the nasal edge.
    u=max(-p.a/2,min(abs(x)-c,p.a/2+(p.rim_temporal if p.variable_rim else p.rim)+p.lug))
    if abs(x)<(p.dbl-2*p.groove)/2:
        u=-p.a/2
    radius=530/p.base if p.base else math.inf
    q=u*u+y*y
    if q>=radius*radius:
        raise ValueError("Curva base incompatível com as dimensões. Reduza a base ou o aro.")
    sag=q/(radius+math.sqrt(radius*radius-q)) if p.base else 0
    # Centre of the bridge is reference zero; positive Z is front.
    nasal=(p.a/2)**2
    ref=nasal/(radius+math.sqrt(radius*radius-nasal)) if p.base else 0
    return ref-sag-math.tan(math.radians(p.face_form))*max(0,abs(x)-(p.dbl-2*p.groove)/2)

def main():
    p=args()
    check(p)
    # UI A/B are clear opening dimensions. Existing geometry uses groove-root
    # diameters; add two radial groove depths before building the profiles.
    opening_a,opening_b=p.a,p.b
    p.a+=2*p.groove
    p.b+=2*p.groove
    # Reject bridge/endpiece positions beyond the clear opening height.
    if abs(p.bridge_y)+p.bridge_height/2>=opening_b/2:
        raise ValueError("Ponte: reduza a altura ou ajuste a posição vertical para ficar dentro do aro.")
    if p.lug>0 and abs(p.lug_y)+p.lug_height/2>=opening_b/2:
        raise ValueError("Charneira: reduza a altura ou ajuste a posição vertical para ficar dentro do aro.")
    out=Path(p.output).resolve()
    out.mkdir(parents=True,exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.unit_settings.system="METRIC"
    bpy.context.scene.unit_settings.scale_length=0.001
    center=(p.a+p.dbl-2*p.groove)/2
    left=make_ring(p,-center,"Aro esquerdo")
    right=make_ring(p,center,"Aro direito")
    connector=bridge(p,center)
    union(left,connector)
    union(left,right)
    if p.lug>0:
        for side in (-1,1):
            union(left,lug(p,center,side))
    if p.pads:
        for side in (-1,1):
            union(left,nasal_pad(p,center,side))
    left.name="SurfaceLab - frente experimental"
    # A simple parabolic front sag; not an optical base curve or lens surface.
    span=center+p.a/2+p.rim
    for v in left.data.vertices:
        v.co.z+=curved_z(p,v.co.x,v.co.y)
    validate(left)
    active(left)
    for area in bpy.context.screen.areas if bpy.context.screen else []:
        if area.type=="VIEW_3D":
            area.spaces.active.region_3d.view_distance=190
    bpy.ops.wm.save_as_mainfile(filepath=str(out/"SurfaceLab_frente.blend"))
    stl(left,out/"SurfaceLab_frente.stl")
    print("SurfaceLab: frente experimental exportada em",out)
    print("A/B internos:",opening_a,opening_b,"Ponte interna:",p.dbl,"A/B na raiz:",p.a,p.b,"DBL na raiz:",p.dbl-2*p.groove)

if __name__=="__main__":
    main()
