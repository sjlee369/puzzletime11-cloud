"""Symmetric, friendly Tyrannosaurus rex signed distance model (Codex draft, reproportioned)."""
import numpy as np
from puzzle_sample import capsule, ellipsoid, smooth

NAME = "공룡"
EMOJI = "🦖"
PALETTE_INDEX = 2


def squash(p, k):
    q = p.copy()
    q[:, 2] = q[:, 2] / k
    return q


def sdf(p):
    # x: snout, y: down, z: width.
    d = ellipsoid(p, (-12, 0, 0), (104, 80, 74))
    d = smooth(d, ellipsoid(p, (70, -42, 0), (76, 68, 64)), 34)
    d = smooth(d, capsule(p, (92, -78, 0), (138, -146, 0), 50, 42), 30)
    # Skull, long deep muzzle and an open lower jaw.
    d = smooth(d, ellipsoid(p, (158, -170, 0), (64, 50, 50)), 26)
    d = smooth(d, capsule(p, (180, -168, 0), (262, -158, 0), 43, 33), 16)
    for s in (-1, 1):
        d = smooth(d, ellipsoid(p, (176, -212, s * 30), (26, 13, 13)), 12)
    d = smooth(d, capsule(p, (142, -118, 0), (238, -76, 0), 27, 18), 9)
    # Long tapering tail.
    tail = [((-60, 0, 0), (-150, -8, 0), 66, 46), ((-150, -8, 0), (-235, -34, 0), 46, 27),
            ((-235, -34, 0), (-318, -82, 0), 27, 9)]
    for a, b, ra, rb in tail:
        d = smooth(d, capsule(p, a, b, ra, rb), 24)
    for s in (-1, 1):
        z = s * 58
        d = smooth(d, ellipsoid(p, (-14, 72, z), (60, 84, 42)), 24)
        d = smooth(d, capsule(p, (14, 122, z), (-40, 182, z), 35, 22), 16)
        d = smooth(d, capsule(p, (-40, 182, z), (-18, 226, z), 21, 18), 12)
        d = smooth(d, ellipsoid(p, (4, 232, z), (38, 15, 26)), 12)
        for dz in (-24, 0, 24):
            d = smooth(d, capsule(p, (22, 235, z + dz * .5), (66, 238, z + dz), 12, 8), 8)
        d = smooth(d, capsule(p, (100, -20, s * 56), (136, 22, s * 62), 18, 12), 10)
        d = smooth(d, capsule(p, (136, 22, s * 62), (162, 14, s * 60), 11, 9), 7)
        for dz in (-8, 8):
            d = smooth(d, capsule(p, (162, 14, s * 60), (180, 24, s * 60 + dz), 7, 4), 4)
    for x, y, r in [(-200, -62, 10), (-155, -58, 12), (-105, -66, 13), (-55, -78, 14), (-5, -84, 14),
                    (42, -100, 14), (78, -126, 13), (104, -158, 12), (122, -190, 11)]:
        d = smooth(d, ellipsoid(p, (x, y, 0), (r * 1.1, r, r * .8)), 6)
    return d


BOUNDS = ((-342, 312), (-240, 264), (-125, 125))
CENTER = (-16., 12., 0.)
MARKER_TARGET = (295., -160., 0.)
