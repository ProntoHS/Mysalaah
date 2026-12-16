#!/usr/bin/env python3
"""Draws the Prophet Adam and Prophet Yusuf tiles and their labels for the Knowledge menu (3.03).

    python3 tools/build_adam_yusuf_tiles.py OUT_DIR

Same sizes, frames and lettering as tools/build_nuh_musa_tiles.py (which it borrows from).
ADAM: a seedling with two leaves rising from a mound of earth, with soft rays behind it. No tree is named
      and no fruit shown (the brief's page 7), and no figure.
YUSUF: the dream of the first verse: a sun, a crescent moon and exactly eleven stars in an arc over a hill
      line, the stars twinkling in turn. No figure.
Every motion is a whole number of cycles in the 48 frames.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_isa_tile as B  # noqa: E402
import build_nuh_musa_tiles as M  # noqa: E402

N, MS = B.N, B.MS
canvas = M.canvas

LABELS = {
    "adam": {"en": "Prophet Adam", "fr": "Le prophète Adam", "es": "El profeta Adán", "pt": "O profeta Adão",
             "ru": "Пророк Адам", "ur": "حضرت آدم", "hi": "नबी आदम", "bn": "নবী আদম", "zh": "先知阿丹",
             "ar": "النبي آدم"},
    "yusuf": {"en": "Prophet Yusuf", "fr": "Le prophète Youssouf", "es": "El profeta Yusuf",
              "pt": "O profeta Yusuf", "ru": "Пророк Юсуф", "ur": "حضرت یوسف", "hi": "नबी यूसुफ़",
              "bn": "নবী ইউসুফ", "zh": "先知优素福", "ar": "النبي يوسف"},
}

LIGHT_A = dict(ground=0, mound=150, stem=0, leaf=0, ray=0, spark=0)
COLOUR_A = dict(ground=(255, 255, 255), mound=(170, 120, 80), stem=(110, 200, 90), leaf=(120, 220, 100),
                ray=(255, 230, 140), spark=(255, 255, 255))
LIGHT_Y = dict(hill=0, sun=0, moon=0, star=0)
COLOUR_Y = dict(hill=(150, 110, 80), sun=(255, 196, 46), moon=(255, 245, 190), star=(255, 255, 255))


def adam(i, ink, colour):
    t = 2 * math.pi * i / N
    im, line, poly, dot = canvas(colour)
    cx, base = 140, 150
    s = 1 + 0.12 * math.sin(t)
    for k in range(9):                                   # soft rays behind the seedling
        a = math.pi + math.pi / 8 * k
        r0, r1 = 60, (92 + (10 if k % 2 == 0 else 0)) * s
        line([(cx + r0 * math.cos(a), base - 28 + r0 * math.sin(a)),
              (cx + r1 * math.cos(a), base - 28 + r1 * math.sin(a))], ink["ray"], 3.4)
    line([(34, 168), (246, 168)], ink["ground"], 5)
    poly([(70, 168), (100, 146), (180, 146), (210, 168)], ink["mound"])
    sway = 3.0 * math.sin(t)
    top = (cx + sway, 78)
    line([(cx, 148), (cx + sway * 0.5, 112), top], ink["stem"], 5)
    for side in (-1, 1):                                  # two leaves
        p0 = (cx + sway * 0.7, 100)
        p1 = (cx + side * 30 + sway, 78 + 4 * math.sin(t + side))
        p2 = (cx + side * 44 + sway, 96)
        poly([p0, (p1[0] - side * 6, p1[1] - 10), p1, p2, (p1[0] - side * 4, p1[1] + 14)], ink["leaf"])
    for (x, y, ph) in ((60, 60, 0.0), (220, 66, 2.1), (200, 30, 4.2), (84, 36, 1.0)):
        r = 2.4 * (0.6 + 0.4 * math.sin(2 * t + ph))
        dot(x, y, max(r, 0.4), ink["spark"])
    return im.resize((M.W, M.H), M.Image.LANCZOS)


def yusuf(i, ink, colour):
    t = 2 * math.pi * i / N
    im, line, poly, dot = canvas(colour)
    line([(24, 172), (60, 156), (110, 164), (160, 152), (210, 162), (256, 150)], ink["hill"], 5)
    dot(38, 54, 16 + 1.2 * math.sin(t), ink["sun"])           # the sun
    for k in range(8):
        a = math.pi / 4 * k + t / 6
        line([(38 + 22 * math.cos(a), 54 + 22 * math.sin(a)), (38 + 29 * math.cos(a), 54 + 29 * math.sin(a))],
             ink["sun"], 3)
    dot(242, 54, 15, ink["moon"])                              # a crescent: a disc, then a bite
    dot(248, 49, 12, 255 if not colour else (0, 0, 0))
    for k in range(11):                                        # exactly eleven stars in an arc
        a = math.pi * (0.12 + 0.76 * k / 10)
        x, y = 140 - 62 * math.cos(a), 134 - 78 * math.sin(a)
        r = 4.6 + 1.6 * math.sin(t * 2 + k * 0.9)
        for d in (0, math.pi / 4):
            line([(x - r * math.cos(d), y - r * math.sin(d)), (x + r * math.cos(d), y + r * math.sin(d))],
                 ink["star"], 2.6)
            line([(x + r * math.sin(d), y - r * math.cos(d)), (x - r * math.sin(d), y + r * math.cos(d))],
                 ink["star"], 2.6)
    return im.resize((M.W, M.H), M.Image.LANCZOS)


def main() -> int:
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    for name, draw, light, colour in (("adam", adam, LIGHT_A, COLOUR_A), ("yusuf", yusuf, LIGHT_Y, COLOUR_Y)):
        for kind, ink, c in (("light", light, False), ("colour", colour, True)):
            frames = [draw(i, ink, c) for i in range(N)]
            frames[0].save(out / f"{name}-{kind}.gif", save_all=True, append_images=frames[1:], loop=0,
                           duration=MS, disposal=1)
        B.LABELS = LABELS[name]
        for lang in B.LABELS:
            B.label(lang).save(out / f"{name}.{lang}.png")
    print("wrote", out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
