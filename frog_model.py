"""Squatting frog with raised eyes, a wide mouth and folded legs."""
from puzzle_sample import capsule, ellipsoid, smooth

NAME = "개구리"
EMOJI = "🐸"
PALETTE_INDEX = 1
BOUNDS = ((-222, 233), (-156, 162), (-222, 222))
CENTER = (0., 1., 0.)
MARKER_TARGET = (199., -34., 0.)


def sdf(p):
    q = p.copy()
    q[:, 2] = abs(q[:, 2])
    d = ellipsoid(p, (-31, 26, 0), (133, 96, 106))
    d = smooth(d, ellipsoid(p, (95, -26, 0), (105, 69, 121)), 33)
    d = smooth(d, ellipsoid(q, (97, -80, 73), (48, 51, 46)), 18)
    d = -smooth(-d, ellipsoid(q, (143, -91, 77), (18, 23, 24)), 6)
    mouth = q.copy()
    mouth[:, 1] -= .002 * (mouth[:, 2] - 36)**2
    d = -smooth(-d, ellipsoid(mouth, (184, -16, 0), (33, 8, 118)), 5)
    d = smooth(d, ellipsoid(q, (-55, 54, 108), (88, 60, 62)), 39)
    d = smooth(d, capsule(q, (-35, 72, 151), (-117, 107, 135), 34, 22), 17)
    d = smooth(d, ellipsoid(q, (-90, 119, 151), (61, 18, 38)), 15)
    d = smooth(d, capsule(q, (86, 21, 71), (111, 109, 85), 27, 16), 19)
    d = smooth(d, ellipsoid(q, (125, 113, 87), (41, 17, 28)), 20)
    return d
