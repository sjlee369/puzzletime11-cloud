"""Whale with swept pectoral fins and a horizontal, forked fluke."""
from puzzle_sample import ellipsoid, smooth

NAME = "고래"
EMOJI = "🐳"
PALETTE_INDEX = 0
BOUNDS = ((-360, 319), (-131, 176), (-210, 210))
CENTER = (0., 0., 0.)
MARKER_TARGET = (300., 5., 0.)


def sdf(p):
    p = p.copy()
    p[:, 2] = abs(p[:, 2])
    d = ellipsoid(p, (94, -4, 0), (203, 101, 121))
    # Lift the tail stock and widen it into the fluke roots.
    stock = p.copy()
    stock[:, 1] -= .30 * (stock[:, 0] + 168)
    d = smooth(d, ellipsoid(stock, (-143, -4, 0), (147, 44, 51)), 36)
    d = smooth(d, ellipsoid(p, (-270, -38, 77), (32, 16, 104), tilt=-.42), 24)
    fin = p.copy()
    fin[:, 1] -= .60 * (fin[:, 2] - 109)
    d = smooth(d, ellipsoid(fin, (61, 68, 109), (37, 19, 82), tilt=.58), 22)
    return smooth(d, ellipsoid(p, (-77, -68, 0), (45, 33, 17)), 18)
