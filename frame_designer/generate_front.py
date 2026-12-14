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
                          ("bridge-height",5),("bridge-y",8),("sag",2),("base",-1),("face-form",0),("shape",3),("rounding",0.45),("lug",3),("lug-y",0),("lug-height",6)]:
        p.add_argument("--"+name, type=float, default=default)
    return p.parse_args(sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else [])

def check(p):
    ranges = {"a":(40,65),"b":(25,55),"dbl":(12,26),"rim":(2.5,6),
              "depth":(3,7),"groove":(0.2,1),"groove_height":(0.6,2.5),
              "bridge_height":(3,8),"bridge_y":(-10,14),"sag":(0,5),"base":(-1,10),"face_form":(0,20),"shape":(2,4),
              "rounding":(0,0.8),"lug":(0,6),"lug_y":(-22,22),"lug_height":(3,10)}
    for k,(lo,hi) in ranges.items():
        v=getattr(p,k)
        if not math.isfinite(v) or not lo<=v<=hi:
            raise ValueError(f"{k}: intervalo experimental {lo}–{hi} mm (shape sem unidade)")
    if p.groove >= min(p.a,p.b)/2 or p.groove_height >= p.depth-0.8:
        raise ValueError("Canal incompatível com a profundidade do aro.")

def xy(t, rx, ry, exponent):
    c,s=math.cos(t),math.sin(t)
    return (math.copysign(abs(c)**(2/exponent),c)*rx,
            math.copysign(abs(s)**(2/exponent),s)*ry)

def make_ring(p, center, name, n=192):
    # A/B describe the widest seat (groove root), not the front opening.
    a,b=p.a/2,p.b/2
    d,g,h=p.depth,p.groove,p.groove_height
    # Traverse closed radial cross-section: inner opening, V seat, outer wall.
    r=min(p.rounding,(d-h)/4,p.rim/3)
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
    for rx,ry,z in profile:
        for i in range(n):
            x,y=xy(2*math.pi*i/n,rx,ry,p.shape)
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

def bridge(p, center):
    ys=[p.bridge_y-p.bridge_height/2,p.bridge_y+p.bridge_height/2]
    if ys[0]<=-p.b/2 or ys[1]>=p.b/2:
        raise ValueError("Ponte fora do intervalo útil do aro.")
    if ys[0]<=0<=ys[1]: ys.append(0)
    def edge(y,rx,ry):
        return center-rx*(1-abs(y/ry)**p.shape)**(1/p.shape)
    outer=max(edge(y,p.a/2+p.rim,p.b/2+p.rim) for y in ys)
    inner=min(edge(y,p.a/2,p.b/2) for y in ys)
    if inner-outer<0.6:
        raise ValueError("Ponte não cabe sem invadir o canal: altere altura ou posição.")
    extent=(inner+outer)/2
    bpy.ops.mesh.primitive_cube_add(size=1,location=(0,p.bridge_y,p.depth/2))
    obj=bpy.context.object
    obj.name="Ponte"
    obj.dimensions=(2*extent,p.bridge_height,p.depth-0.4)
    bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
    bevel=obj.modifiers.new("Ponte arredondada","BEVEL")
    bevel.width=min(0.7,p.bridge_height/5)
    bevel.segments=4
    bpy.ops.object.modifier_apply(modifier=bevel.name)
    return obj

def lug(p,center,side):
    # Solid endpiece blank; vertical position measured from the boxing centre.
    y0=p.lug_y-p.lug_height/2
    y1=p.lug_y+p.lug_height/2
    if max(abs(y0),abs(y1))>=p.b/2:
        raise ValueError("Charneira fora da altura útil do aro. Ajuste a posição ou altura.")
    def edge(y,rx,ry):
        return center+rx*(1-(abs(y)/ry)**p.shape)**(1/p.shape)
    # Follow the local outer contour, not the widest point of the frame.
    # A constant inner edge must overlap the rim without invading the lens seat.
    ys=[y0,y1,p.lug_y]+([0] if y0<=0<=y1 else [])
    inner=max(edge(y,p.a/2,p.b/2) for y in ys)
    outer_min=min(edge(y,p.a/2+p.rim,p.b/2+p.rim) for y in ys)
    outer_max=max(edge(y,p.a/2+p.rim,p.b/2+p.rim) for y in ys)
    if outer_min-inner<0.7:
        raise ValueError("Charneira não cabe nesta posição sem invadir o canal. Reduza a altura ou aproxime do centro.")
    start=(inner+outer_min)/2
    end=outer_max+p.lug
    bpy.ops.mesh.primitive_cube_add(size=1,location=(side*(start+end)/2,p.lug_y,p.depth/2))
    obj=bpy.context.object
    obj.name="Charneira - base sólida"
    obj.dimensions=(end-start,p.lug_height,p.depth-0.4)
    bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
    mod=obj.modifiers.new("Charneira arredondada","BEVEL")
    mod.width=min(0.35,(outer_min-inner)/5)
    mod.segments=4
    bpy.ops.object.modifier_apply(modifier=mod.name)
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
    c=(p.a+p.dbl)/2
    span=c+p.a/2+p.rim
    if p.base < 0:
        return p.sag*(x/span)**2
    # Use nearest eye centre outside the nasal gap; smoothly blend to the
    # bridge across the gap by holding the radial coordinate at the nasal edge.
    u=max(-p.a/2,min(abs(x)-c,p.a/2+p.rim+p.lug))
    if abs(x)<p.dbl/2:
        u=-p.a/2
    radius=530/p.base if p.base else math.inf
    q=u*u+y*y
    if q>=radius*radius:
        raise ValueError("Curva base incompatível com as dimensões. Reduza a base ou o aro.")
    sag=q/(radius+math.sqrt(radius*radius-q)) if p.base else 0
    # Centre of the bridge is reference zero; positive Z is front.
    nasal=(p.a/2)**2
    ref=nasal/(radius+math.sqrt(radius*radius-nasal)) if p.base else 0
    return ref-sag-math.tan(math.radians(p.face_form))*max(0,abs(x)-p.dbl/2)

def main():
    p=args()
    check(p)
    out=Path(p.output).resolve()
    out.mkdir(parents=True,exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.unit_settings.system="METRIC"
    bpy.context.scene.unit_settings.scale_length=0.001
    center=(p.a+p.dbl)/2
    left=make_ring(p,-center,"Aro esquerdo")
    right=make_ring(p,center,"Aro direito")
    connector=bridge(p,center)
    union(left,connector)
    union(left,right)
    if p.lug>0:
        for side in (-1,1):
            union(left,lug(p,center,side))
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
    print("A/B/DBL nominais na raiz do canal:",p.a,p.b,p.dbl)

if __name__=="__main__":
    main()
