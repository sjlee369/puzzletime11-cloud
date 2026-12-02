"""Perched owl with a recessed facial disc and mirrored talons."""
from puzzle_sample import capsule, ellipsoid, smooth

NAME = "부엉이"
EMOJI = "🦉"
PALETTE_INDEX = 1
BOUNDS = ((-200, 225), (-244, 255), (-201, 201))
CENTER = (0., 3., 0.)
MARKER_TARGET = (193., -65., 0.)


def sdf(p):
    q = p.copy()
    q[:, 2] = abs(q[:, 2])
    body = p.copy()
    body[:, 0] += .21 * (body[:, 1] - 35)
    d = ellipsoid(body, (-15, 50, 0), (105, 147, 116))
    d = smooth(d, ellipsoid(p, (21, -107, 0), (118, 106, 135)), 37)
    d = smooth(d, capsule(q, (24, -177, 88), (21, -217, 119), 24, 5), 13)
    d = smooth(d, ellipsoid(q, (109, -107, 55), (44, 73, 69)), 19)
    d = -smooth(-d, ellipsoid(q, (156, -112, 58), (34, 50, 47)), 9)
    d = smooth(d, capsule(p, (138, -93, 0), (181, -82, 0), 20, 13), 9)
    d = smooth(d, capsule(p, (181, -82, 0), (187, -63, 0), 13, 5), 7)

    wing = q.copy()
    wing[:, 0] += .48 * (wing[:, 1] - 51)
    d = smooth(d, ellipsoid(wing, (-30, 52, 102), (60, 107, 34)), 15)
    d = smooth(d, capsule(q, (-72, 122, 12), (-156, 166, 29), 35, 15), 18)
    d = smooth(d, capsule(q, (19, 168, 54), (35, 207, 54), 25, 15), 14)
    branch = capsule(p, (30, 218, -169), (30, 218, 169), 16, 16)
    d = smooth(d, branch, 6)
    for z in (43, 65):
        d = smooth(d, capsule(q, (31, 202, z), (51, 212, z), 10, 8), 7)
        d = smooth(d, capsule(q, (51, 212, z), (47, 231, z), 8, 5), 5)
    return d
