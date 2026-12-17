# SPDX-License-Identifier: AGPL-3.0-or-later
"""Front + temples: placement, fold check and the print plate."""
from __future__ import annotations

from dataclasses import dataclass, field

from build123d import Axis, Location, Part, Plane, Pos, Rot, mirror

from . import hinges
from .front import FrontParams, FrontResult, build_front
from .temple import (TempleParams, TempleResult, build_temple, centre_y, engrave, size_marking,
                     temple_params_for, thickness_at)


@dataclass
class Glasses:
    front: FrontResult
    temple: TempleResult
    right: Part           # right temple placed on the front (open)
    left: Part
    axis: tuple[float, float, float]   # right hinge axis point (x, y, z), axis along y
    notes: list[str] = field(default_factory=list)

    def assembled(self) -> Part:
        return self.front.part + self.right + self.left

    def folded(self, angle: float) -> tuple[Part, Part]:
        """Both temples turned `angle` degrees towards the head (0 = open)."""
        x, y, z = self.axis
        r = self.right.rotate(Axis((x, y, z), (0, 1, 0)), angle)
        l = self.left.rotate(Axis((-x, y, z), (0, 1, 0)), -angle)
        return r, l

    def clash(self, angle: float) -> float:
        """Volume (mm³) where the folded right temple overlaps the front."""
        r, _ = self.folded(angle)
        hit = self.front.part & r
        return float(hit.volume) if hit.solids() else 0.0


def build_glasses(fp: FrontParams | None = None, tp: TempleParams | None = None) -> Glasses:
    fp = fp or FrontParams()
    front = build_front(fp)
    if not fp.hinge or front.hinge is None:
        raise ValueError("Óculos completos: escolha uma dobradiça para a frente.")
    tp = tp or temple_params_for(front.params)
    if tp.thickness != front.params.temple_thickness or tp.hinge != front.params.hinge:
        raise ValueError("Haste: espessura e dobradiça precisam ser as mesmas da frente.")
    temple = build_temple(tp)
    h = hinges.get(fp.hinge)
    lay = front.hinge
    lug_y = front.params.lug_y
    # Temple frame: x along the temple -> -z, y up -> y, z (inner -> outer) -> +x.
    inner_x = lay.axis_x + h.axis_height
    place = Location(Plane(origin=(inner_x, lug_y, 0), x_dir=(0, 0, -1), z_dir=(1, 0, 0)))
    right = place * temple.part
    left = mirror(right, about=Plane.YZ)
    notes = list(dict.fromkeys(front.notes + temple.notes))
    return Glasses(front, temple, right, left, (lay.axis_x, lug_y, lay.axis_z), notes)


def markings(g: Glasses) -> tuple[str, str]:
    """Text for the right and left temples."""
    tp, fp = g.temple.params, g.front.params
    right = size_marking(fp.a, fp.dbl, tp.length) if tp.marking == "auto" else tp.marking
    return right, tp.marking_left


def on_plate(g: Glasses, size: float = 256.0, gap: float = 8.0) -> list[tuple[str, Part]]:
    """Front and both temples laid out for one plate: visible faces down.

    The temples lie on their outer face, so the inner face is on top and the
    size marking is engraved there, reading normally from above.
    """
    from .export import on_plate as lay_front
    front = lay_front(g.front.part)
    tp = g.temple.params
    t = Rot(180, 0, 0) * g.temple.part          # outer face down, inner face up
    bb = t.bounding_box()
    dx, dy, dz = -bb.center().X, -bb.center().Y, -bb.min.Z
    t = Pos(dx, dy, dz) * t
    t_left = mirror(t, about=Plane.XZ)          # the other hand
    # Local (x, y, z) -> plate (x + dx, -y + dy, thickness - z); the inner face
    # at x is z_local = thickness - t(x), so on the plate it is at t(x).
    x = tp.marking_at
    z_top = thickness_at(tp, x)
    y_mid = -centre_y(tp, x) + dy
    text_r, text_l = markings(g)
    t, note_r = engrave(t, text_r, tp, x, x + dx, y_mid, z_top)
    t_left, note_l = engrave(t_left, text_l, tp, x, x + dx, -y_mid, z_top)
    for n in (note_r, note_l):
        if n and n not in g.notes:
            g.notes.append(n)
    fb, tb = front.bounding_box(), t.bounding_box()
    if max(fb.size.X, tb.size.X) > size - 10:
        raise ValueError("Mesa: as peças não cabem na mesa de 256 mm.")
    # Front at the top, the two temples under it.
    y_front = (fb.size.Y + 2 * tb.size.Y + 2 * gap) / 2 - fb.size.Y / 2
    y1 = y_front - fb.size.Y / 2 - gap - tb.size.Y / 2
    y2 = y1 - tb.size.Y - gap
    return [("frente", Pos(0, y_front, 0) * front),
            ("haste_direita", Pos(0, y1, 0) * t),
            ("haste_esquerda", Pos(0, y2, 0) * t_left)]
