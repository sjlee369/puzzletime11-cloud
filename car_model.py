"""Rounded compact car with inset windows and four exposed tires."""
import numpy as np

from puzzle_sample import ellipsoid, rounded_box, smooth

NAME = "자동차"
EMOJI = "🚗"
PALETTE_INDEX = 0
BOUNDS = ((-256, 269), (-151, 140), (-156, 156))
CENTER = (0., -5., 0.)
MARKER_TARGET = (252., 53., 0.)


def sdf(p):
    side = p.copy()
    side[:, 2] = abs(side[:, 2])
    body = rounded_box(p, (5, 28, 0), (241, 62, 117), 44)
    cabin = p.copy()
    cabin[:, 0] *= 1 + .004 * np.maximum(-p[:, 1] - 20, 0)
    cabin[:, 0] += 38
    d = smooth(body, rounded_box(cabin, (0, -55, 0), (162, 79, 105), 38), 18)

    window = side.copy()
    window[:, 0] *= 1 + .004 * np.maximum(-p[:, 1] - 20, 0)
    for x, width in ((20, 44), (-88, 51)):
        inset = rounded_box(window, (x, -68, 103), (width, 32, 29), 10)
        d = -smooth(-d, inset, 4)

    for x in (-151, 151):
        radial = np.hypot(p[:, 0] - x, p[:, 1] - 73)
        arch = np.maximum(radial - 65, 64 - side[:, 2])
        d = np.maximum(d, -arch)
        wheel = rounded_box(
            np.column_stack((radial, side[:, 2], np.zeros_like(radial))),
            (0, 111, 0), (55, 25, 10), 8,
        )
        axle = np.maximum(radial - 13, side[:, 2] - 96)
        d = np.minimum(d, axle)
        d = np.minimum(d, wheel)

    d = smooth(d, rounded_box(p, (226, 53, 0), (26, 14, 96), 10), 5)
    lamp = ellipsoid(side, (225, 5, 70), (29, 18, 25))
    return smooth(d, lamp, 5)
