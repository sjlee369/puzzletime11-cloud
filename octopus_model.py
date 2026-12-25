"""Octopus with a tall mantle, two eyes and eight curling arms."""
import numpy as np

from puzzle_sample import capsule, ellipsoid, smooth

NAME = "문어"
EMOJI = "🐙"
PALETTE_INDEX = 1
BOUNDS = ((-272, 272), (-270, 232), (-272, 272))
CENTER = (0., -18., 0.)
MARKER_TARGET = (108., -28., 52.)


def sdf(p):
    side = p.copy()
    side[:, 2] = abs(side[:, 2])
    d = ellipsoid(p, (-34, -138, 0), (118, 124, 108))
    d = smooth(d, ellipsoid(p, (14, 4, 0), (90, 76, 84)), 42)
    d = smooth(d, ellipsoid(side, (84, -28, 52), (26, 27, 25)), 8)
    for k in range(8):
        a = (k + .5) * np.pi / 4
        long = 1 + .12 * np.cos(3 * k)
        path = [(58, 46), (118, 118), (168 * long, 176), (214 * long, 168), (232 * long, 124), (206 * long, 108)]
        joints = [(r * np.cos(a + .13 * i), y, r * np.sin(a + .13 * i)) for i, (r, y) in enumerate(path)]
        radii = [36, 28, 21, 16, 12, 8]
        arm = capsule(p, joints[0], joints[1], radii[0], radii[1])
        for i in range(1, 5):
            arm = smooth(arm, capsule(p, joints[i], joints[i + 1], radii[i], radii[i + 1]), 9)
        d = smooth(d, arm, 16)
    return d
