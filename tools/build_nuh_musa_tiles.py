#!/usr/bin/env python3
"""Draws the Prophet Nuh and Prophet Musa tiles and their labels for the Knowledge menu (3.02).

    python3 tools/build_nuh_musa_tiles.py OUT_DIR

Same sizes, frames and lettering as tools/build_isa_tile.py, which it borrows its labels and fonts
from; tools/add_nuh_musa_tiles.py lays the results into the menu sheet.

NUH: the ship on the water (the pages' ship: a broad dark hull, small square windows, a flat roof and
nothing on it) over waves that roll. No dove, olive branch or rainbow, and no post on the roof: the
briefs rule them out, and a plain roof cannot be taken for anything else.
MUSA: a plain staff leaning on a rock with a soft burst of light beside it (page 5). No hand, no snake,
no flame.
Neither tile has a person in it. Every motion is a whole number of cycles in the 48 frames.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_isa_tile as B  # noqa: E402

W, H, N, MS, K = B.W, B.H, B.N, B.MS, B.K

LABELS = {
    "nuh": {"en": "Prophet Nuh", "fr": "Le prophète Nouh", "es": "El profeta Nuh", "pt": "O profeta Nuh",
            "ru": "Пророк Нух", "ur": "حضرت نوح", "hi": "नबी नूह", "bn": "নবী নূহ", "zh": "先知努哈",
            "ar": "النبي نوح"},
    "musa": {"en": "Prophet Musa", "fr": "Le prophète Moussa", "es": "El profeta Musa", "pt": "O profeta Musa",
             "ru": "Пророк Муса", "ur": "حضرت موسیٰ", "hi": "नबी मूसा", "bn": "নবী মূসা", "zh": "先知穆萨",
             "ar": "النبي موسى"},
}

LIGHT_N = dict(wave=0, hull=0, deck=150, window=255, roof=0, ground=0)
COLOUR_N = dict(wave=(94, 170, 255), hull=(255, 196, 46), deck=(255, 150, 70), window=(255, 240, 160),
                roof=(255, 255, 255), ground=(255, 255, 255))
LIGHT_M = dict(ground=0, staff=0, rock=150, burst=0, spark=0)
COLOUR_M = dict(ground=(255, 255, 255), staff=(255, 196, 46), rock=(170, 120, 80), burst=(255, 240, 150),
                spark=(255, 255, 255))


def canvas(colour):
    im = Image.new("RGB", (W * K, H * K), (0, 0, 0) if colour else (255, 255, 255))
    d = ImageDraw.Draw(im)

    def grey(v):
        return (v, v, v) if isinstance(v, int) else v

    def line(pts, c, w):
        d.line([(x * K, y * K) for x, y in pts], fill=grey(c), width=int(w * K), joint="curve")
        for x, y in (pts[0], pts[-1]):
            r = w * K / 2
            d.ellipse((x * K - r, y * K - r, x * K + r, y * K + r), fill=grey(c))

    def poly(pts, c):
        d.polygon([(x * K, y * K) for x, y in pts], fill=grey(c))

    def dot(x, y, r, c):
        d.ellipse(((x - r) * K, (y - r) * K, (x + r) * K, (y + r) * K), fill=grey(c))

    return im, line, poly, dot


def nuh(i, ink, colour):
    t = 2 * math.pi * i / N
    im, line, poly, dot = canvas(colour)
    rock = 2.2 * math.sin(t)
    # the ship, rocking a little: hull, deck, two rows of small windows, a flat roof
    def at(x, y):
        a = math.radians(rock)
        cx, cy = 140, 128
        return (cx + (x - cx) * math.cos(a) - (y - cy) * math.sin(a),
                cy + (x - cx) * math.sin(a) + (y - cy) * math.cos(a))
    bob = 2.0 * math.sin(t + 1.0)
    P = lambda pts: [(x, y + bob) for x, y in (at(*p) for p in pts)]
    poly(P([(48, 124), (232, 124), (210, 158), (70, 158)]), ink["hull"])
    poly(P([(66, 100), (214, 100), (222, 124), (58, 124)]), ink["deck"])
    for r, y in enumerate((106, 116)):
        for k in range(9):
            x = 76 + 16 * k
            poly(P([(x, y), (x + 8, y), (x + 8, y + 6), (x, y + 6)]), ink["window"])
    line(P([(60, 96), (220, 96)]), ink["roof"], 5)
    # the waves, in front and moving
    for row, (y, amp, ph) in enumerate(((160, 5.0, 0.0), (172, 4.2, 2.0), (184, 3.4, 4.1))):
        pts = [(x, y + amp * math.sin(0.085 * x * 2 - t + ph)) for x in range(14, 268, 4)]
        line(pts, ink["wave"], 4.2)
    return im.resize((W, H), Image.LANCZOS)


def musa(i, ink, colour):
    t = 2 * math.pi * i / N
    im, line, poly, dot = canvas(colour)
    line([(34, 168), (246, 168)], ink["ground"], 5)
    # a flat rock, and the staff leaning on it
    poly([(70, 168), (88, 146), (150, 146), (170, 168)], ink["rock"])
    line([(112, 148), (150, 52)], ink["staff"], 6)
    line([(150, 52), (156, 40), (170, 36), (180, 44)], ink["staff"], 6)
    # the burst of light beside it: soft rays that breathe, and a star that flares
    cx, cy = 204, 104
    s = 1 + 0.16 * math.sin(2 * t)
    for k in range(12):
        a = math.pi / 6 * k + 0.2
        r0, r1 = 22 * s, (36 + (8 if k % 2 == 0 else 0)) * s
        line([(cx + r0 * math.cos(a), cy + r0 * math.sin(a)), (cx + r1 * math.cos(a), cy + r1 * math.sin(a))],
             ink["burst"], 3.4)
    dot(cx, cy, 12 * s, ink["burst"])
    for (x, y, ph) in ((172, 70, 0.0), (240, 62, 2.2), (236, 140, 4.1)):
        r = 2.4 * (0.6 + 0.4 * math.sin(2 * t + ph))
        dot(x, y, max(r, 0.4), ink["spark"])
    return im.resize((W, H), Image.LANCZOS)


def main() -> int:
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    for name, draw, light, colour in (("nuh", nuh, LIGHT_N, COLOUR_N), ("musa", musa, LIGHT_M, COLOUR_M)):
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
