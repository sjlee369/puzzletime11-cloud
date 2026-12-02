"""Standing deer with forked antlers and narrow hooves."""
from puzzle_sample import capsule, ellipsoid, smooth

NAME = "사슴"
EMOJI = "🦌"
PALETTE_INDEX = 0
BOUNDS = ((-245, 236), (-312, 246), (-147, 147))
CENTER = (0., -31., 0.)
MARKER_TARGET = (218., -119., 0.)


def sdf(p):
    q = p.copy()
    q[:, 2] = abs(q[:, 2])
    d = ellipsoid(p, (-49, 13, 0), (124, 58, 57))
    d = smooth(d, capsule(p, (41, 15, 0), (109, -107, 0), 47, 29), 24)
    d = smooth(d, ellipsoid(p, (135, -126, 0), (50, 40, 38)), 20)
    d = smooth(d, capsule(p, (150, -125, 0), (197, -118, 0), 28, 21), 12)
    d = smooth(d, capsule(q, (123, -140, 28), (89, -156, 72), 19, 5), 10)
    for hip, knee, hoof in ((34, 49, 46), (-126, -150, -132)):
        leg = capsule(q, (hip, 30, 36), (knee, 123, 44), 27, 12)
        leg = smooth(leg, capsule(q, (knee, 123, 44), (hoof, 207, 45), 12, 9), 8)
        leg = smooth(leg, ellipsoid(q, (hoof + 4, 212, 45), (15, 12, 12)), 10)
        d = smooth(d, leg, 17)
    d = smooth(d, capsule(p, (-156, -8, 0), (-204, -45, 0), 19, 6), 12)

    for a, b, ra, rb in (
        ((125, -151, 24), (103, -204, 45), 15, 12),
        ((103, -204, 45), (67, -246, 74), 12, 10),
        ((67, -246, 74), (29, -283, 105), 10, 5),
        ((103, -204, 45), (127, -247, 58), 11, 5),
        ((67, -246, 74), (76, -289, 93), 10, 5),
        ((45, -268, 94), (7, -265, 121), 9, 5),
    ):
        d = smooth(d, capsule(q, a, b, ra, rb), 9)
    return d
