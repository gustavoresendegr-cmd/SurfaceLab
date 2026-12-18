# SPDX-License-Identifier: AGPL-3.0-or-later
"""Hinge library: bought eyewear hinges and the seat each one needs.

Every seat is built in a local frame:

* the mounting face is the plane z = 0, the hinge sits on the +z side
  (outside the part) and the seat is cut into -z;
* the hinge axis runs along y through x = 0;
* the part extends along +x away from the axis.

`seat()` returns the solid to subtract. The front, the temples and the test
coupons place the same solid with a Location, so a coupon that fits means
the frame will fit too.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from build123d import (Box, Circle, Cylinder, Location, Part, Plane, Pos, Rot, Sketch, Rectangle,
                       extrude, offset)

LIBRARY_FILE = Path(__file__).with_name("hinges.json")


@dataclass(frozen=True)
class Hinge:
    key: str
    data: dict

    @property
    def kind(self) -> str:
        return self.data["tipo"]

    @property
    def name(self) -> str:
        return self.data["nome"]

    @property
    def provisional(self) -> list[str]:
        return list(self.data.get("provisorio", []))

    # -- derived dimensions -------------------------------------------------
    @property
    def barrel_diameter(self) -> float:
        d = self.data
        if self.kind == "impressa":
            return 2 * self.knuckle_radius
        if self.kind == "sobrepor":
            # Both leaves are measured over the whole barrel, so the overlap of
            # the two leaf lengths in the assembled hinge is the barrel.
            return d["aba_armacao"] + d["aba_haste"] - d["comprimento_montado"]
        return d["largura_total"]

    @property
    def width(self) -> float:
        """Size along the hinge axis (vertical on the glasses)."""
        d = self.data
        return d["largura"] if self.kind == "sobrepor" else d["largura_total"]

    # -- printed hinge ------------------------------------------------------
    @property
    def knuckle_radius(self) -> float:
        d = self.data
        return (d["pino"] + d["folga_furo_haste"]) / 2 + d["parede"]

    def hole_diameter(self, part: str) -> float:
        """Front holes are snug (they hold the pin); temple holes are loose (they turn)."""
        d = self.data
        return d["pino"] + (d["folga_furo_armacao"] if part == "armacao" else d["folga_furo_haste"])

    def knuckle_spans(self, part: str) -> list[tuple[float, float]]:
        """(y0, y1) of each knuckle: the front has the middle one, the temple the fork."""
        d = self.data
        w, g = d["largura_total"], d["folga_juntas"]
        s = (w - 2 * g) / 3
        if part == "armacao":
            return [(-s / 2, s / 2)]
        return [(-w / 2, -w / 2 + s), (w / 2 - s, w / 2)]

    def leaf_length(self, part: str) -> float:
        """Distance from the axis to the far end of the seat, along +x."""
        d = self.data
        if self.kind == "impressa":
            return self.knuckle_radius
        if self.kind == "sobrepor":
            leaf = d["aba_armacao"] if part == "armacao" else d["aba_haste"]
            return leaf - self.barrel_diameter / 2
        return d["largura_haste"] / 2

    @property
    def axis_height(self) -> float:
        """Distance from the mounting face to the hinge axis (outside the part)."""
        d = self.data
        if self.kind == "impressa":
            # Far enough behind the part that the other part's knuckle turns
            # without touching it.
            return self.knuckle_radius + d["folga_eixo"]
        if self.kind == "sobrepor":
            return d["altura_montada"] - d["espessura_chapa"] - self.barrel_diameter / 2
        return d["argola_saliente"] / 2

    def seat_depth(self) -> float:
        """How deep the seat (not the screw holes) goes into the part."""
        d = self.data
        if self.kind == "impressa":
            return 0.0
        if self.kind == "sobrepor":
            return d["espessura_chapa"]
        return d["altura_total"] - d["argola_saliente"]

    def min_part_height(self, wall: float = 1.0) -> float:
        """Smallest height (along the axis) of the part that carries the seat."""
        return self.width + 2 * wall

    def min_part_thickness(self, wall: float = 1.2) -> float:
        """Smallest thickness behind the mounting face."""
        d = self.data
        if self.kind == "impressa":
            return 2.5
        if self.kind == "sobrepor":
            return d["espessura_chapa"] + wall + 1.0  # pins need material too
        return d["altura_total"] - d["argola_saliente"] + wall

    # -- geometry -----------------------------------------------------------
    def seat(self, part: str = "armacao", clearance: float = 0.1, through: float = 12.0) -> Part:
        """Solid to subtract from a part so the hinge drops in.

        `clearance` is added on every side (the gap per face, in mm).
        `through` is how deep pin holes run into the part.
        """
        if part not in ("armacao", "haste"):
            raise ValueError("Dobradiça: parte deve ser 'armacao' ou 'haste'.")
        c = clearance
        d = self.data
        if self.kind == "sobrepor":
            w, t = d["largura"], d["espessura_chapa"]
            r_end = w / 2
            end = self.leaf_length(part)
            # Leaf outline: straight from the axis, round at the far end.
            body = Pos((end - r_end) / 2, 0) * Rectangle(end - r_end, w)
            leaf = Sketch() + body + Pos(end - r_end, 0) * Circle(r_end)
            leaf = offset(leaf, c)
            cut = Pos(0, 0, -(t + c)) * extrude(leaf, t + c + 0.01)
            # Relief under the barrel so the knuckles never touch the part.
            rb = self.barrel_diameter / 2 + c
            barrel_z = d["altura_montada"] - t - self.barrel_diameter / 2
            cut += Pos(0, 0, barrel_z) * Rot(90, 0, 0) * Cylinder(rb, w + 2 * c)
            holes = d["furos_armacao"] if part == "armacao" else d["furos_haste"]
            for x in holes:
                cut += Pos(x, 0, -through / 2) * Cylinder(d["furo_diametro"] / 2 + c, through + 0.02)
            return cut
        if self.kind == "encaixe":
            thk = (d["largura_total"] - d["vao_hastes"]) / 2
            depth = d["altura_total"] - d["argola_saliente"]
            cut = Part()
            for s in (-1, 1):
                y = s * (d["vao_hastes"] / 2 + thk / 2)
                cut += Pos(0, y, -(depth + c) / 2 + 0.005) * Box(
                    d["largura_haste"] + 2 * c, thk + 2 * c, depth + c + 0.01)
            return cut
        if self.kind == "impressa":
            return pin_holes(self, part)
        raise ValueError(f"Dobradiça: tipo desconhecido '{self.kind}'.")


def _teardrop(r: float, length: float) -> Part:
    """Hole along y with a 45° point towards +z, so it prints round without support."""
    from build123d import Polygon, extrude as ext
    k = r / 2 ** 0.5
    tip = Polygon((-k, k), (0, r * 2 ** 0.5), (k, k), (0, 0), align=None)
    prism = Location(Plane.XZ) * ext(tip, length / 2, both=True)
    return Rot(90, 0, 0) * Cylinder(r, length) + prism


def knuckles(h: "Hinge", part: str) -> Part:
    """Printed knuckles in the seat frame: a pad on the mounting face that
    rises to a round end around the axis (a stadium seen along the axis), so
    it prints without support with the mounting face down."""
    from build123d import Box as B
    r, a = h.knuckle_radius, h.axis_height
    out = Part()
    for y0, y1 in h.knuckle_spans(part):
        ln, yc = y1 - y0, (y0 + y1) / 2
        pad = Pos(0, yc, (a - 0.6) / 2) * B(2 * r, ln, a + 0.6)
        barrel = Pos(0, yc, a) * Rot(90, 0, 0) * Cylinder(r, ln)
        out += pad + barrel
    return out


def pin_holes(h: "Hinge", part: str) -> Part:
    d = h.data
    return Pos(0, 0, h.axis_height) * _teardrop(h.hole_diameter(part) / 2, d["largura_total"] + 2)


def library(path: Path = LIBRARY_FILE) -> dict[str, Hinge]:
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    return {k: Hinge(k, v) for k, v in raw.items() if not k.startswith("_")}


def get(key: str) -> Hinge:
    lib = library()
    if key not in lib:
        raise ValueError(f"Dobradiça desconhecida: {key}. Opções: {', '.join(lib)}")
    return lib[key]
