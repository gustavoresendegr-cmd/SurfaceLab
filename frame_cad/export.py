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
    """Place a front on the build plate: visible face on the plate."""
    if visible_face_down:
        part = Rot(180, 0, 0) * part
    bb = part.bounding_box()
    return Pos(-bb.center().X, -bb.center().Y, -bb.min.Z) * part


def write_mesh(part, path: Path, name: str):
    # Append the extension: names like "impressa-pino-1.75" contain dots.
    export_stl(part, f"{path}.stl", tolerance=0.02, angular_tolerance=0.15)
    mesher = Mesher()
    mesher.add_shape(part, linear_deflection=0.02, angular_deflection=0.15, part_number=name)
    mesher.write(f"{path}.3mf")


def write_plate(parts: list, path: Path):
    """One 3MF with several named objects, already laid out on the plate."""
    mesher = Mesher()
    for name, part in parts:
        mesher.add_shape(part, linear_deflection=0.02, angular_deflection=0.15, part_number=name)
    mesher.write(str(path))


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
               preview: bool = True, temples: bool = True, temple_overrides: dict | None = None) -> dict:
    p = p or FrontParams()
    out = Path(outdir)
    out.mkdir(parents=True, exist_ok=True)
    glasses = None
    if temples and p.hinge:
        from .assembly import build_glasses, on_plate as plate_layout
        from .temple import params_dict as temple_dict, temple_params_for
        tp = None
        if temple_overrides:
            from .front import fit_hinge
            tp = temple_params_for(fit_hinge(p, [])[0], **temple_overrides)
        glasses = build_glasses(p, tp)
        res = glasses.front
    else:
        res = build_front(p)
    export_step(res.part, str(out / "frente.step"))
    write_mesh(on_plate(res.part), out / "frente", "frente")
    info = {"frente": res.summary(), "parametros": params_dict(res.params), "arquivos": ["frente.step",
            "frente.stl", "frente.3mf"]}
    if glasses is not None:
        t = glasses.temple
        export_step(t.part, str(out / "haste.step"))
        plate = plate_layout(glasses)
        from .assembly import markings
        info["gravacao"] = dict(zip(("haste_direita", "haste_esquerda"), markings(glasses)))
        write_mesh(plate[1][1], out / "haste_direita", "haste_direita")
        write_mesh(plate[2][1], out / "haste_esquerda", "haste_esquerda")
        write_plate(plate, out / "oculos_completo.3mf")
        info["haste"] = {"parametros": temple_dict(t.params), "observacoes": glasses.notes,
                         "valida": t.part.is_valid,
                         "dobra_sem_colisao": all(glasses.clash(a) < 0.01 for a in (30, 60, 90)),
                         "batente_em_90": glasses.clash(-5) > 0.5}
        info["arquivos"] += ["haste.step", "haste_direita.stl", "haste_direita.3mf",
                             "haste_esquerda.stl", "haste_esquerda.3mf", "oculos_completo.3mf"]
    if with_coupons:
        if p.hinge:
            stem = "teste_dobradica_" + p.hinge.replace(".", "_")
            write_mesh(coupons.hinge_coupon(p.hinge), out / stem, "teste_dobradica")
            info["arquivos"] += [f"{stem}.stl", f"{stem}.3mf"]
            hh = hinges.get(p.hinge)
            if hh.kind == "impressa":
                info["dobradica"] = {"chave": p.hinge, "nome": hh.name,
                                     "furos_mm": {"frente": hh.hole_diameter("armacao"),
                                                  "haste": hh.hole_diameter("haste")},
                                     "marcas": "1, 2 e 3 pontos = furos 0,05 mm menores, como projetado, 0,05 mm maiores"}
            else:
                info["dobradica"] = {"chave": p.hinge, "nome": hh.name,
                                     "folgas_mm": list(coupons.CLEARANCES),
                                     "marcas": "1, 2 e 3 pontos = folgas na ordem acima"}
        write_mesh(coupons.rim_coupon(p), out / "teste_aro", "teste_aro")
        info["arquivos"] += ["teste_aro.stl", "teste_aro.3mf"]
    if preview:
        from .render import render
        shown = glasses.assembled() if glasses is not None else res.part
        render(shown, out / "previa.png", views=(("frente", 0, 90), ("3/4", 18, 55),
                                                 ("trás 3/4", 18, -125)), size=6)
        info["arquivos"].append("previa.png")
    (out / "parametros.json").write_text(json.dumps(info, indent=2, ensure_ascii=False), encoding="utf-8")
    return info
