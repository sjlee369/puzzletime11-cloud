"""Standing fox with a narrow muzzle, pointed ears and full brush tail."""
from puzzle_sample import capsule, ellipsoid, smooth

NAME = "여우"
EMOJI = "🦊"
PALETTE_INDEX = 3
BOUNDS = ((-340, 276), (-249, 187), (-142, 142))
CENTER = (-27., -28., 0.)
MARKER_TARGET = (255., -67., 0.)


def sdf(p):
    p = p.copy()
    p[:, 2] = abs(p[:, 2])
    d = ellipsoid(p, (-25, 12, 0), (134, 69, 70))
    d = smooth(d, ellipsoid(p, (77, -23, 0), (66, 80, 63)), 29)
    d = smooth(d, ellipsoid(p, (139, -96, 0), (66, 55, 69)), 24)
    d = smooth(d, capsule(p, (160, -82, 0), (241, -66, 0), 39, 15), 15)
    d = smooth(d, capsule(p, (125, -126, 50), (108, -215, 83), 35, 6), 17)
    d = smooth(d, capsule(p, (-120, 0, 0), (-199, 26, 0), 35, 42), 24)
    d = smooth(d, ellipsoid(p, (-222, 22, 0), (76, 46, 48)), 29)
    d = smooth(d, capsule(p, (-257, 21, 0), (-320, -3, 0), 38, 8), 22)
    for x, ankle in ((66, 75), (-105, -135)):
        d = smooth(d, capsule(p, (x, 49, 45), (ankle, 139, 57), 31, 15), 19)
        d = smooth(d, ellipsoid(p, (ankle + 9, 145, 57), (27, 17, 19)), 16)
    return d
