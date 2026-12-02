"""Snail with a mirrored spiral seam on its domed shell."""
import numpy as np

from puzzle_sample import capsule, ellipsoid, smooth

NAME = "달팽이"
EMOJI = "🐌"
PALETTE_INDEX = 3
BOUNDS = ((-268, 274), (-223, 154), (-146, 146))
CENTER = (0., -26., 0.)
MARKER_TARGET = (246., -138., 65.)


def sdf(p):
    q = p.copy()
    q[:, 2] = abs(q[:, 2])
    dx, dy = p[:, 0] + 60, p[:, 1] + 45
    radius = np.hypot(dx, dy)
    angle = np.arctan2(dy, dx)
    shell = ellipsoid(p, (-60, -45, 0), (154, 148, 116))
    # An Archimedean spiral is periodic in angle, so the cut has no radial seam.
    wave = np.sin(.5 * (radius / 10 - angle))
    groove = 25 * np.exp(-13 * wave**2)
    groove *= np.clip((radius - 8) / 20, 0, 1) * np.clip((142 - radius) / 23, 0, 1)
    groove *= np.clip((q[:, 2] - 38) / 48, 0, 1)
    shell += groove
    foot = ellipsoid(p, (-6, 95, 0), (215, 35, 73))
    d = smooth(foot, shell, 20)
    d = smooth(d, capsule(p, (112, 84, 0), (167, 24, 0), 55, 43), 25)
    d = smooth(d, ellipsoid(p, (181, 8, 0), (54, 45, 52)), 19)
    d = smooth(d, capsule(q, (185, -13, 29), (236, -116, 63), 16, 10), 11)
    return smooth(d, ellipsoid(q, (239, -125, 65), (15, 15, 15)), 9)
