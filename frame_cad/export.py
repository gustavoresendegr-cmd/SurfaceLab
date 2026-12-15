# SPDX-License-Identifier: AGPL-3.0-or-later
"""Write the front and the test prints as STEP, STL and 3MF."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from build123d import Mesher, Pos, Rot, export_step, export_stl

from . import coupons, hinges
from .front import FrontParams, build_front, params_dict


def on_plate(part, visible_face_down: bool = True):
    """Place a front on the build plate: visible face on the plate, bosses up."""
    if visible_face_down:
        part = Rot(180, 0, 0) * part
    bb = part.bounding_box()
    return Pos(-bb.center().X, -bb.center().Y, -bb.min.Z) * part


def write_mesh(part, path: Path, name: str):
    export_stl(part, str(path.with_suffix(".stl")), tolerance=0.02, angular_tolerance=0.15)
    mesher = Mesher()
    mesher.add_shape(part, linear_deflection=0.02, angular_deflection=0.15, part_number=name)
    mesher.write(str(path.with_suffix(".3mf")))


def contour_params(path: Path, base: FrontParams | None = None) -> FrontParams:
    """Front parameters from a SurfaceLab contour project (web/model_import.html).

    The right opening becomes the lens shape (its points are used as the
    control polygon, so it comes out slightly smoothed); A, B and DBL are
    measured from the project. The outer outline is still built from the rim
    widths in `base`.
    """
    d = json.loads(Path(path).read_text(encoding="utf-8"))
    if d.get("format") != "SurfaceLabContour":
        raise ValueError("Contorno: arquivo não é um projeto do editor de contornos.")
    if not d.get("calibrated"):
        raise ValueError("Contorno: calibre a escala em mm no editor antes de gerar.")
    m = d["model"]
    right = np.asarray(m["right"], float) * [1, -1]   # SVG y points down
    left = np.asarray(m["left"], float) * [1, -1]
    lo, hi = right.min(0), right.max(0)
    dbl = float(right[:, 0].min() - left[:, 0].max())
    base = base or FrontParams()
    pts = (right - (lo + hi) / 2).tolist()
    return FrontParams(**{**base.__dict__, "lens_points": pts, "a": float(hi[0] - lo[0]),
                          "b": float(hi[1] - lo[1]), "dbl": dbl, "style": "personalizado"})


def export_all(outdir: Path, p: FrontParams | None = None, with_coupons: bool = True,
               preview: bool = True) -> dict:
    p = p or FrontParams()
    out = Path(outdir)
    out.mkdir(parents=True, exist_ok=True)
    res = build_front(p)
    export_step(res.part, str(out / "frente.step"))
    write_mesh(on_plate(res.part), out / "frente", "frente")
    info = {"frente": res.summary(), "parametros": params_dict(p), "arquivos": ["frente.step",
            "frente.stl", "frente.3mf"]}
    if with_coupons:
        if p.hinge:
            write_mesh(coupons.hinge_coupon(p.hinge), out / f"teste_dobradica_{p.hinge}", "teste_dobradica")
            info["arquivos"] += [f"teste_dobradica_{p.hinge}.stl", f"teste_dobradica_{p.hinge}.3mf"]
            info["dobradica"] = {"chave": p.hinge, "nome": hinges.get(p.hinge).name,
                                 "folgas_mm": list(coupons.CLEARANCES),
                                 "marcas": "1, 2 e 3 pontos = folgas na ordem acima"}
        write_mesh(coupons.rim_coupon(p), out / "teste_aro", "teste_aro")
        info["arquivos"] += ["teste_aro.stl", "teste_aro.3mf"]
    if preview:
        from .render import render
        render(res.part, out / "previa.png", views=(("frente", 0, 90), ("3/4", 18, 55),
                                                    ("trás 3/4", 18, -125)), size=6)
        info["arquivos"].append("previa.png")
    (out / "parametros.json").write_text(json.dumps(info, indent=2, ensure_ascii=False), encoding="utf-8")
    return info
