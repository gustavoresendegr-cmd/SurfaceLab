# SPDX-License-Identifier: AGPL-3.0-or-later
"""Tests for the build123d frame generator (skipped when build123d is missing)."""
import json

import numpy as np
import pytest

pytest.importorskip("build123d")
pytest.importorskip("shapely")

from frame_cad import coupons, hinges, lenses  # noqa: E402
from frame_cad.export import contour_params, export_all  # noqa: E402
from frame_cad.front import FrontParams, build_front, outline_2d  # noqa: E402
from frame_cad.render import watertight  # noqa: E402


def _inflections(p):
    a = np.roll(p, -1, 0) - p
    b = p - np.roll(p, 1, 0)
    c = a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]
    s = np.sign(c[np.abs(c) > 1e-9])
    return int((s != np.roll(s, 1)).sum())


@pytest.mark.parametrize("style", sorted(lenses.PRESETS))
def test_presets_have_exact_boxing(style):
    p = lenses.lens_points(style, 52, 40)
    assert np.allclose(np.ptp(p, 0), [52, 40], atol=1e-6)
    assert np.allclose(p.min(0) + np.ptp(p, 0) / 2, 0, atol=1e-6)


@pytest.mark.parametrize("style", sorted(lenses.PRESETS))
def test_presets_are_smooth(style):
    # B-spline control polygons never wobble: no change of bending direction.
    assert _inflections(lenses.lens_points(style, 52, 40, 720)) == 0


def test_rim_width_follows_region():
    lens = lenses.lens_points("redondo", 50, 40, 720)
    w = dict(top=6, bottom=2, nasal=3, temporal=4)
    rim = lenses.rim_offset(lens, w, side=1)
    assert rim[:, 1].max() == pytest.approx(20 + 6, abs=0.05)
    assert rim[:, 1].min() == pytest.approx(-20 - 2, abs=0.05)
    assert rim[:, 0].max() == pytest.approx(25 + 4, abs=0.05)
    assert rim[:, 0].min() == pytest.approx(-25 - 3, abs=0.05)


def test_validation_messages():
    errs = FrontParams(a=90, depth=3.6, edge_front=2, edge_back=2).validate()
    assert any(e.startswith("a:") for e in errs)
    assert any("Arredondamentos" in e for e in errs)
    assert FrontParams().validate() == []
    with pytest.raises(ValueError):
        build_front(FrontParams(style="inexistente"))


def test_hinge_library():
    lib = hinges.library()
    assert {"sobrepor-6mm", "encaixe-ghc"} <= set(lib)
    s = lib["sobrepor-6mm"]
    assert s.barrel_diameter == pytest.approx(3.3)
    assert s.min_part_height() == pytest.approx(8.0)
    for h in lib.values():
        for part in ("armacao", "haste"):
            seat = h.seat(part, 0.1)
            assert seat.is_valid and seat.volume > 0
    # More clearance, bigger seat.
    assert s.seat("armacao", 0.15).volume > s.seat("armacao", 0.05).volume


def test_outline_is_one_piece_and_contains_openings():
    poly, openings = outline_2d(FrontParams())
    from shapely.geometry import Polygon
    assert poly.is_valid
    for o in openings:
        assert poly.contains(Polygon(o))
    # Openings sit DBL apart.
    assert openings[0][:, 0].min() - openings[1][:, 0].max() == pytest.approx(18, abs=0.01)


@pytest.fixture(scope="module")
def front():
    return build_front(FrontParams())


def test_front_is_one_valid_solid(front):
    part = front.part
    assert part.is_valid
    assert len(part.solids()) == 1
    bb = part.bounding_box()
    assert 130 < bb.size.X < 156
    assert bb.size.Z == pytest.approx(6.0, abs=0.05)  # hinge seats are cut into the back face
    assert any("provisórias" in n for n in front.notes)


def test_hinge_seat_sits_on_back_face_beside_the_opening():
    from shapely.geometry import Polygon
    from frame_cad.front import fit_hinge
    notes = []
    p, lay = fit_hinge(FrontParams(), notes)
    poly, openings = outline_2d(p)
    assert poly.contains(lay.footprint)
    assert not lay.footprint.intersects(Polygon(openings[0]))
    assert lay.axis_z < 0  # barrel behind the back face
    # Blind holes leave plastic on the visible face.
    assert lay.hole_depth == pytest.approx(p.depth - p.hole_skin)
    assert FrontParams(hinge_holes="outro").validate()
    assert FrontParams(front_edge="outro").validate()


@pytest.mark.parametrize("style,hinge", [(s, "sobrepor-6mm") for s in sorted(lenses.PRESETS)]
                         + [("wayfarer", "encaixe-ghc")])
def test_every_style_prints_watertight(style, hinge):
    r = build_front(FrontParams(style=style, hinge=hinge))
    assert r.part.is_valid and len(r.part.solids()) == 1
    assert r.watertight(), f"{style}/{hinge}: malha aberta ou invertida"


def test_coupons_are_valid():
    for key in ("sobrepor-6mm", "encaixe-ghc"):
        c = coupons.hinge_coupon(key)
        assert c.is_valid and len(c.solids()) == 6
        assert watertight(c)
        assert c.bounding_box().min.Z == pytest.approx(0, abs=1e-6)


def test_contour_project(tmp_path):
    lens = lenses.lens_points("panto", 50, 38, 64)
    right = (lens + [34, 0]) * [1, -1]
    left = right * [-1, 1]
    outer = np.array([[-70, -25], [70, -25], [70, 25], [-70, 25]])
    f = tmp_path / "c.json"
    f.write_text(json.dumps({"format": "SurfaceLabContour", "version": 1, "calibrated": True,
                             "model": {"outer": outer.tolist(), "left": left.tolist(), "right": right.tolist()}}))
    p = contour_params(f)
    assert p.a == pytest.approx(50, abs=0.01) and p.b == pytest.approx(38, abs=0.01)
    assert p.dbl == pytest.approx(18, abs=0.01)
    assert p.validate() == []
    f.write_text(json.dumps({"format": "SurfaceLabContour", "version": 1, "calibrated": False, "model": {}}))
    with pytest.raises(ValueError):
        contour_params(f)


def test_export_writes_files(tmp_path):
    info = export_all(tmp_path, FrontParams(style="redondo"), with_coupons=False, preview=False)
    for name in ("haste.step", "haste_direita.3mf", "haste_esquerda.3mf", "oculos_completo.3mf"):
        assert (tmp_path / name).stat().st_size > 500, name
    assert info["haste"]["dobra_sem_colisao"] and info["haste"]["batente_em_90"]
    for name in ("frente.step", "frente.stl", "frente.3mf", "parametros.json"):
        assert (tmp_path / name).stat().st_size > 500, name
    assert info["frente"]["valido"]


def test_cli(tmp_path, capsys):
    from frame_cad.__main__ import main
    rc = main(["--saida", str(tmp_path), "--estilo", "redondo", "--hinge-holes", "passantes",
               "--sem-testes", "--sem-previa", "--haste-comprimento", "140"])
    assert rc == 0
    assert (tmp_path / "frente.3mf").exists()
    data = json.loads((tmp_path / "parametros.json").read_text(encoding="utf-8"))
    assert data["haste"]["parametros"]["length"] == 140
    assert data["haste"]["parametros"]["bend_at"] == 105
    assert main(["--saida", str(tmp_path), "--a", "90"]) == 2


def test_plate_side_edges_are_chamfered():
    # A chamfer on the visible face removes more material than the same-size
    # fillet would leave, so the chamfered front is the lighter one.
    base = dict(style="redondo", hinge=None)
    ch = build_front(FrontParams(**base, front_edge="chanfro")).part.volume
    ro = build_front(FrontParams(**base, front_edge="arredondado")).part.volume
    assert ch < ro


# --- temples ---------------------------------------------------------------

def test_temple_is_valid_and_watertight():
    from frame_cad.temple import TempleParams, build_temple
    r = build_temple(TempleParams())
    assert r.part.is_valid and len(r.part.solids()) == 1
    assert watertight(r.part)
    bb = r.part.bounding_box()
    assert bb.min.Z == pytest.approx(0, abs=0.05) and bb.max.Z == pytest.approx(4.5, abs=0.05)
    assert 135 < bb.size.X < 150


def test_temple_validation():
    from frame_cad.temple import TempleParams
    assert TempleParams().validate() == []
    assert TempleParams(bend_at=140, length=145).validate()
    assert TempleParams(thickness_end=6).validate()
    assert TempleParams(height_front=6).validate()  # too low for the 6 mm hinge


@pytest.fixture(scope="module")
def glasses():
    from frame_cad.assembly import build_glasses
    return build_glasses()


def test_temples_fold_without_hitting_the_front(glasses):
    for angle in (0, 30, 60, 90):
        assert glasses.clash(angle) < 0.01, angle


def test_front_end_of_temple_stops_it_at_90_degrees(glasses):
    assert glasses.clash(-5) > 0.5


def test_temple_outer_face_lines_up_with_front_edge(glasses):
    front = glasses.front.part.bounding_box()
    assert glasses.left.bounding_box().max.X == pytest.approx(front.max.X, abs=0.3)
    # Wearer's right temple is on -x (the viewer's left when facing the glasses).
    assert glasses.right.bounding_box().min.X == pytest.approx(front.min.X, abs=0.3)


def test_print_plate_fits_the_a1(glasses):
    from frame_cad.assembly import on_plate
    parts = on_plate(glasses)
    assert [n for n, _ in parts] == ["frente", "haste_direita", "haste_esquerda"]
    for _, p in parts:
        bb = p.bounding_box()
        assert bb.min.Z == pytest.approx(0, abs=1e-6)
        assert -128 < bb.min.X and bb.max.X < 128 and -128 < bb.min.Y and bb.max.Y < 128
    # Parts do not overlap on the plate.
    a, b, c = (p.bounding_box() for _, p in parts)
    assert a.min.Y > b.max.Y and b.min.Y > c.max.Y


def test_size_is_engraved_on_the_right_temple(glasses):
    from frame_cad.assembly import markings, on_plate
    right, left = markings(glasses)
    assert right == "52\u25a118 145" and left == ""
    plate = dict(on_plate(glasses))
    # The engraving removes material from the right temple only.
    assert plate["haste_direita"].volume < plate["haste_esquerda"].volume - 3
    assert watertight(plate["haste_direita"])


def test_engraving_that_does_not_fit_is_skipped_with_a_note():
    from frame_cad.assembly import build_glasses, on_plate
    from frame_cad.front import fit_hinge
    from frame_cad.temple import temple_params_for
    fp = FrontParams()
    tp = temple_params_for(fit_hinge(fp, [])[0], marking="UM TEXTO LONGO DEMAIS PARA A HASTE")
    g = build_glasses(fp, tp)
    on_plate(g)
    assert any("não cabe" in n for n in g.notes)


# --- printed pin hinge -------------------------------------------------------

@pytest.fixture(scope="module")
def printed():
    from frame_cad.assembly import build_glasses
    return build_glasses(FrontParams(hinge="impressa-pino-1.75"))


def test_printed_hinge_folds_and_stops(printed):
    for angle in (0, 30, 60, 90):
        assert printed.clash(angle) < 0.01, angle
    assert printed.clash(-3) > 0.5


def test_printed_hinge_pin_goes_straight_through(printed):
    # A 1.75 mm filament along the shared axis touches neither part.
    from build123d import Cylinder, Pos, Rot
    from frame_cad import hinges
    h = hinges.get("impressa-pino-1.75")
    x, y, z = printed.axis
    pin = Pos(x, y, z) * Rot(90, 0, 0) * Cylinder(h.data["pino"] / 2, h.width + 4)
    for part in (printed.front.part, printed.left):
        hit = part & pin
        assert not hit.solids() or hit.volume < 1e-3
    # ...and the knuckles really surround it (it is not just floating in air).
    fat = Pos(x, y, z) * Rot(90, 0, 0) * Cylinder(h.knuckle_radius - 0.2, h.width - 0.2)
    assert (printed.front.part & fat).volume > 5 and (printed.left & fat).volume > 10


def test_printed_hinge_parts_print_clean(printed):
    from frame_cad.assembly import on_plate
    for name, part in on_plate(printed):
        assert part.is_valid and len(part.solids()) == 1, name
        assert watertight(part), name
    c = coupons.hinge_coupon("impressa-pino-1.75")
    assert c.is_valid and len(c.solids()) == 6 and watertight(c)


def test_export_names_with_dots(tmp_path):
    export_all(tmp_path, FrontParams(hinge="impressa-pino-1.75"), temples=False, preview=False)
    assert (tmp_path / "teste_dobradica_impressa-pino-1_75.3mf").exists()
    assert (tmp_path / "teste_dobradica_impressa-pino-1_75.stl").exists()
