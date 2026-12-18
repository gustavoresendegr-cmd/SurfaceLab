# SPDX-License-Identifier: AGPL-3.0-or-later
"""Quick shaded previews of a part as PNG (matplotlib, no GPU needed)."""
from __future__ import annotations

import numpy as np


def mesh(part, tolerance: float = 0.05):
    verts, tris = part.tessellate(tolerance, angular_tolerance=0.2)
    v = np.array([(p.X, p.Y, p.Z) for p in verts])
    return v, np.array(tris)


def render(part, path, views=(("frente", 0, 90), ("3/4", 18, 55), ("cima", 89, 90),
                              ("trás 3/4", 18, -125)), color=(0.16, 0.17, 0.2), size=5, center=None, half=None):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from mpl_toolkits.mplot3d.art3d import Poly3DCollection

    v, t = mesh(part)
    tri = v[t]
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    n /= np.linalg.norm(n, axis=1)[:, None] + 1e-12
    fig = plt.figure(figsize=(size * len(views), size * 0.75))
    lo, hi = v.min(0), v.max(0)
    mid, span = (lo + hi) / 2, (hi - lo).max() / 2
    if center is not None:
        mid = np.asarray(center, float)
    if half is not None:
        span = half
    for k, (title, elev, azim) in enumerate(views):
        ax = fig.add_subplot(1, len(views), k + 1, projection="3d")
        e, a = np.radians(elev), np.radians(azim)
        cam = np.array([np.cos(e) * np.cos(a), np.cos(e) * np.sin(a), np.sin(e)])
        # matplotlib's z is up; our model has y up, so swap y/z for display.
        light = np.array([0.4, 0.3, 0.85]); light /= np.linalg.norm(light)
        nd = n[:, [0, 2, 1]]
        shade = 0.25 + 0.75 * np.clip(np.abs(nd @ light), 0, 1)
        spec = np.clip(nd @ ((light + cam) / np.linalg.norm(light + cam)), 0, 1) ** 30
        cols = np.clip(np.outer(shade, color) * 3.2 + spec[:, None] * 0.6, 0, 1)
        pc = Poly3DCollection(tri[:, :, [0, 2, 1]], facecolors=cols, edgecolors="none")
        ax.add_collection3d(pc)
        ax.set_xlim(mid[0] - span, mid[0] + span)
        ax.set_ylim(mid[2] - span, mid[2] + span)
        ax.set_zlim(mid[1] - span, mid[1] + span)
        ax.view_init(elev, azim)
        ax.set_proj_type("ortho")
        ax.set_box_aspect((1, 1, 1), zoom=1.45)
        ax.set_axis_off()
        ax.set_title(title)
    fig.tight_layout()
    fig.savefig(path, dpi=110)
    plt.close(fig)


def watertight(part, tolerance: float = 0.05) -> bool:
    """True when the tessellated part is closed and consistently oriented.

    Every edge must be shared by exactly two triangles that run it in opposite
    directions. This is what a slicer needs, and it catches inside-out faces
    that a B-rep validity check lets through.
    """
    from collections import Counter

    v, t = mesh(part, tolerance)
    if len(t) == 0:
        return False
    _, idx = np.unique(np.round(v, 4), axis=0, return_inverse=True)
    t = idx.ravel()[t]
    directed = Counter()
    for a, b, c in t:
        for e in ((a, b), (b, c), (c, a)):
            directed[e] += 1
    for (a, b), n in directed.items():
        if n != 1 or directed.get((b, a), 0) != 1:
            return False
    return True
