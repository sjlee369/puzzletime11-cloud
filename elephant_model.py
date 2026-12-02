"""Elephant with broad ears and an upturned trunk tip."""
from puzzle_sample import capsule, ellipsoid, smooth

NAME = "코끼리"
EMOJI = "🐘"
PALETTE_INDEX = 0
BOUNDS = ((-258, 325), (-213, 248), (-200, 200))
CENTER = (25., 18., 0.)
MARKER_TARGET = (304., 140., 0.)


def sdf(p):
    q = p.copy()
    q[:, 2] = abs(q[:, 2])
    d = ellipsoid(p, (-49, -18, 0), (145, 104, 94))
    for hip, foot in ((49, 59), (-129, -142)):
        leg = capsule(q, (hip, 37, 58), (foot, 186, 65), 42, 34)
        leg += .8 * (q[:, 1] - 213).clip(min=0)
        d = smooth(d, leg, 28)
    d = smooth(d, ellipsoid(p, (114, -82, 0), (85, 93, 79)), 34)
    ear = q.copy()
    ear[:, 2] += .65 * (ear[:, 0] - 61) + .18 * (ear[:, 1] + 80)
    d = smooth(d, ellipsoid(ear, (61, -60, 101), (75, 100, 22)), 18)

    spine = ((171, -60, 0), (207, -11, 0), (226, 52, 0), (233, 114, 0),
             (253, 154, 0), (281, 162, 0), (292, 140, 0))
    widths = (48, 40, 31, 25, 20, 16, 12)
    trunk = capsule(p, spine[0], spine[1], widths[0], widths[1])
    for a, b, ra, rb in zip(spine[1:], spine[2:], widths[1:], widths[2:]):
        trunk = smooth(trunk, capsule(p, a, b, ra, rb), 10)
    d = smooth(d, trunk, 22)
    d = smooth(d, capsule(p, (-180, -41, 0), (-219, 34, 0), 12, 8), 12)
    return smooth(d, ellipsoid(p, (-224, 42, 0), (12, 18, 11)), 8)
