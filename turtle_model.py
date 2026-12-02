"""Domed turtle shell, extended neck and four weight-bearing legs."""
from puzzle_sample import capsule, ellipsoid, smooth

NAME = "거북이"
EMOJI = "🐢"
PALETTE_INDEX = 2
BOUNDS = ((-263, 286), (-165, 166), (-190, 190))
CENTER = (0., 0., 0.)
MARKER_TARGET = (272., -3., 0.)


def sdf(p):
    p = p.copy()
    p[:, 2] = abs(p[:, 2])
    shell = p.copy()
    shell[:, 1] += 1.65 * (p[:, 1] - 43).clip(min=0)
    d = ellipsoid(shell, (-43, 43, 0), (167, 167, 137))
    d = smooth(d, ellipsoid(p, (-41, 40, 0), (174, 23, 146)), 12)
    d = smooth(d, capsule(p, (88, 51, 0), (206, 3, 0), 38, 31), 20)
    d = smooth(d, ellipsoid(p, (222, -4, 0), (52, 39, 47)), 20)
    d = smooth(d, capsule(p, (-176, 65, 0), (-239, 89, 0), 22, 8), 18)
    for x, sweep in ((66, 29), (-127, -13)):
        d = smooth(d, capsule(p, (x, 58, 87), (x + sweep, 113, 132), 36, 25), 23)
        d = smooth(d, ellipsoid(p, (x + sweep + 12, 124, 135), (38, 24, 29)), 19)
    return d
