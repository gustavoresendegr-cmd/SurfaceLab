# SPDX-License-Identifier: AGPL-3.0-or-later
"""Small test prints: hinge seats at several clearances and one rim for the lens.

Print these before a whole frame. They take minutes, use a few grams, and
answer the two questions that decide whether a frame works: does the bought
hinge drop into its seat, and does a lens snap into the groove.
"""
from __future__ import annotations

from build123d import Box, Cylinder, Part, Pos, Rot

from . import hinges
from .front import FrontParams, build_front

CLEARANCES = (0.05, 0.10, 0.15)


def _dots(n: int, x: float, y0: float, top: float, d: float = 1.2, depth: float = 0.4) -> Part:
    """n engraved dots: 1 dot = first clearance, 2 = second, 3 = third."""
    out = Part()
    for i in range(n):
        out += Pos(x, y0 + (i - (n - 1) / 2) * (d + 0.8), top - depth / 2 + 0.01) * Cylinder(d / 2, depth + 0.02)
    return out


def printed_hinge_coupon(key: str, deltas=(-0.05, 0.0, 0.05)) -> Part:
    """Small front and temple blocks with the printed knuckles, in three hole
    sizes (1, 2, 3 dots = smaller, as designed, larger). Push a piece of
    filament through each pair to choose the fit before printing the frame."""
    h0 = hinges.get(key)
    out = Part()
    width = h0.width + 4
    for row, dlt in enumerate(deltas):
        d = dict(h0.data)
        d["folga_furo_armacao"] += dlt
        d["folga_furo_haste"] += dlt
        h = hinges.Hinge(key, d)
        y = row * (width + 4)
        x = 0.0
        for part in ("armacao", "haste"):
            length = 14.0
            block = Pos(x + length / 2 - h.knuckle_radius - 1, y, -2) * Box(length, width, 4)
            block += Pos(x, y, 0) * hinges.knuckles(h, part)
            block -= Pos(x, y, 0) * hinges.pin_holes(h, part)
            block -= _dots(row + 1, x + length - h.knuckle_radius - 2.6, y, 0.0)
            out += block
            x += length + 6
    bb = out.bounding_box()
    return Pos(-bb.min.X, -bb.min.Y, -bb.min.Z) * out


def hinge_coupon(key: str, clearances=CLEARANCES) -> Part:
    """One row per clearance: a frame-side block and a temple-side block.

    The seats face up, so nothing needs supports. Dots at the far end of each
    block tell the clearances apart (1, 2, 3 dots in the order given).
    """
    h = hinges.get(key)
    if h.kind == "impressa":
        return printed_hinge_coupon(key)
    height = h.min_part_height(2.0)
    thick = max(h.min_part_thickness() + 1.0, 4.0)
    out = Part()
    x_start = -(h.barrel_diameter / 2 + 1.0) if h.kind == "encaixe" else 0.0
    for row, c in enumerate(clearances):
        y = row * (height + 4)
        x = 0.0
        for part in ("armacao", "haste"):
            length = h.leaf_length(part) + 3.2 - x_start
            block = Pos(x + x_start + length / 2, y, -thick / 2) * Box(length, height, thick)
            seat = Pos(x, y, 0) * h.seat(part, c, through=thick * 2 + 1)
            block -= seat
            block -= _dots(row + 1, x + x_start + length - 1.6, y, 0.0)
            out += block
            x += length + 4
    # Lay it on the plate: seats up, bottom at z = 0.
    bb = out.bounding_box()
    return Pos(-bb.min.X, -bb.min.Y, -bb.min.Z) * out


def rim_coupon(params: FrontParams | None = None) -> Part:
    """The right half of the front without the hinge, to test a lens in the groove."""
    p = params or FrontParams()
    p = FrontParams(**{**p.__dict__, "hinge": None})
    half = build_front(p).part & Pos(500, 0, 0) * Box(1000, 1000, 1000)
    # Visible face down on the plate, like the real frame.
    half = Rot(180, 0, 0) * half
    bb = half.bounding_box()
    return Pos(-bb.min.X, -bb.min.Y, -bb.min.Z) * half
