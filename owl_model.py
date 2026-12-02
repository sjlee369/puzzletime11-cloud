"""Perched owl with raised ear tufts and a recessed facial disc on each side."""
from puzzle_sample import capsule, ellipsoid, smooth

NAME = "부엉이"
EMOJI = "🦉"
PALETTE_INDEX = 1
BOUNDS = ((-212, 218), (-292, 219), (-165, 165))
CENTER = (0., -25., 0.)
MARKER_TARGET = (178., -81., 0.)


def sdf(p):
    p = p.copy()
    p[:, 2] = abs(p[:, 2])
    d = ellipsoid(p, (-19, 53, 0), (107, 139, 112))
    d = smooth(d, ellipsoid(p, (35, -96, 0), (115, 97, 130)), 41)
    tuft = p.copy()
    tuft[:, 2] += .43 * (tuft[:, 1] + 186)
    d = smooth(d, ellipsoid(tuft, (28, -186, 91), (38, 80, 29)), 24)
    d = smooth(d, ellipsoid(p, (-31, 56, 99), (54, 107, 33)), 20)
    d = smooth(d, ellipsoid(p, (-105, 134, 0), (88, 31, 51)), 22)
    d = smooth(d, ellipsoid(p, (24, 180, 48), (41, 22, 32)), 14)
    d = smooth(d, ellipsoid(p, (119, -108, 66), (47, 67, 59)), 24)
    d = -smooth(-d, ellipsoid(p, (166, -115, 68), (48, 48, 47)), 9)
    return smooth(d, capsule(p, (135, -85, 0), (174, -68, 0), 24, 9), 12)
