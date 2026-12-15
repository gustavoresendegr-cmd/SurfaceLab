# SPDX-License-Identifier: AGPL-3.0-or-later
"""Lens shapes as smooth closed splines.

A preset is a list of control points for the RIGHT opening seen from the
front, normalised to roughly -1..1, with +x pointing temporal (away from the
nose) and +y up. The points form the control polygon of a smooth closed B-spline, so a
designer edits a shape by moving points, never by changing a formula.

`lens_points()` returns the sampled opening in millimetres, scaled so that the
boxing width is exactly A and the height exactly B, centred on (0, 0).
"""
from __future__ import annotations

import math

import numpy as np
from scipy.interpolate import CubicSpline

PRESETS: dict[str, list[tuple[float, float]]] = {
    # Wide, flat brow line; temporal top corner pulled up; the lower edge
    # falls away towards the nose.
    "wayfarer": [
        (1.00, 0.86), (0.82, 1.00), (0.30, 1.00), (-0.30, 0.99), (-0.78, 0.94),
        (-0.97, 0.70), (-1.00, 0.20), (-0.94, -0.35), (-0.70, -0.82),
        (-0.25, -1.00), (0.25, -0.98), (0.64, -0.78), (0.88, -0.40), (0.98, 0.25),
    ],
    # Panto: flat top, round bottom, slightly wider at the top.
    "panto": [
        (0.97, 0.72), (0.72, 0.97), (0.20, 1.00), (-0.35, 0.98), (-0.78, 0.86),
        (-0.98, 0.45), (-0.98, -0.15), (-0.80, -0.68), (-0.40, -0.97),
        (0.10, -1.00), (0.58, -0.86), (0.88, -0.52), (1.00, 0.05),
    ],
    # Round, very slightly fuller at the temporal top.
    "redondo": [
        (1.00, 0.05), (0.88, 0.52), (0.50, 0.88), (0.00, 1.00), (-0.50, 0.87),
        (-0.87, 0.50), (-1.00, 0.00), (-0.87, -0.50), (-0.50, -0.87),
        (0.00, -1.00), (0.50, -0.87), (0.87, -0.50),
    ],
    # Soft rectangle with generous corners.
    "retangular": [
        (1.00, 0.55), (0.88, 0.90), (0.55, 1.00), (0.00, 1.00), (-0.55, 0.99),
        (-0.90, 0.88), (-1.00, 0.45), (-1.00, -0.40), (-0.90, -0.86),
        (-0.55, -1.00), (0.00, -1.00), (0.55, -0.99), (0.90, -0.86), (1.00, -0.40),
    ],
    # Cat-eye: the temporal top corner rises into a soft point.
    "gatinho": [
        (1.00, 0.92), (0.74, 1.00), (0.22, 0.90), (-0.38, 0.78), (-0.82, 0.62),
        (-1.00, 0.22), (-0.95, -0.32), (-0.70, -0.79), (-0.28, -1.00),
        (0.22, -0.96), (0.64, -0.70), (0.90, -0.22), (0.99, 0.42),
    ],
}


def _periodic(points: np.ndarray, n: int) -> np.ndarray:
    """Sample the closed uniform cubic B-spline whose control polygon is `points`.

    Unlike an interpolating spline it never overshoots: the curve stays inside
    the control polygon and has no wobbles between points, which is what makes
    the rims read as drawn rather than computed. Points placed close together
    make a tighter corner.
    """
    p = np.asarray(points, float)
    m = len(p)
    u = np.linspace(0, m, n, endpoint=False)
    i = np.floor(u).astype(int)
    t = (u - i)[:, None]
    b0 = (1 - t) ** 3 / 6
    b1 = (3 * t ** 3 - 6 * t ** 2 + 4) / 6
    b2 = (-3 * t ** 3 + 3 * t ** 2 + 3 * t + 1) / 6
    b3 = t ** 3 / 6
    return (b0 * p[(i - 1) % m] + b1 * p[i % m] + b2 * p[(i + 1) % m]
            + b3 * p[(i + 2) % m])


def control_points(preset: str | list, a: float, b: float) -> np.ndarray:
    """Control points in mm whose spline has a boxing of exactly a x b."""
    pts = np.asarray(PRESETS[preset] if isinstance(preset, str) else preset, float)
    if pts.ndim != 2 or pts.shape[1] != 2 or len(pts) < 4:
        raise ValueError("Lente: são necessários pelo menos 4 pontos (x, y).")
    for _ in range(2):  # a B-spline scales exactly; the second pass only rounds off
        s = _periodic(pts, 720)
        lo, hi = s.min(0), s.max(0)
        pts = (pts - (lo + hi) / 2) * np.array([a, b]) / (hi - lo)
    return pts


def lens_points(preset: str | list, a: float, b: float, n: int = 360) -> np.ndarray:
    """Sampled opening (counter-clockwise), boxing a x b, centred on 0."""
    pts = _periodic(control_points(preset, a, b), n)
    lo, hi = pts.min(0), pts.max(0)
    pts = (pts - (lo + hi) / 2) * np.array([a, b]) / (hi - lo)
    if _area(pts) < 0:
        pts = pts[::-1]
    return pts


def _area(p: np.ndarray) -> float:
    x, y = p.T
    return 0.5 * float(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1)))


def effective_diameter(points: np.ndarray) -> float:
    """ED: twice the largest distance from the boxing centre to the opening."""
    lo, hi = points.min(0), points.max(0)
    return 2 * float(np.hypot(*(points - (lo + hi) / 2).T).max())


def rim_offset(points: np.ndarray, widths: dict[str, float], side: int = 1) -> np.ndarray:
    """Offset a CCW opening outwards with a width that varies around the rim.

    `widths` has top, bottom, nasal and temporal; the width at each point is
    a cos²/sin² blend of the two nearest, so it changes smoothly. `side` is
    +1 when +x is temporal (right opening), -1 for the left opening.
    """
    p = np.asarray(points, float)
    t = np.roll(p, -1, axis=0) - np.roll(p, 1, axis=0)
    nrm = np.c_[t[:, 1], -t[:, 0]]
    nrm /= np.linalg.norm(nrm, axis=1)[:, None]
    ang = np.arctan2(p[:, 1], p[:, 0] * side)
    c, s = np.cos(ang), np.sin(ang)
    w = (c * c * np.where(c >= 0, widths["temporal"], widths["nasal"])
         + s * s * np.where(s >= 0, widths["top"], widths["bottom"]))
    return p + nrm * w[:, None]


def resample_closed(points: np.ndarray, n: int) -> np.ndarray:
    """Evenly spaced points along a closed polyline."""
    p = np.vstack([points, points[:1]])
    d = np.r_[0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))]
    u = np.linspace(0, d[-1], n, endpoint=False)
    return np.c_[np.interp(u, d, p[:, 0]), np.interp(u, d, p[:, 1])]


def smooth_closed(points: np.ndarray, sigma_mm: float, n: int) -> np.ndarray:
    """Evenly resample a closed polyline and blur it with a circular Gaussian.

    Removes the facets left by polygon offsets before a spline is fitted, so
    the spline has no ripples for an edge fillet to trip over.
    """
    fine = resample_closed(points, 2048)
    step = float(np.hypot(*np.diff(np.vstack([fine, fine[:1]]), axis=0).T).sum()) / len(fine)
    s = max(sigma_mm / step, 1e-6)
    k = np.arange(-int(4 * s) - 1, int(4 * s) + 2)
    w = np.exp(-0.5 * (k / s) ** 2)
    w /= w.sum()
    out = np.zeros_like(fine)
    for off, wi in zip(k, w):
        out += wi * np.roll(fine, off, axis=0)
    return resample_closed(out, n)


def corner_angle(points: np.ndarray) -> float:
    """Sharpest turn between neighbouring segments, in degrees (smoothness check)."""
    p = np.asarray(points, float)
    a = np.roll(p, -1, 0) - p
    b = p - np.roll(p, 1, 0)
    cosang = (a * b).sum(1) / (np.linalg.norm(a, axis=1) * np.linalg.norm(b, axis=1))
    return math.degrees(float(np.arccos(np.clip(cosang, -1, 1)).max()))
