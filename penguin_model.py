"""Adélie penguin surface. X points forward, Y down, and Z across."""
from puzzle_sample import capsule, ellipsoid, smooth

NAME = "펭귄"
EMOJI = "🐧"
PALETTE_INDEX = 0
BOUNDS = ((-191, 192), (-244, 240), (-200, 200))
CENTER = (0., 0., 0.)
MARKER_TARGET = (171., -139., 0.)


def sdf(p):
    p = p.copy()
    p[:, 2] = abs(p[:, 2])
    d = ellipsoid(p, (-13, 49, 0), (110, 162, 115))
    d = smooth(d, ellipsoid(p, (15, -72, 0), (81, 100, 83)), 41)
    d = smooth(d, ellipsoid(p, (25, -143, 0), (94, 89, 88)), 32)
    d = smooth(d, ellipsoid(p, (119, -143, 0), (53, 19, 27)), 12)
    d = smooth(d, capsule(p, (-81, 139, 0), (-132, 185, 0), 27, 10), 25)
    # Sweep the mirrored flippers back and away from the hips as they descend.
    wing = p.copy()
    wing[:, 0] += .94 * (p[:, 1] - 15)
    wing[:, 2] -= .49 * (p[:, 1] - 15)
    d = smooth(d, ellipsoid(wing, (-47, 15, 121), (34, 111, 19)), 27)
    d = smooth(d, ellipsoid(p, (16, 186, 56), (38, 30, 27)), 20)
    d = smooth(d, ellipsoid(p, (46, 208, 59), (61, 17, 33), tilt=-.17), 14)
    return d
