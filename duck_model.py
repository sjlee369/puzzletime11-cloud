"""Floating duck with a broad bill, rounded wings and an upturned tail."""
from puzzle_sample import ellipsoid, smooth

NAME = "오리"
EMOJI = "🦆"
PALETTE_INDEX = 2
BOUNDS = ((-265, 274), (-235, 171), (-155, 155))
CENTER = (0., -32., 0.)
MARKER_TARGET = (257., -99., 0.)


def sdf(p):
    p = p.copy()
    p[:, 2] = abs(p[:, 2])
    d = ellipsoid(p, (-30, 50, 0), (153, 94, 113))
    d = smooth(d, ellipsoid(p, (76, -24, 0), (64, 96, 68)), 35)
    d = smooth(d, ellipsoid(p, (103, -132, 0), (73, 72, 74)), 31)
    d = smooth(d, ellipsoid(p, (191, -102, 0), (69, 18, 54)), 18)
    wing = p.copy()
    wing[:, 1] -= .25 * (wing[:, 0] + 49)
    d = smooth(d, ellipsoid(wing, (-49, 30, 89), (103, 49, 37)), 22)
    tail = p.copy()
    tail[:, 1] -= .65 * (tail[:, 0] + 171)
    return smooth(d, ellipsoid(tail, (-171, 11, 22), (79, 28, 44)), 27)
