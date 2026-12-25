"""Ballerina on one toe, the other leg stretched behind, arms opened."""
import numpy as np

from puzzle_sample import capsule, ellipsoid, smooth

NAME = "발레리나"
EMOJI = "🩰"
PALETTE_INDEX = 3
BOUNDS = ((-262, 250), (-318, 292), (-190, 190))
CENTER = (0., -10., 0.)
MARKER_TARGET = (232., -196., 40.)


def chain(d, p, joints, radii, k=8):
    for a, b, ra, rb in zip(joints, joints[1:], radii, radii[1:]):
        d = smooth(d, capsule(p, a, b, ra, rb), k)
    return d


def sdf(p):
    d = ellipsoid(p, (8, -130, 0), (33, 62, 40))                     # torso
    d = smooth(d, ellipsoid(p, (0, -62, 0), (36, 34, 42)), 22)       # hips
    d = smooth(d, capsule(p, (16, -180, 0), (22, -214, 0), 14, 12), 10)
    d = smooth(d, ellipsoid(p, (30, -246, 0), (33, 38, 30)), 8)
    d = smooth(d, ellipsoid(p, (-4, -276, 0), (20, 19, 20)), 6)      # bun
    d = smooth(d, ellipsoid(p, (62, -243, 0), (9, 7, 7)), 6)
    around = np.hypot(p[:, 0], p[:, 2])
    angle = np.arctan2(p[:, 2], p[:, 0])
    skirt = p[:, 1] + 58 - 12 * (around / 140) ** 2 - 5 * np.cos(14 * angle) * np.clip(around / 140, 0, 1)
    d = smooth(d, np.maximum(abs(skirt) - 5, around - 142) * .8, 8)
    d = chain(d, p, [(4, -44, 14), (10, 92, 8), (4, 216, 2), (8, 280, 0)], [31, 21, 14, 7])
    d = chain(d, p, [(-6, -48, -14), (-124, -30, -20), (-216, -88, -22), (-252, -112, -22)], [31, 21, 13, 6])
    d = chain(d, p, [(12, -172, 34), (92, -196, 66), (180, -206, 52), (232, -196, 40)], [15, 12, 9, 6])
    return chain(d, p, [(12, -172, -34), (-14, -228, -96), (10, -290, -118), (44, -308, -104)], [15, 12, 9, 6])


def surface_weight(p):
    """The thin two-sided skirt would otherwise outshine the body."""
    skirt = (abs(p[:, 1] + 52) < 26) & (np.hypot(p[:, 0], p[:, 2]) > 46)
    return np.where(skirt, .5, 1.0)
