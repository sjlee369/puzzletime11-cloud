"""Seated squirrel with clasped paws and a high, curled brush tail."""
from puzzle_sample import capsule, ellipsoid, smooth

NAME = "다람쥐"
EMOJI = "🐿️"
PALETTE_INDEX = 2
BOUNDS = ((-282, 227), (-239, 217), (-123, 123))
CENTER = (-20., -11., 0.)
MARKER_TARGET = (205., -62., 0.)


def sdf(p):
    q = p.copy()
    q[:, 2] = abs(q[:, 2])
    d = ellipsoid(p, (24, 60, 0), (96, 112, 79))
    d = smooth(d, ellipsoid(p, (99, -62, 0), (75, 66, 67)), 30)
    d = smooth(d, ellipsoid(p, (160, -61, 0), (45, 34, 43)), 17)
    d = smooth(d, capsule(q, (81, -105, 46), (62, -155, 58), 24, 9), 13)
    d = smooth(d, ellipsoid(q, (3, 104, 58), (69, 64, 38)), 19)
    d = smooth(d, ellipsoid(q, (56, 154, 58), (64, 22, 28)), 16)
    d = smooth(d, capsule(q, (68, 39, 48), (131, 56, 32), 23, 17), 15)
    d = smooth(d, capsule(q, (131, 56, 32), (154, 32, 11), 17, 13), 10)

    tail = capsule(p, (-40, 122, 0), (-122, 96, 0), 31, 42)
    tail = smooth(tail, capsule(p, (-122, 96, 0), (-190, 29, 0), 42, 55), 30)
    tail = smooth(tail, capsule(p, (-190, 29, 0), (-199, -70, 0), 55, 62), 34)
    tail = smooth(tail, capsule(p, (-199, -70, 0), (-158, -141, 0), 62, 59), 35)
    tail = smooth(tail, capsule(p, (-158, -141, 0), (-91, -157, 0), 59, 39), 29)
    tail = smooth(tail, capsule(p, (-91, -157, 0), (-68, -120, 0), 39, 14), 21)
    return smooth(d, tail, 22)
