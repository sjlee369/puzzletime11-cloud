"""Upright toy rocket with a rounded nose and three swept fins."""
import numpy as np

from puzzle_sample import ellipsoid, smooth

NAME = "로켓"
EMOJI = "🚀"
PALETTE_INDEX = 2
BOUNDS = ((-110, 181), (-263, 241), (-159, 159))
CENTER = (0., -10., 0.)
MARKER_TARGET = (165., 210., 0.)


def sdf(p):
    x, y, z = p.T
    radial = np.hypot(x, z)
    body_radius = 76 - .53 * np.maximum(-y - 96, 0) - .16 * np.maximum(y - 110, 0)
    d = np.maximum.reduce(((radial - body_radius) * .88, -y - 232, y - 174)) - 8
    d = smooth(d, ellipsoid(p, (0, 165, 0), (63, 45, 63)), 9)

    # Fold the rear pair across the center plane before blending with the front fin.
    side = abs(z)
    for cosine, sine, tip in ((1., 0., 159), (-.5, np.sqrt(3) / 2, 139)):
        outward = x * cosine + side * sine
        tangent = side * cosine - x * sine
        fin = np.maximum.reduce((
            42 - outward,
            (.95 * outward - y + 53) * .72,
            outward - tip,
            y - 211,
            abs(tangent) - 12,
        )) - 6
        d = smooth(d, fin, 9)
    window = ellipsoid(p, (82, -46, 0), (18, 34, 34))
    return -smooth(-d, window, 4)
