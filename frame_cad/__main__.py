# SPDX-License-Identifier: AGPL-3.0-or-later
"""Command line: python -m frame_cad --saida pasta [--estilo wayfarer] [--a 52] ...

Every FrontParams field is an option (underscores become hyphens), e.g.
--rim-top 6 --hinge encaixe-ghc. Use --hinge nenhuma for a front without seats.
"""
from __future__ import annotations

import argparse
import json
import sys
from dataclasses import fields

from . import hinges, lenses
from .export import contour_params, export_all
from .front import FrontParams


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m frame_cad", description="Gerador de armações SurfaceLab (build123d)")
    ap.add_argument("--saida", required=True, help="pasta de saída")
    ap.add_argument("--estilo", choices=sorted(lenses.PRESETS), help="formato da lente")
    ap.add_argument("--contorno", help="projeto JSON do editor de contornos (calibrado)")
    ap.add_argument("--sem-testes", action="store_true", help="não gerar as peças de teste")
    ap.add_argument("--sem-previa", action="store_true", help="não gerar a imagem de prévia")
    ap.add_argument("--sem-hastes", action="store_true", help="gerar só a frente")
    ap.add_argument("--haste-comprimento", type=float, help="comprimento da haste, do eixo à ponta (mm)")
    ap.add_argument("--haste-dobra", type=float, help="onde começa a dobra da orelha, a partir do eixo (mm)")
    ap.add_argument("--haste-angulo", type=float, help="ângulo da dobra da orelha (graus)")
    ap.add_argument("--gravacao", help="texto na haste direita (padrão: o tamanho, ex. 52□18 145; vazio = sem)")
    ap.add_argument("--gravacao-esquerda", help="texto na haste esquerda (padrão: sem)")
    for f in fields(FrontParams):
        if f.name in ("style", "lens_points"):
            continue
        if f.name == "hinge":
            ap.add_argument("--hinge", default=f.default, help=f"dobradiça: {', '.join(hinges.library())} ou nenhuma")
        elif f.name == "front_edge":
            ap.add_argument("--front-edge", choices=["chanfro", "arredondado"], default=f.default,
                            help="borda da face visível (a que fica na placa)")
        elif f.name == "hinge_holes":
            ap.add_argument("--hinge-holes", choices=["cegos", "passantes"], default=f.default,
                            help="cegos: parafusos por trás; passantes: rebites aparentes")
        else:
            ap.add_argument("--" + f.name.replace("_", "-"), type=float, default=f.default)
    a = ap.parse_args(argv)
    kw = {f.name: getattr(a, f.name) for f in fields(FrontParams) if f.name not in ("style", "lens_points")}
    if kw["hinge"] in ("nenhuma", "none", ""):
        kw["hinge"] = None
    p = FrontParams(style=a.estilo or "wayfarer", **kw)
    if a.contorno:
        p = contour_params(a.contorno, p)
    try:
        over = {k: v for k, v in (("length", a.haste_comprimento), ("bend_at", a.haste_dobra),
                                  ("drop", a.haste_angulo), ("marking", a.gravacao),
                                  ("marking_left", a.gravacao_esquerda)) if v is not None}
        if "length" in over and "bend_at" not in over:
            over["bend_at"] = over["length"] - 35.0
        info = export_all(a.saida, p, with_coupons=not a.sem_testes, preview=not a.sem_previa,
                          temples=not a.sem_hastes, temple_overrides=over or None)
    except ValueError as e:
        print(f"Erro: {e}", file=sys.stderr)
        return 2
    print(json.dumps(info["frente"], indent=2, ensure_ascii=False))
    print("Arquivos em", a.saida + ":", ", ".join(info["arquivos"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
