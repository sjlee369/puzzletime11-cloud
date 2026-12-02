"""Wooden chair with four legs, a slatted back and a padded seat."""
import numpy as np

from puzzle_sample import rounded_box, smooth

NAME = "의자"
EMOJI = "🪑"
PALETTE_INDEX = 2
BOUNDS = ((-180, 150), (-260, 248), (-154, 154))
CENTER = (-10., -6., 0.)
MARKER_TARGET = (131., -18., 0.)


def sdf(p):
    side = p.copy()
    side[:, 2] = abs(side[:, 2])
    d = rounded_box(p, (0, 4, 0), (133, 13, 130), 6)
    d = smooth(d, rounded_box(p, (10, -18, 0), (121, 13, 119), 11), 4)
    front_leg = side.copy()
    taper = 1 + .002 * side[:, 1].clip(min=0)
    front_leg[:, 0] = 100 + (side[:, 0] - 100) * taper
    front_leg[:, 2] = 101 + (side[:, 2] - 101) * taper
    d = smooth(d, rounded_box(front_leg, (100, 120, 101), (18, 119, 18), 5), 6)

    stile = side.copy()
    stile[:, 0] -= .08 * stile[:, 1]
    d = smooth(d, rounded_box(stile, (-114, 2, 107), (17, 236, 17), 5), 6)
    d = smooth(d, rounded_box(p, (-131, -216, 0), (21, 23, 126), 7), 5)
    return smooth(d, rounded_box(p, (-123, -148, 0), (13, 14, 111), 5), 4)


def surface_weight(p):
    """Favor the padded surface while keeping the frame visibly perforated."""
    cushion = p[:, 1] < -11
    cushion &= p[:, 1] > -41
    return np.where(cushion, 3.0, 1.0)
