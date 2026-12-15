# SPDX-License-Identifier: AGPL-3.0-or-later
"""Parametric eyewear front built as an exact solid (OpenCascade via build123d).

Coordinates (mm): x to the wearer's left as seen from the front is +x for the
"right" opening drawn here, y up, z towards the viewer. The back face of the
front lies at z = 0 and the visible face at z = depth; the hinge bosses run
backwards (towards the head) into -z.

Steps:
1. Openings: smooth closed B-splines with an exact boxing A x B.
2. Outline: each rim is the opening offset by a width that changes around it
   (top, bottom, nasal, temporal); rims, bridge and end pieces are joined in
   2D and every inside corner is rounded by a closing of radius `blend`, so
   the outline reads as one drawn line instead of glued blocks.
3. Solid: outline minus openings, extruded; V groove cut as two lofts around
   each opening; outer edges and opening edges filleted.
4. End pieces: a boss behind each lug with the seat of the chosen hinge.
"""
from __future__ import annotations

from dataclasses import dataclass, field, asdict

import numpy as np
from shapely.geometry import Polygon, box as sbox
from shapely.ops import unary_union
from shapely import affinity

from build123d import (Axis, Box, Face, GeomType, Location, Part, Plane, Pos,
                       Spline, Wire, extrude, fillet, loft, mirror, offset)

from . import hinges, lenses


@dataclass
class FrontParams:
    style: str = "wayfarer"
    a: float = 52.0            # opening width (boxing), mm
    b: float = 40.0            # opening height (boxing), mm
    dbl: float = 18.0          # distance between openings, mm
    rim_top: float = 5.5
    rim_bottom: float = 3.2
    rim_nasal: float = 3.5
    rim_temporal: float = 5.0
    depth: float = 5.5         # front thickness (z)
    groove: float = 0.8        # radial depth of the V groove
    groove_height: float = 1.6
    groove_z: float = 0.5      # groove centre as a share of depth (0 = back)
    bridge_y: float = 9.0      # centre height of the bridge
    bridge_height: float = 7.0
    blend: float = 6.0         # radius that rounds every inside corner of the outline
    soften: float = 2.0        # radius that rounds outside corners (lugs)
    lug_length: float = 4.0    # end piece, beyond the temporal rim
    lug_y: float = 9.0         # centre height of the end piece / hinge
    lug_height: float = 10.0
    edge_front: float = 1.2    # fillet of the visible outer edge
    edge_back: float = 0.8     # fillet of the back outer edge
    edge_opening: float = 0.5  # fillet of the opening edges
    hinge: str | None = "sobrepor-6mm"
    hinge_clearance: float = 0.10
    boss_length: float = 8.0   # how far the end piece runs back from the front
    boss_width: float | None = None  # thickness of the end piece (x); None = hinge minimum, at least 4.2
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
                             ("hinge_clearance", 0, 0.4), ("boss_length", 0, 20)]:
            rng(name, lo, hi)
        if self.style not in lenses.PRESETS and self.lens_points is None:
            errs.append(f"style: '{self.style}' não existe ({', '.join(lenses.PRESETS)})")
        if abs(self.bridge_y) + self.bridge_height / 2 > self.b / 2 + self.rim_top:
            errs.append("Ponte: fora da altura do aro.")
        if self.groove_height >= self.depth - 2 * self.edge_opening - 0.6:
            errs.append("Canal: altura incompatível com a profundidade e o arredondamento.")
        if self.edge_front + self.edge_back >= self.depth - 0.5:
            errs.append("Arredondamentos maiores que a profundidade da frente.")
        if self.hinge:
            h = hinges.get(self.hinge)
            if self.lug_height < h.min_part_height():
                errs.append(f"Charneira: altura mínima {h.min_part_height():.1f} mm para {h.name}.")
            if self.boss_width is not None and not 2.5 <= self.boss_width <= 9:
                errs.append(f"boss_width: {self.boss_width} fora de 2.5–9")
            elif self.boss_width is not None and self.boss_width < h.min_part_thickness():
                errs.append(f"Charneira: espessura mínima {h.min_part_thickness():.1f} mm para {h.name}.")
            if self.boss_length + self.depth < h.leaf_length("armacao") + 0.8:
                errs.append("Charneira: curta demais para a aba da dobradiça.")
        return errs


@dataclass
class FrontResult:
    part: Part
    params: FrontParams
    outline: np.ndarray          # sampled outer outline (front view)
    openings: list[np.ndarray]   # sampled openings (front view)
    notes: list[str]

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
    for z, r_out, label in ((p.depth, p.edge_front, "borda da frente"),
                            (0.0, p.edge_back, "borda de trás")):
        es = sorted(edges_at(z), key=lambda e: e.length, reverse=True)
        if r_out > 0 and es:
            front = _soft_fillet(front, es[:1], r_out, label, notes)
    if p.edge_opening > 0:
        op = [e for z in (p.depth, 0.0) for e in sorted(edges_at(z), key=lambda e: e.length)[:2]]
        front = _soft_fillet(front, op, p.edge_opening, "borda das aberturas", notes)

    for hp, h in zip(hole_pts, holes):
        # Groove root: the opening offset by the groove depth, done on the
        # sampled curve (exact round offset) rather than on the B-rep face,
        # and started at the point facing the opening's first point so the
        # lofts between the two curves do not twist.
        root = np.asarray(Polygon(hp).buffer(p.groove, quad_segs=32).exterior.coords)[:-1]
        root = _ccw_points(root, 72, smooth_mm=0.2, start_near=hp[0])
        front -= _groove(h, _face(root), p)

    if p.hinge:
        front = _add_end_pieces(front, poly, p, notes)
    if not front.is_valid:
        notes.append("Atenção: o sólido não passou na verificação do OpenCascade.")
    return FrontResult(front, p, outline, openings, notes)


def _add_end_pieces(front: Part, poly: Polygon, p: FrontParams, notes: list[str]) -> Part:
    h = hinges.get(p.hinge)
    if h.provisional:
        notes.append(f"{h.name}: medidas provisórias em {', '.join(h.provisional)}; "
                     "confira com paquímetro antes de imprimir a armação inteira.")
    # The end piece is the lug region of the outline itself, carried
    # backwards, so its outer surface continues the rounded front outline.
    bh = p.lug_height
    y0, y1 = p.lug_y - bh / 2, p.lug_y + bh / 2
    x_out = poly.intersection(sbox(0, y0, 1e4, y1)).bounds[2]
    bw = p.boss_width if p.boss_width is not None else max(4.2, h.min_part_thickness())
    x_in = x_out - bw
    lens_edge = (p.a + p.dbl) / 2 + p.a / 2 + p.groove
    if x_in < lens_edge + 0.8:
        raise ValueError(f"Charneira: com {bw:.1f} mm de espessura ela invade o canal da lente; "
                         "aumente a largura temporal do aro ou o comprimento da charneira.")
    region = poly.intersection(sbox(x_in, y0, 1e4, y1))
    region = region.buffer(-1.4, quad_segs=16).buffer(1.4, quad_segs=16)
    # Keep the boss a hair inside the outline: a side wall that coincides
    # with the front's own side wall makes the union fragile.
    region = region.buffer(-0.08, quad_segs=16)
    if region.geom_type != "Polygon":
        raise ValueError("Charneira: região da charneira incompatível com o contorno.")
    face = _spline_face(np.asarray(region.exterior.coords)[:-1], 120, smooth_mm=0.3)
    plane = Plane(origin=(x_in, p.lug_y, -p.boss_length), x_dir=(0, 0, 1), z_dir=(-1, 0, 0))
    seat = Location(plane) * h.seat("armacao", p.hinge_clearance, through=bw * 2 + 1)
    out = None
    # The boss starts inside the front to fill the back fillet; if the kernel
    # trips over the overlap, move the start a little and try again.
    for start in (p.edge_back + 0.3, p.edge_back + 0.55, p.depth * 0.5):
        try:
            boss = Pos(0, 0, start) * extrude(face, p.boss_length + start, dir=(0, 0, -1))
            try:
                back = [e for e in boss.edges() if abs(e.center().Z + p.boss_length) < 1e-3]
                boss = fillet(back, 0.6)
            except Exception:  # noqa: BLE001 - rounding is cosmetic
                pass
            right = boss - seat
            out = front + right + mirror(right, about=Plane.YZ)
            if out.is_valid and len(out.solids()) == 1:
                break
        except Exception:  # noqa: BLE001
            out = None
    if out is None:
        raise ValueError("Charneira: não foi possível unir a charneira à frente; ajuste o tamanho do aro ou da charneira.")
    return out


def params_dict(p: FrontParams) -> dict:
    d = asdict(p)
    d.pop("lens_points", None)
    return d
