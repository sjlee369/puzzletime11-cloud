"""Crouching rabbit with long, splayed ears and folded haunches."""
from puzzle_sample import ellipsoid, smooth

NAME = "토끼"
EMOJI = "🐰"
PALETTE_INDEX = 3
BOUNDS = ((-205, 214), (-316, 201), (-150, 150))
CENTER = (0., -57., 0.)
MARKER_TARGET = (180., -65., 0.)


def sdf(p):
    p = p.copy()
    p[:, 2] = abs(p[:, 2])
    d = ellipsoid(p, (-58, 66, 0), (113, 106, 100))
    d = smooth(d, ellipsoid(p, (43, 35, 0), (77, 100, 70)), 31)
    d = smooth(d, ellipsoid(p, (83, -64, 0), (79, 69, 73)), 32)
    d = smooth(d, ellipsoid(p, (143, -56, 0), (40, 33, 44)), 17)
    ear = p.copy()
    ear[:, 0] -= .32 * (ear[:, 1] + 203)
    ear[:, 2] += .25 * (ear[:, 1] + 203)
    d = smooth(d, ellipsoid(ear, (51, -203, 62), (30, 103, 24)), 20)
    d = smooth(d, ellipsoid(p, (-67, 104, 66), (76, 66, 43)), 21)
    d = smooth(d, ellipsoid(p, (-27, 153, 65), (63, 23, 33)), 17)
    d = smooth(d, ellipsoid(p, (87, 126, 46), (32, 48, 25)), 21)
    return smooth(d, ellipsoid(p, (-161, 47, 0), (38, 37, 42)), 17)
