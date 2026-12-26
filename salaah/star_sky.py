"""The pictures two children light in the sky, star by star, in Star Rally's "Together" game.

A picture is a few lines in a box 100 wide and 100 high. Stars are set out evenly along the lines, and each
time the star is hit a few more of them are lit, from all over the picture, so that it cannot be told at
once what it will be. When the last is lit the lines are drawn between them.

No people in any of them. No Qt until something is painted.
"""
from __future__ import annotations

import math
import random

STARS = 60


def _arc(cx, cy, rx, ry, a, b, n=18):
    """Degrees, clockwise on the screen, 0 to the right."""
    return [(cx + rx * math.cos(math.radians(a + (b - a) * i / n)),
             cy + ry * math.sin(math.radians(a + (b - a) * i / n))) for i in range(n + 1)]


def _smooth(points, n=6, closed=False):
    """A curve through the points."""
    p = list(points)
    p = [p[-1], *p, p[0], p[1]] if closed else [p[0], *p, p[-1]]
    out = []
    for i in range(1, len(p) - 2):
        a, b, c, d = p[i - 1:i + 3]
        for k in range(n):
            t = k / n
            out.append(tuple(0.5 * (2 * b[j] + (c[j] - a[j]) * t + (2 * a[j] - 5 * b[j] + 4 * c[j] - d[j]) * t * t
                                    + (3 * b[j] - a[j] - 3 * c[j] + d[j]) * t ** 3) for j in (0, 1)))
    return out + [p[-2]]


def _frond(way, high, long, drop):
    return _smooth([(50, 34), (50 + way * long * .45, 34 - high), (50 + way * long, 34 - high + drop)], 8)


def _petal(a):
    r, turn = [(0, 0), (7, -9), (0, -21), (-7, -9), (0, 0)], math.radians(a)
    return _smooth([(50 + x * math.cos(turn) - y * math.sin(turn), 32 + x * math.sin(turn) + y * math.cos(turn)) for x, y in r], 6)


PICTURES = {
    "mosque": [[(4, 94), (96, 94)], [(26, 94), (26, 58), (74, 58), (74, 94)],
               _smooth([(30, 58), (27, 46), (34, 34), (50, 20), (66, 34), (73, 46), (70, 58)], 6), [(50, 20), (50, 10)],
               [(42, 94), (42, 78), (50, 68), (58, 78), (58, 94)],
               [(9, 94), (9, 30), (13.5, 18), (18, 30), (18, 94)], [(82, 94), (82, 30), (86.5, 18), (91, 30), (91, 94)],
               [(7, 44), (20, 44)], [(80, 44), (93, 44)]],
    "moon": [_arc(46, 52, 40, 40, 38, 322, 34), _arc(60, 52, 31, 31, 52, 308, 28)[::-1],
             [(76 + (12 if i % 2 == 0 else 5) * math.sin(math.pi * i / 5), 50 - (12 if i % 2 == 0 else 5) * math.cos(math.pi * i / 5))
              for i in range(11)]],
    "lantern": [_arc(50, 9, 6, 6, 0, 360, 12), [(50, 15), (50, 20)], [(32, 34), (50, 20), (68, 34), (32, 34)],
                [(34, 34), (26, 52), (34, 82), (66, 82), (74, 52), (66, 34)], [(50, 34), (50, 82)], [(26, 52), (74, 52)],
                [(30, 82), (26, 94), (74, 94), (70, 82)]],
    "kaaba": [[(16, 26), (62, 34), (62, 94), (16, 84), (16, 26)], [(62, 34), (88, 24), (88, 80), (62, 94)],
              [(16, 26), (42, 17), (88, 24)], [(16, 41), (62, 49), (88, 38)], [(16, 48), (62, 57), (88, 45)],
              [(40, 89), (40, 62), (52, 64), (52, 91)]],
    "palm": [_smooth([(46, 95), (49, 74), (48, 54), (50, 34)], 6), _smooth([(56, 95), (57, 74), (53, 54), (50, 34)], 6),
             _frond(1, 14, 38, 24), _frond(-1, 14, 38, 24), _frond(1, 24, 30, 14), _frond(-1, 24, 30, 14),
             _frond(1, 2, 28, 30), _frond(-1, 2, 28, 30), [(28, 95), (76, 95)]],
    "camel": [_smooth([(12, 33), (14, 27), (22, 23), (28, 27), (28, 37), (30, 50), (38, 53), (45, 46), (52, 32), (58, 24),
                       (64, 32), (70, 46), (80, 50), (86, 60), (90, 74)], 5),
              _smooth([(12, 33), (16, 36), (22, 36), (22, 48), (26, 62), (34, 66)], 5),
              [(34, 66), (33, 80), (33, 95), (39, 95), (40, 80), (43, 68)], _smooth([(43, 68), (55, 70), (68, 67)], 5),
              [(68, 67), (71, 80), (69, 95), (75, 95), (78, 80), (82, 66), (84, 58)], [(24, 23), (26, 17), (29, 24)]],
    "boat": [_smooth([(8, 68), (20, 72), (50, 74), (80, 72), (94, 66)], 5), _smooth([(8, 68), (18, 84), (32, 89), (68, 89), (82, 83), (94, 66)], 5),
             [(48, 73), (48, 8)], _smooth([(48, 8), (66, 26), (78, 46), (84, 62)], 5), [(84, 62), (52, 64)],
             _smooth([(44, 16), (32, 34), (18, 60)], 5), [(18, 60), (44, 64)], _smooth([(2, 96), (14, 93), (26, 96), (38, 93), (50, 96), (62, 93), (74, 96), (86, 93), (98, 96)], 4)],
    "flower": [*[_petal(a) for a in range(0, 360, 60)], _arc(50, 32, 5, 5, 0, 360, 10), _smooth([(50, 54), (52, 74), (49, 96)], 6),
               _smooth([(51, 80), (62, 66), (78, 64), (70, 78), (51, 82)], 5), _smooth([(50, 88), (38, 74), (22, 74), (32, 86), (50, 90)], 5)],
}
NAMES = tuple(PICTURES)


def _along(line, gap):
    """Points about [gap] apart along a line, its two ends among them."""
    long = [0.0]
    for a, b in zip(line, line[1:]):
        long.append(long[-1] + math.dist(a, b))
    n, out, k = max(1, round(long[-1] / gap)), [], 0
    for i in range(n + 1):
        d = long[-1] * i / n
        while k < len(long) - 2 and long[k + 1] < d:
            k += 1
        t = (d - long[k]) / ((long[k + 1] - long[k]) or 1)
        out.append(tuple(line[k][j] + (line[k + 1][j] - line[k][j]) * t for j in (0, 1)))
    return out


def stars_of(which: int) -> list[tuple]:
    """The stars of a picture, in the order they are lit. The same on every mat."""
    name = NAMES[which % len(NAMES)]
    if name not in _made:
        lines = PICTURES[name]
        total = sum(math.dist(a, b) for line in lines for a, b in zip(line, line[1:]))
        found: list[tuple] = []
        for line in lines:
            for p in _along(line, total / STARS):
                if all(math.dist(p, q) > total / STARS * .45 for q in found):
                    found.append(p)
        random.Random(name).shuffle(found)
        _made[name] = found
    return _made[name]


_made: dict[str, list] = {}


def lit_after(which: int, hits: int, needed: int) -> int:
    """How many of its stars are lit after so many hits."""
    return math.ceil(len(stars_of(which)) * min(hits, needed) / max(1, needed))
