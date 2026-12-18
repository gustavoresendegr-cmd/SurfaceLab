# SPDX-License-Identifier: AGPL-3.0-or-later
"""Temples (hastes) that fit a front from `front.py`.

Local frame of a temple (right side):

* x runs along the temple, from its front end (x = 0, the face that butts
  against the back of the front) towards the ear;
* y is up; y = 0 is the hinge height (the front's `lug_y`);
* z = 0 is the inner face (towards the head), z = thickness the outer face.

The hinge leaf sits in a seat on the inner face with its axis one "axis
height" in front of the front end, exactly where the front puts it, so the
temple's front end is also the stop that holds it open at 90°.

Shape: the side view is a centre line that runs straight and then bends down
behind the ear, offset by a height that tapers from the hinge to the middle
and swells a little at the tip. Seen from above the temple is full thickness
at the hinge and thins towards the ear. The solid is the intersection of the
two extrusions, then its edges are softened.
"""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass

import numpy as np
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import unary_union

from build123d import (Face, Location, Part, Plane, Pos, Spline, Wire, chamfer, extrude,
                       fillet)

from . import hinges, lenses


@dataclass
class TempleParams:
    length: float = 145.0          # from the hinge axis to the tip, along the temple (marked on frames)
    bend_at: float = 110.0         # where the ear bend starts, from the axis
    drop: float = 22.0             # ear bend angle, degrees
    height_front: float = 11.0     # at the hinge
    height_mid: float = 6.5
    height_tip: float = 8.0
    thickness: float = 4.5         # at the hinge; must match FrontParams.temple_thickness
    thickness_end: float = 3.4
    taper_from: float = 22.0       # thickness starts to drop here (x)
    taper_to: float = 60.0
    hinge: str | None = "sobrepor-6mm"
    hinge_clearance: float = 0.10
    hole_skin: float = 1.0         # plastic left on the outer face over the screw holes
    edge_outer: float = 0.6        # chamfer of the outer face (it prints on the plate)
    edge_inner: float = 1.0        # fillet of the inner face edges
    # Engraving on the inner face (as on factory frames): "auto" writes the
    # size, e.g. 52□18 145, on the right temple; "" leaves it blank.
    marking: str = "auto"
    marking_left: str = ""
    marking_size: float = 3.6      # font size, mm (capitals come out about 2.6 mm tall)
    marking_depth: float = 0.4
    marking_at: float = 80.0       # centre of the text, from the hinge axis

    def validate(self) -> list[str]:
        errs = []
        for name, lo, hi in [("length", 120, 160), ("bend_at", 80, 140), ("drop", 0, 40),
                             ("height_front", 6, 18), ("height_mid", 4, 12), ("height_tip", 4, 14),
                             ("thickness", 2.5, 8), ("thickness_end", 2.2, 8), ("taper_from", 5, 80),
                             ("taper_to", 10, 120), ("hinge_clearance", 0, 0.4), ("hole_skin", 0.6, 2),
                             ("edge_outer", 0, 1.5), ("edge_inner", 0, 2),
                             ("marking_size", 2.5, 6), ("marking_depth", 0.2, 1.0),
                             ("marking_at", 30, 130)]:
            v = getattr(self, name)
            if not (isinstance(v, (int, float)) and math.isfinite(v) and lo <= v <= hi):
                errs.append(f"haste {name}: {v} fora de {lo}–{hi}")
        if self.bend_at >= self.length - 10:
            errs.append("Haste: a dobra precisa começar pelo menos 10 mm antes da ponta.")
        if self.taper_to <= self.taper_from:
            errs.append("Haste: taper_to deve ser maior que taper_from.")
        if self.thickness_end > self.thickness:
            errs.append("Haste: a ponta não pode ser mais grossa que a parte da dobradiça.")
        if self.hinge:
            h = hinges.get(self.hinge)
            if self.height_front < h.min_part_height():
                errs.append(f"Haste: altura mínima {h.min_part_height():.1f} mm na dobradiça para {h.name}.")
            need = (h.seat_depth() + self.hole_skin + 0.5 if h.kind == "sobrepor"
                    else 2.5 if h.kind == "impressa"
                    else h.seat_depth() + self.hinge_clearance + 0.6)
            if self.thickness < need:
                errs.append(f"Haste: espessura mínima {need:.1f} mm na dobradiça para {h.name}.")
            if self.taper_from < h.leaf_length("haste") + h.axis_height + 2:
                errs.append("Haste: o afinamento começa antes do fim da aba da dobradiça.")
        return errs


@dataclass
class TempleResult:
    part: Part            # right temple, local frame
    params: TempleParams
    side: np.ndarray      # side-view outline (x, y)
    notes: list[str]


def _centre_line(p: TempleParams, n: int = 400) -> np.ndarray:
    """Straight to the bend, then a circular bend down to `drop`, then straight."""
    x0 = -2.0  # the front end is trimmed square later
    pts = [(x0, 0.0)]
    r = 30.0   # bend radius
    sweep = math.radians(p.drop)
    arc_len = r * sweep
    straight = p.length - p.bend_at - arc_len
    if straight < 0:
        r = (p.length - p.bend_at) / max(sweep, 1e-6)
        arc_len, straight = p.length - p.bend_at, 0.0
    pts.append((p.bend_at, 0.0))
    for t in np.linspace(0, sweep, 40)[1:]:
        pts.append((p.bend_at + r * math.sin(t), -r * (1 - math.cos(t))))
    end = pts[-1]
    pts.append((end[0] + straight * math.cos(sweep), end[1] - straight * math.sin(sweep)))
    line = LineString(pts)
    s = np.linspace(0, line.length, n)
    return np.array([line.interpolate(v).coords[0] for v in s]), s + x0


def side_outline(p: TempleParams) -> np.ndarray:
    c, s = _centre_line(p)
    # Height along the centre line: front -> mid by 45% of the length, flat,
    # then a gentle swell into the tip.
    h = np.interp(s, [0, 0.45 * p.length, p.bend_at, p.length],
                  [p.height_front, p.height_mid, p.height_mid, p.height_tip])
    t = np.gradient(c, axis=0)
    t /= np.linalg.norm(t, axis=1)[:, None]
    nrm = np.c_[-t[:, 1], t[:, 0]]
    upper = c + nrm * (h / 2)[:, None]
    lower = c - nrm * (h / 2)[:, None]
    body = Polygon(np.vstack([upper, lower[::-1]])).buffer(0)
    tip = Point(c[-1]).buffer(p.height_tip / 2, quad_segs=32)
    shape = unary_union([body, tip])
    # Flat front end at x = 0 (it butts against the front), every corner soft.
    from shapely.geometry import box
    shape = shape.intersection(box(0, -100, 1000, 100))
    shape = shape.buffer(1.5, quad_segs=16).buffer(-1.5, quad_segs=16)
    shape = shape.buffer(-1.2, quad_segs=16).buffer(1.2, quad_segs=16)
    return np.asarray(shape.exterior.coords)[:-1]


def _top_face(p: TempleParams, x_end: float) -> Face:
    """Seen from above (x, z): the inner face is one smooth curve that thins
    the temple from `thickness` to `thickness_end`; the outer face is flat."""
    from build123d import Line
    xs = np.r_[-1.0, np.linspace(p.taper_from - 6, p.taper_to + 6, 24), x_end + 5]
    u = np.clip((xs - p.taper_from) / (p.taper_to - p.taper_from), 0, 1)
    t = p.thickness + (p.thickness_end - p.thickness) * (u * u * (3 - 2 * u))
    inner = [(float(x), float(p.thickness - tt)) for x, tt in zip(xs, t)]
    a, b = (x_end + 5.0, float(p.thickness)), (-1.0, float(p.thickness))
    return Face(Wire([Spline(*inner), Line(inner[-1], a), Line(a, b), Line(b, inner[0])]))


def _face(points: np.ndarray, n: int, smooth: float = 0.0) -> Face:
    pts = lenses.smooth_closed(points, smooth, n) if smooth else lenses.resample_closed(points, n)
    if lenses._area(pts) < 0:
        pts = pts[::-1]
    return Face(Wire([Spline(*[(float(x), float(y)) for x, y in pts], periodic=True)]))


def _section(h: float, t: float, T: float, chamfer_outer: float, r_inner: float) -> list:
    """Cross-section edges in (u, v): u across the temple (height), v = z.

    Flat outer face at v = T with 45° chamfers (it prints on the plate),
    rounded inner corners at v = T - t (towards the head).
    """
    from build123d import CenterArc, Line
    c, r = chamfer_outer, r_inner
    lo = T - t
    p = lambda u, v: (float(u), float(v))  # noqa: E731
    return [
        Line(p(-h / 2 + c, T), p(h / 2 - c, T)),
        Line(p(h / 2 - c, T), p(h / 2, T - c)),
        Line(p(h / 2, T - c), p(h / 2, lo + r)),
        CenterArc(p(h / 2 - r, lo + r), r, 0, -90),
        Line(p(h / 2 - r, lo), p(-h / 2 + r, lo)),
        CenterArc(p(-h / 2 + r, lo + r), r, 270, -90),
        Line(p(-h / 2, lo + r), p(-h / 2, T - c)),
        Line(p(-h / 2, T - c), p(-h / 2 + c, T)),
    ]


def build_temple(p: TempleParams | None = None) -> TempleResult:
    """Loft rounded cross-sections along the side-view centre line."""
    from build123d import Solid, Wire as W
    p = p or TempleParams()
    errs = p.validate()
    if errs:
        raise ValueError("; ".join(errs))
    notes: list[str] = []
    c, s = _centre_line(p, 600)
    keep = s >= 0
    c, s = c[keep], s[keep]
    stations = sorted(set([0.0, 3.0, 10.0, p.taper_from, (p.taper_from + p.taper_to) / 2,
                           p.taper_to, 0.45 * p.length, (0.45 * p.length + p.bend_at) / 2,
                           p.bend_at, p.bend_at + (p.length - p.bend_at) / 3,
                           p.bend_at + 2 * (p.length - p.bend_at) / 3, p.length - 1.5]))
    sections = []
    for st in stations:
        i = int(np.clip(np.searchsorted(s, st), 1, len(s) - 1))
        cx, cy = np.interp(st, s, c[:, 0]), np.interp(st, s, c[:, 1])
        tx, ty = c[i] - c[i - 1]
        n = math.hypot(tx, ty)
        tx, ty = tx / n, ty / n
        h = float(np.interp(st, [0, 0.45 * p.length, p.bend_at, p.length],
                            [p.height_front, p.height_mid, p.height_mid, p.height_tip]))
        u = float(np.clip((st - p.taper_from) / (p.taper_to - p.taper_from), 0, 1))
        t = p.thickness + (p.thickness_end - p.thickness) * (u * u * (3 - 2 * u))
        r = min(p.edge_inner, t / 2.5, h / 3)
        plane = Plane(origin=(float(cx), float(cy), 0), x_dir=(-ty, tx, 0), z_dir=(tx, ty, 0))
        sections.append(Location(plane) * W(_section(h, t, p.thickness, p.edge_outer, r)))
    part = Solid.loft(sections)
    if not part.is_valid or part.volume <= 0:
        raise ValueError("Haste: o sólido saiu inválido; revise as medidas.")
    # Round the tip.
    tip = [e for e in part.faces().sort_by(lambda f: -f.center().X)[0].edges()] if part.faces() else []
    if tip:
        part = _soft(part, tip, min(p.thickness_end, p.height_tip) * 0.45, fillet, "ponta arredondada", notes)
    side = np.asarray([(v.X, v.Y) for v in part.vertices()])

    if p.hinge:
        h = hinges.get(p.hinge)
        if h.provisional:
            notes.append(f"{h.name}: medidas provisórias em {', '.join(h.provisional)}.")
        plane = Plane(origin=(h.axis_height, 0, 0), x_dir=(1, 0, 0), z_dir=(0, 0, -1))
        if h.kind == "impressa":
            # The fork stands on the inner face; the pin runs through it.
            part = part + Location(plane) * (hinges.knuckles(h, "haste") - hinges.pin_holes(h, "haste"))
        else:
            hole = (p.thickness - p.hole_skin if h.kind == "sobrepor"
                    else h.seat_depth() + p.hinge_clearance)
            part = part - Location(plane) * h.seat("haste", p.hinge_clearance, through=hole)
        if len(part.solids()) != 1:
            raise ValueError("Haste: o assento da dobradiça quebrou a peça.")
    return TempleResult(part, p, side, notes)


def _soft(part, edges, size, op, label, notes):
    for k in (1.0, 0.75, 0.5):
        try:
            out = op(edges, size * k)
            if k < 1.0:
                notes.append(f"Haste: {label} reduzido para {size * k:.2f} mm.")
            return out
        except Exception:  # noqa: BLE001
            continue
    notes.append(f"Haste: {label} não aplicado.")
    return part


FONT = __import__("pathlib").Path(__file__).with_name("fonts") / "DejaVuSans-Bold.ttf"


def size_marking(a: float, dbl: float, length: float) -> str:
    """The size as printed on frames: lens width □ bridge, temple length."""
    return f"{round(a)}\u25a1{round(dbl)} {round(length)}"


def thickness_at(p: TempleParams, x: float) -> float:
    u = min(max((x - p.taper_from) / (p.taper_to - p.taper_from), 0.0), 1.0)
    return p.thickness + (p.thickness_end - p.thickness) * (u * u * (3 - 2 * u))


def centre_y(p: TempleParams, x: float) -> float:
    c, s = _centre_line(p)
    return float(np.interp(x, s, c[:, 1]))


def engrave(part, text: str, p: TempleParams, x_local: float, x: float, y: float, z_top: float,
            upside: int = 1):
    """Cut `text` into the top face of a temple lying on the plate.

    The text reads normally from above, which is the inner face of the
    temple, so it reads the right way round when the glasses are held open
    and looked at from behind. `x_local` is the text centre along the temple
    (used to check it fits); `x`, `y`, `z_top` place it on the plate.
    `upside` is +1 when the temple's upper edge points to +y on the plate and
    -1 when it points to -y; the letters are turned to stand on the lower edge.
    Returns (part, note or None).
    """
    from build123d import Text
    if not text:
        return part, None
    glyphs = Text(text, p.marking_size, font_path=str(FONT), rotation=0 if upside > 0 else 180)
    bb = glyphs.bounding_box()
    room_lo = max(p.taper_to, p.taper_from) + 2
    room_hi = p.bend_at - 2
    if x_local - bb.size.X / 2 < room_lo - 1e-6 or x_local + bb.size.X / 2 > room_hi + 1e-6:
        return part, (f"Gravação '{text}' não cabe na parte reta da haste "
                      f"({room_lo:.0f}–{room_hi:.0f} mm); não foi aplicada.")
    flat = p.height_mid - 2 * p.edge_inner
    if bb.size.Y > flat - 0.6:
        return part, f"Gravação '{text}' alta demais para a haste; não foi aplicada."
    cut = Pos(x, y, z_top - p.marking_depth) * extrude(glyphs, p.marking_depth + 1.0)
    return part - cut, None


def temple_params_for(front_params, **overrides) -> TempleParams:
    """Temple parameters that match a front (thickness and hinge)."""
    base = dict(thickness=front_params.temple_thickness, hinge=front_params.hinge,
                hinge_clearance=front_params.hinge_clearance)
    base.update(overrides)
    return TempleParams(**base)


def params_dict(p: TempleParams) -> dict:
    return asdict(p)
