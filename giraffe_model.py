"""Giraffe with a tall inclined neck, ossicones and slender legs."""
from puzzle_sample import capsule, ellipsoid, smooth

NAME = "기린"
EMOJI = "🦒"
PALETTE_INDEX = 2
BOUNDS = ((-220, 199), (-307, 269), (-120, 120))
CENTER = (0., -23., 0.)
MARKER_TARGET = (178., -228., 0.)


def sdf(p):
    q = p.copy()
    q[:, 2] = abs(q[:, 2])
    d = ellipsoid(p, (-44, 38, 0), (117, 57, 58))
    neck = capsule(p, (37, 28, 0), (98, -213, 0), 52, 22)
    d = smooth(d, neck, 27)
    d = smooth(d, ellipsoid(p, (112, -233, 0), (44, 34, 36)), 17)
    d = smooth(d, capsule(p, (125, -232, 0), (158, -228, 0), 27, 20), 12)
    d = smooth(d, capsule(q, (105, -255, 20), (102, -282, 25), 9, 11), 7)
    d = smooth(d, capsule(q, (89, -239, 26), (68, -251, 65), 15, 5), 8)
    for hip, knee, hoof in ((36, 53, 52), (-108, -133, -119)):
        leg = capsule(q, (hip, 56, 36), (knee, 143, 45), 24, 12)
        leg = smooth(leg, capsule(q, (knee, 143, 45), (hoof, 229, 47), 12, 10), 7)
        leg = smooth(leg, ellipsoid(q, (hoof + 3, 234, 47), (14, 12, 12)), 10)
        d = smooth(d, leg, 17)
    d = smooth(d, capsule(p, (-145, 26, 0), (-185, 105, 0), 10, 6), 12)
    return smooth(d, capsule(p, (-185, 105, 0), (-190, 123, 0), 6, 10), 6)
