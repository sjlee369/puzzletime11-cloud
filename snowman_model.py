"""Snowman with a top hat, scarf, carrot nose and twig arms."""
import numpy as np

from puzzle_sample import capsule, ellipsoid, rounded_box, smooth

NAME = "눈사람"
EMOJI = "⛄"
PALETTE_INDEX = 0
BOUNDS = ((-170, 210), (-318, 232), (-262, 262))
CENTER = (0., -40., 0.)
MARKER_TARGET = (176., -118., 0.)


def sdf(p):
    side = p.copy()
    side[:, 2] = abs(side[:, 2])
    d = smooth(ellipsoid(p, (0, 105, 0), (142, 122, 142)), ellipsoid(p, (0, -108, 0), (98, 94, 98)), 12)
    around = np.hypot(p[:, 0], p[:, 2])
    scarf = np.hypot((around - 84) / 1.25, p[:, 1] + 30) - 19
    d = smooth(d, scarf, 4)
    d = smooth(d, rounded_box(p, (92, 30, 44), (13, 62, 23), 9), 5)
    brim = rounded_box(np.stack((around, p[:, 1], 0 * around), 1), (0, -182, 0), (112, 8, 10), 6)
    crown = rounded_box(np.stack((around, p[:, 1], 0 * around), 1), (0, -246, 0), (68, 62, 10), 8)
    d = np.minimum(d, np.minimum(brim, crown))
    d = smooth(d, capsule(p, (88, -118, 0), (184, -112, 0), 20, 4), 5)
    d = smooth(d, capsule(side, (0, 50, 120), (10, -52, 236), 10, 7), 6)
    d = smooth(d, capsule(side, (6, -18, 198), (46, -52, 214), 7, 5), 4)
    for y in (62, 112, 162):
        r = 142 * np.sqrt(max(0, 1 - ((y - 105) / 122) ** 2))
        d = smooth(d, ellipsoid(p, (r, y, 0), (13, 13, 13)), 4)
    return d
