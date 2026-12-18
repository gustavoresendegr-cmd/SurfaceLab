# SPDX-License-Identifier: AGPL-3.0-or-later
"""Parametric eyewear front built as an exact solid (OpenCascade via build123d).

Coordinates (mm): x to the wearer's left as seen from the front is +x for the
"right" opening drawn here, y up, z towards the viewer. The back face of the
front lies at z = 0 and the visible face at z = depth. The hinge is screwed
onto the back face of the end piece, its barrel just behind the outer corner.

Steps:
1. Openings: smooth closed B-splines with an exact boxing A x B.
2. Outline: each rim is the opening offset by a width that changes around it
   (top, bottom, nasal, temporal); rims, bridge and end pieces are joined in
   2D and every inside corner is rounded by a closing of radius `blend`, so
   the outline reads as one drawn line instead of glued blocks.
3. Solid: outline minus openings, extruded; V groove cut as two lofts around
   each opening; outer edges and opening edges filleted.
4. End pieces: the lug is widened until the hinge leaf fits on the back face
   beside the opening, and the leaf seat and screw holes are cut there.
"""
from __future__ import annotations

from dataclasses import dataclass, field, asdict

import numpy as np
from shapely.geometry import Point, Polygon, box as sbox
from shapely.ops import unary_union
from shapely import affinity

from build123d import (Axis, Box, Face, GeomType, Location, Part, Plane, Pos,
                       Spline, Wire, chamfer, extrude, fillet, loft, mirror, offset)

from . import hinges, lenses


@dataclass
class FrontParams:
    style: str = "wayfarer"
    a: float = 52.0            # opening width (boxing), mm
    b: float = 40.0            # opening height (boxing), mm
    dbl: float = 18.0          # distance between openings, mm
    rim_top: float = 5.5
    rim_bottom: float = 3.8
    rim_nasal: float = 4.0
    rim_temporal: float = 5.0
    depth: float = 6.0         # front thickness (z)
    groove: float = 0.8        # radial depth of the V groove
    groove_height: float = 1.6
    groove_z: float = 0.5      # groove centre as a share of depth (0 = back)
    bridge_y: float = 9.0      # centre height of the bridge
    bridge_height: float = 7.0
    blend: float = 6.0         # radius that rounds every inside corner of the outline
    soften: float = 3.5        # radius that rounds outside corners (lugs)
    lug_length: float = 4.0    # end piece, beyond the temporal rim
    lug_y: float = 12.0        # centre height of the end piece / hinge
    lug_height: float = 15.0
    # The visible face prints on the plate. A fillet there starts almost flat
    # and the first layers droop into a sharp lip; a 45° chamfer prints clean
    # and reads as a soft edge after a light sanding.
    front_edge: str = "chanfro"        # "chanfro" or "arredondado" (visible face)
    edge_front: float = 1.0            # visible outer edge: chamfer leg or fillet radius
    edge_opening_front: float = 0.6    # visible opening edges
    edge_back: float = 1.2             # fillet of the back outer edge (prints on top)
    edge_opening: float = 0.8          # fillet of the back opening edges
    hinge: str | None = "sobrepor-6mm"
    hinge_clearance: float = 0.10
    temple_thickness: float = 4.5  # temple at the hinge; its outer face lines up with the front's edge
    hinge_holes: str = "cegos"     # "cegos": screws from behind; "passantes": rivets show on the front
    hole_skin: float = 1.2         # plastic left over blind holes on the visible face
    lens_points: list | None = field(default=None, repr=False)  # custom control points

    def validate(self) -> list[str]:
        errs = []
        def rng(name, lo, hi):
            v = getattr(self, name)
            if not (isinstance(v, (int, float)) and np.isfinite(v) and lo <= v <= hi):
                errs.append(f"{name}: {v} fora de {lo}–{hi}")
        for name, lo, hi in [("a", 38, 66), ("b", 24, 58), ("dbl", 12, 26),
                             ("rim_top", 2, 9), ("rim_bottom", 1.8, 9), ("rim_nasal", 2, 9),
                             ("rim_temporal", 2, 9), ("depth", 3.5, 9), ("groove", 0.3, 1.2),
                             ("groove_height", 0.8, 2.5), ("groove_z", 0.3, 0.7),
                             ("bridge_height", 3, 14), ("blend", 0.5, 15), ("soften", 0, 4),
                             ("lug_length", 0, 10), ("lug_height", 5, 20),
                             ("edge_front", 0, 3), ("edge_back", 0, 3), ("edge_opening", 0, 1.5),
                             ("edge_opening_front", 0, 1.5),
                             ("hinge_clearance", 0, 0.4), ("temple_thickness", 2.5, 9),
                             ("hole_skin", 0.6, 3)]:
            rng(name, lo, hi)
        if self.front_edge not in ("chanfro", "arredondado"):
            errs.append("front_edge: use 'chanfro' ou 'arredondado'.")
        if self.style not in lenses.PRESETS and self.lens_points is None:
            errs.append(f"style: '{self.style}' não existe ({', '.join(lenses.PRESETS)})")
        if abs(self.bridge_y) + self.bridge_height / 2 > self.b / 2 + self.rim_top:
            errs.append("Ponte: fora da altura do aro.")
        if self.groove_height >= self.depth - self.edge_opening - self.edge_opening_front - 0.6:
            errs.append("Canal: altura incompatível com a profundidade e o arredondamento.")
        if self.edge_front + self.edge_back >= self.depth - 0.5:
            errs.append("Arredondamentos maiores que a profundidade da frente.")
        if self.hinge:
            h = hinges.get(self.hinge)
            if self.lug_height < h.min_part_height():
                errs.append(f"Charneira: altura mínima {h.min_part_height():.1f} mm para {h.name}.")
            if self.hinge_holes not in ("cegos", "passantes"):
                errs.append("hinge_holes: use 'cegos' ou 'passantes'.")
            need = (h.seat_depth() + self.hole_skin + 0.5 if h.kind == "sobrepor"
                    else 3.5 if h.kind == "impressa"
                    else h.seat_depth() + self.hinge_clearance + 0.8)
            if self.depth < need:
                errs.append(f"Frente: profundidade mínima {need:.1f} mm para {h.name}.")
        return errs


@dataclass
class FrontResult:
    part: Part
    params: FrontParams
    outline: np.ndarray          # sampled outer outline (front view)
    openings: list[np.ndarray]   # sampled openings (front view)
    notes: list[str]
    hinge: "HingeLayout | None" = None  # right-side hinge position, if any

    def summary(self) -> dict:
        bb = self.part.bounding_box()
        return {"largura": round(bb.size.X, 2), "altura": round(bb.size.Y, 2),
                "profundidade": round(bb.size.Z, 2), "volume_mm3": round(self.part.volume, 1),
                "ed": round(lenses.effective_diameter(self.openings[0]), 2),
                "valido": self.part.is_valid, "estanque": self.watertight(),
                "observacoes": self.notes}

    def watertight(self) -> bool:
        from .render import watertight
        return watertight(self.part)


def _ccw_points(points: np.ndarray, n: int, smooth_mm: float = 0.0,
                start_near: np.ndarray | None = None) -> np.ndarray:
    """Evenly spaced, counter-clockwise points; optionally rolled so the first
    point is the one nearest `start_near` (keeps lofted curves untwisted)."""
    pts = (lenses.smooth_closed(points, smooth_mm, n) if smooth_mm > 0
           else lenses.resample_closed(points, n))
    if lenses._area(pts) < 0:  # counter-clockwise, so every face points +z
        pts = pts[::-1]
    if start_near is not None:
        pts = np.roll(pts, -int(np.argmin(np.hypot(*(pts - start_near).T))), axis=0)
    return pts


def _face(pts: np.ndarray) -> Face:
    return Face(Wire([Spline(*[(float(x), float(y)) for x, y in pts], periodic=True)]))


def _spline_face(points: np.ndarray, n: int, smooth_mm: float = 0.0) -> Face:
    return _face(_ccw_points(points, n, smooth_mm))


def outline_2d(p: FrontParams) -> tuple[Polygon, list[np.ndarray]]:
    """Front-view outline polygon and the two openings, in mm."""
    shape = p.lens_points if p.lens_points is not None else p.style
    lens = lenses.lens_points(shape, p.a, p.b, 480)
    c = (p.a + p.dbl) / 2
    widths = dict(top=p.rim_top, bottom=p.rim_bottom, nasal=p.rim_nasal, temporal=p.rim_temporal)
    rim = lenses.rim_offset(lens, widths, side=1)
    right_open = lens + [c, 0]
    left_open = right_open * [-1, 1]
    right_rim = Polygon(rim + [c, 0]).buffer(0)
    parts = [right_rim, affinity.scale(right_rim, -1, 1, origin=(0, 0))]
    gap = p.dbl / 2 + max(p.rim_nasal, 1) + 1
    parts.append(sbox(-gap, p.bridge_y - p.bridge_height / 2, gap, p.bridge_y + p.bridge_height / 2))
    if p.lug_length > 0:
        x0 = c + p.a / 2
        lug = sbox(x0, p.lug_y - p.lug_height / 2, x0 + p.rim_temporal + p.lug_length,
                   p.lug_y + p.lug_height / 2)
        parts += [lug, affinity.scale(lug, -1, 1, origin=(0, 0))]
    shape2d = unary_union(parts)
    shape2d = shape2d.buffer(p.blend, quad_segs=32).buffer(-p.blend, quad_segs=32)
    if p.soften > 0:
        shape2d = shape2d.buffer(-p.soften, quad_segs=16).buffer(p.soften, quad_segs=16)
    if shape2d.geom_type != "Polygon":
        raise ValueError("Contorno: as partes não formam uma peça única.")
    return Polygon(shape2d.exterior), [right_open[::-1], left_open]


def _soft_fillet(part: Part, edges, radius: float, label: str, notes: list[str]) -> Part:
    """Fillet, stepping the radius down when the kernel refuses; never fails the build."""
    for k in (1.0, 0.75, 0.5):
        try:
            out = fillet(edges, radius * k)
            if k < 1.0:
                notes.append(f"Arredondamento da {label} reduzido para {radius * k:.2f} mm.")
            return out
        except Exception:  # noqa: BLE001 - OpenCascade raises several types here
            continue
    notes.append(f"Arredondamento da {label} não aplicado.")
    return part


def _soft_chamfer(part: Part, edges, size: float, label: str, notes: list[str]) -> Part:
    """45° chamfer, stepping down like `_soft_fillet` when the kernel refuses."""
    for k in (1.0, 0.75, 0.5):
        try:
            out = chamfer(edges, size * k)
            if k < 1.0:
                notes.append(f"Chanfro da {label} reduzido para {size * k:.2f} mm.")
            return out
        except Exception:  # noqa: BLE001
            continue
    notes.append(f"Chanfro da {label} não aplicado.")
    return part


def _groove(opening: Face, root: Face, p: FrontParams) -> Part:
    """V groove around an opening: two lofts from the opening edge out to the root."""
    zc = p.depth * p.groove_z
    mid = Pos(0, 0, zc) * root
    lo = Pos(0, 0, zc - p.groove_height / 2) * opening
    hi = Pos(0, 0, zc + p.groove_height / 2) * opening
    return loft([lo, mid]) + loft([mid, hi])


def build_front(p: FrontParams | None = None) -> FrontResult:
    p = p or FrontParams()
    errs = p.validate()
    if errs:
        raise ValueError("; ".join(errs))
    notes: list[str] = []
    layout = None
    if p.hinge:
        p, layout = fit_hinge(p, notes)
    poly, openings = outline_2d(p)
    outline = np.asarray(poly.exterior.coords)[:-1]
    outer = _spline_face(outline, 120, smooth_mm=0.8)
    hole_pts = [_ccw_points(o, 72) for o in openings]
    holes = [_face(h) for h in hole_pts]
    face = outer
    for h in holes:
        face = face - h
    front = extrude(face, p.depth, dir=(0, 0, 1))
    if front.volume <= 0 or not front.is_valid:
        raise ValueError("Contorno: o sólido base saiu inválido; revise as medidas.")

    # Edge rounding: the outline edges are the two longest; openings the rest.
    def edges_at(z):
        return [e for e in front.edges().filter_by(GeomType.BSPLINE)
                if abs(e.center().Z - z) < 1e-3]
    def outer_at(z):
        return sorted(edges_at(z), key=lambda e: e.length, reverse=True)[:1]

    def openings_at(z):
        return sorted(edges_at(z), key=lambda e: e.length)[:2]

    # Visible face (on the plate when printing): chamfer or fillet.
    op_front = (_soft_chamfer if p.front_edge == "chanfro" else _soft_fillet)
    if p.edge_front > 0:
        front = op_front(front, outer_at(p.depth), p.edge_front, "borda da frente", notes)
    if p.edge_opening_front > 0:
        front = op_front(front, openings_at(p.depth), p.edge_opening_front,
                         "borda das aberturas (frente)", notes)
    # Back face (on top when printing): fillets print smoothly there.
    if p.edge_back > 0:
        front = _soft_fillet(front, outer_at(0.0), p.edge_back, "borda de trás", notes)
    if p.edge_opening > 0:
        front = _soft_fillet(front, openings_at(0.0), p.edge_opening,
                             "borda das aberturas (trás)", notes)

    for hp, h in zip(hole_pts, holes):
        # Groove root: the opening offset by the groove depth, done on the
        # sampled curve (exact round offset) rather than on the B-rep face,
        # and started at the point facing the opening's first point so the
        # lofts between the two curves do not twist.
        root = np.asarray(Polygon(hp).buffer(p.groove, quad_segs=32).exterior.coords)[:-1]
        root = _ccw_points(root, 72, smooth_mm=0.2, start_near=hp[0])
        front -= _groove(h, _face(root), p)

    if p.hinge:
        front = _add_end_pieces(front, layout, p, notes)
    if not front.is_valid:
        notes.append("Atenção: o sólido não passou na verificação do OpenCascade.")
    return FrontResult(front, p, outline, openings, notes, layout)


@dataclass
class HingeLayout:
    axis_x: float              # hinge axis (right side), mm
    axis_z: float              # behind the back face (negative)
    hole_depth: float
    footprint: Polygon         # seat seen from behind, right side


def _hinge_layout(p: FrontParams, poly: Polygon, openings: list[np.ndarray]) -> tuple[HingeLayout, list[str]]:
    """Where the hinge goes on the right end piece, and what is in its way.

    The temple's outer face lines up with the front's outer edge, so the axis
    sits one temple thickness plus the barrel height inside that edge. The
    leaf lies flat in a seat on the back face and runs inwards from the axis.
    """
    h = hinges.get(p.hinge)
    c = p.hinge_clearance
    half = h.width / 2 + c
    band = poly.intersection(sbox(0, p.lug_y - half, 1e4, p.lug_y + half))
    x_edge = band.bounds[2]
    axis_x = x_edge - p.temple_thickness - h.axis_height
    reach = h.leaf_length("armacao") + c
    if h.kind == "impressa":
        # Only the front's own knuckle stands on its back face.
        r = h.knuckle_radius
        (y0, y1), = h.knuckle_spans("armacao")
        foot = sbox(axis_x - r, p.lug_y + y0, axis_x + r, p.lug_y + y1)
    elif h.kind == "sobrepor":
        r = h.width / 2 + c
        foot = unary_union([sbox(axis_x - reach + r, p.lug_y - r, axis_x + c, p.lug_y + r),
                            Point(axis_x - reach + r, p.lug_y).buffer(r, quad_segs=32)])
    else:
        foot = sbox(axis_x - reach, p.lug_y - half, axis_x + reach, p.lug_y + half)
    problems = []
    if not poly.buffer(-(p.edge_back + 0.4)).contains(foot):
        problems.append("contorno")
    right_open = Polygon(openings[0])
    if foot.intersects(right_open.buffer(p.edge_opening + 0.4)):
        problems.append("abertura")
    if h.kind == "sobrepor":
        hole_depth = (p.depth + 1.0) if p.hinge_holes == "passantes" else p.depth - p.hole_skin
    elif h.kind == "impressa":
        hole_depth = 0.0   # nothing is cut into the front
    else:
        hole_depth = h.seat_depth() + c
    zg_lo = p.depth * p.groove_z - p.groove_height / 2
    groove_zone = right_open.buffer(p.groove + 0.4)
    # Only what goes deeper than the groove's lower edge can hit the groove:
    # the screw holes of a surface hinge, or the whole seat of a push-in one.
    if h.kind == "impressa":
        deep = Polygon()
    elif h.kind == "sobrepor":
        r_hole = h.data["furo_diametro"] / 2 + c
        deep = unary_union([Point(axis_x - x, p.lug_y).buffer(r_hole, quad_segs=16)
                            for x in h.data["furos_armacao"]])
    else:
        deep = foot
    if hole_depth > zg_lo - 0.3 and deep.intersects(groove_zone):
        problems.append("canal")
    return HingeLayout(axis_x, -h.axis_height, hole_depth, foot), problems


def fit_hinge(p: FrontParams, notes: list[str]) -> tuple[FrontParams, HingeLayout]:
    """Widen the end piece until the hinge leaf fits beside the opening."""
    start = p.lug_length
    q = p
    for _ in range(40):
        poly, openings = outline_2d(q)
        layout, problems = _hinge_layout(q, poly, openings)
        if not problems:
            if q.lug_length > start + 1e-9:
                notes.append(f"Charneira alongada de {start:.1f} para {q.lug_length:.1f} mm "
                             "para a aba da dobradiça caber ao lado da lente.")
            return q, layout
        q = FrontParams(**{**q.__dict__, "lug_length": q.lug_length + 0.5})
    raise ValueError("Charneira: a aba da dobradiça não cabe ao lado da lente; aumente a largura "
                     "temporal do aro, mude a altura da charneira (lug_y) ou use uma haste mais fina.")


def _add_end_pieces(front: Part, layout: HingeLayout, p: FrontParams, notes: list[str]) -> Part:
    h = hinges.get(p.hinge)
    if h.provisional:
        notes.append(f"{h.name}: medidas provisórias em {', '.join(h.provisional)}; "
                     "confira com paquímetro antes de imprimir a armação inteira.")
    # Seat frame: mounting face = back face (z = 0), hinge on the head side
    # (-z), leaf running inwards (towards the nose, -x) from the axis.
    plane = Plane(origin=(layout.axis_x, p.lug_y, 0), x_dir=(-1, 0, 0), z_dir=(0, 0, -1))
    if h.kind == "impressa":
        # Printed knuckle on the back face, then the pin hole through it.
        k = Location(plane) * (hinges.knuckles(h, "armacao") - hinges.pin_holes(h, "armacao"))
        out = front + k + mirror(k, about=Plane.YZ)
    else:
        seat = Location(plane) * h.seat("armacao", p.hinge_clearance, through=layout.hole_depth)
        out = front - (seat + mirror(seat, about=Plane.YZ))
    if len(out.solids()) != 1 or not out.is_valid:
        raise ValueError("Charneira: o assento da dobradiça quebrou a frente; revise as medidas.")
    return out


def params_dict(p: FrontParams) -> dict:
    d = asdict(p)
    d.pop("lens_points", None)
    return d
