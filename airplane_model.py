"""Passenger airplane with swept main wings and a conventional tail."""
import numpy as np

from puzzle_sample import ellipsoid, smooth

NAME = "비행기"
EMOJI = "✈️"
PALETTE_INDEX = 1
BOUNDS = ((-285, 284), (-148, 76), (-272, 272))
CENTER = (-4., -20., 0.)
MARKER_TARGET = (269., 0., 0.)


def wing(p, root, span, sweep, chord, thickness, *, dihedral=.08):
    """Round a swept, tapered wing defined by its span and half chord."""
    z = abs(p[:, 2])
    fraction = np.clip(z / span, 0, 1)
    x = p[:, 0] - root + sweep * fraction
    y = p[:, 1] - 20 + dihedral * z
    return np.maximum.reduce((
        (abs(x) - chord * (1 - .77 * fraction)) * .8,
        abs(y) - thickness * (1 - .66 * fraction),
        z - span,
    )) - 4


def sdf(p):
    d = ellipsoid(p, (6, 0, 0), (263, 55, 55))
    d = smooth(d, wing(p, 50, 254, 114, 92, 11), 9)
    d = smooth(d, wing(p, -191, 105, 53, 42, 8), 7)
    side = p.copy()
    side[:, 2] = abs(side[:, 2])
    d = smooth(d, ellipsoid(side, (56, 37, 104), (51, 25, 22)), 7)
    tail = p[:, [0, 2, 1]].copy()
    tail[:, 1] += 20
    tail[:, 2] = -p[:, 1]
    fin = np.maximum(wing(tail, -174, 129, 72, 56, 9, dihedral=0), p[:, 1] - 5)
    d = smooth(d, fin, 7)
    cockpit = ellipsoid(p, (192, -39, 0), (31, 12, 34))
    return -smooth(-d, cockpit, 4)
