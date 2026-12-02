"""Standing bear with heavy shoulders, round ears and four broad paws."""
from puzzle_sample import capsule, ellipsoid, smooth

NAME = "곰"
EMOJI = "🐻"
PALETTE_INDEX = 1
BOUNDS = ((-255, 304), (-220, 217), (-160, 160))
CENTER = (5., -5., 0.)
MARKER_TARGET = (269., -61., 0.)


def sdf(p):
    p = p.copy()
    p[:, 2] = abs(p[:, 2])
    d = ellipsoid(p, (-37, -5, 0), (176, 112, 112))
    d = smooth(d, ellipsoid(p, (74, -42, 0), (100, 107, 104)), 35)
    d = smooth(d, ellipsoid(p, (160, -79, 0), (76, 72, 76)), 31)
    d = smooth(d, ellipsoid(p, (217, -61, 0), (56, 37, 49)), 25)
    d = smooth(d, ellipsoid(p, (144, -138, 62), (28, 36, 27)), 16)
    d = smooth(d, ellipsoid(p, (-203, 3, 0), (25, 23, 29)), 18)
    for x, knee in ((84, 78), (-133, -151)):
        d = smooth(d, capsule(p, (x, 42, 67), (knee, 150, 77), 52, 33), 27)
        d = smooth(d, ellipsoid(p, (knee + 15, 167, 78), (47, 31, 39)), 24)
    return d
