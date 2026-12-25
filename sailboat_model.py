"""Small sailing boat with a hollow hull, a mast and two swelling sails."""
import numpy as np

from puzzle_sample import capsule, ellipsoid, smooth

NAME = "돛단배"
EMOJI = "⛵"
PALETTE_INDEX = 0
BOUNDS = ((-250, 262), (-306, 236), (-112, 120))
CENTER = (0., -36., 0.)
MARKER_TARGET = (236., 88., 0.)


def sail(p, corners, belly):
    """Thin triangle in the x-y plane, blown toward +z."""
    a, b, c = (np.array(v, float) for v in corners)
    q = p[:, :2]
    inside = np.full(len(p), -1e9)
    middle = (a + b + c) / 3
    for u, v in ((a, b), (b, c), (c, a)):
        n = np.array((v[1] - u[1], u[0] - v[0]))
        n /= np.linalg.norm(n)
        if (middle - u) @ n > 0:
            n = -n
        inside = np.maximum(inside, (q - u) @ n)
    depth = np.clip(-inside / 60, 0, 1)
    sheet = abs(p[:, 2] - belly * depth * (2 - depth)) - 3.5
    return np.maximum(inside, sheet) * .75


def sdf(p):
    hull = p.copy()
    hull[:, 1] -= .0011 * p[:, 0] ** 2 * -1 * .35
    outer = ellipsoid(hull, (0, 92, 0), (242, 112, 88))
    inner = ellipsoid(hull, (0, 84, 0), (222, 98, 72))
    d = np.maximum(np.maximum(outer, -inner), 92 - hull[:, 1])
    d = smooth(d, capsule(p, (12, 176, 0), (12, -296, 0), 9, 6), 5)
    d = smooth(d, capsule(p, (12, 60, 0), (-206, 52, 14), 6, 5), 4)
    d = np.minimum(d, sail(p, ((2, -282), (2, 48), (-204, 42)), 46))
    d = np.minimum(d, sail(p, ((24, -262), (30, 52), (214, 62)), 40))
    return smooth(d, ellipsoid(p, (-206, 128, 0), (16, 62, 7)), 5)
