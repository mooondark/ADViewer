# -*- coding: utf-8 -*-
"""Outils de mesure : calculs purs, portage de html_viewer/logic.js."""

import math

import numpy as np


def distance3(a, b):
    return math.dist(a, b)


def delta(a, b):
    return (b[0] - a[0], b[1] - a[1], b[2] - a[2])


def angle_at(a, b, c):
    """Angle en radians dans [0, pi] au point b entre ba et bc ; None si un cote est nul."""
    u = np.subtract(a, b, dtype=float)
    v = np.subtract(c, b, dtype=float)
    if not u.any() or not v.any():
        return None
    return float(math.atan2(np.linalg.norm(np.cross(u, v)), np.dot(u, v)))


def project_all(points, matrix, width, height):
    """(n, 3) -> x, y en pixels (origine en haut a gauche), profondeur ; NaN si w <= 0."""
    p = np.asarray(points, dtype=float).reshape(-1, 3)
    m = np.asarray(matrix, dtype=float)
    clip = np.hstack([p, np.ones((len(p), 1))]) @ m.T
    w = clip[:, 3]
    ok = w > 0
    with np.errstate(divide="ignore", invalid="ignore"):
        out = np.stack([
            (clip[:, 0] / w + 1) * width / 2,
            (1 - clip[:, 1] / w) * height / 2,
            clip[:, 2] / w,
        ], axis=1)
    out[~ok] = np.nan
    return out


def nearest_node(screen, x, y, radius):
    """Indice du noeud le plus proche de (x, y) dans le rayon, -1 si aucun.
    A 1 px pres, le plus proche de la camera l'emporte."""
    best, best_d, best_depth = -1, math.inf, math.inf
    d = np.hypot(screen[:, 0] - x, screen[:, 1] - y)
    for i in np.flatnonzero(d <= radius):  # NaN ignores : comparaison fausse
        if d[i] < best_d - 1 or (d[i] <= best_d + 1 and screen[i, 2] < best_depth):
            best, best_d, best_depth = int(i), d[i], screen[i, 2]
    return best
