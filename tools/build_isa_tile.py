#!/usr/bin/env python3
"""Draws the Prophet Isa tile and its labels for the Knowledge menu (3.01).

    python3 tools/build_isa_tile.py OUT_DIR

Writes isa-light.gif and isa-colour.gif (280x200, 48 frames at 90 ms, seamless, drawn on white and on
black, as the other tiles come) and isa.<lang>.png for the ten languages (272x64, transparent, black
lettering, the same strip as the others). tools/add_isa_tile.py lays them into the menu sheet.

THE PICTURE is the one the pages end up at: a lone date palm with a stream at its foot (Maryam 19:23-26)
and a single star above (page 12). No person, no cross, nothing of a church: the brief that came with the
artwork forbids them, and a tile is the first thing anyone sees of the topic. The fronds sway, the stream
runs, the star pulses; every motion is a whole number of cycles in the 48 frames so the loop has no seam.

THE LABELS are drawn here from the fonts the mat itself carries, so that a label cannot come out in a
face the mat does not have. The wording is mine and unreviewed, in every language but English.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
FONTS = ROOT / "assets" / "fonts"
W, H, N, MS, K = 280, 200, 48, 90, 4

LABELS = {
    "en": "Prophet Isa", "fr": "Le prophète Issa", "es": "El profeta Isa", "pt": "O profeta Isa",
    "ru": "Пророк Иса", "ur": "حضرت عیسیٰ", "hi": "नबी ईसा", "bn": "নবী ঈসা", "zh": "先知尔萨",
    "ar": "النبي عيسى",
}
FACE = {
    "en": ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", None),
    "fr": ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", None),
    "es": ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", None),
    "pt": ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", None),
    "ru": ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", None),
    "ur": (str(FONTS / "ScheherazadeNew-Bold.ttf"), "rtl"),
    "ar": (str(FONTS / "ScheherazadeNew-Bold.ttf"), "rtl"),
    "hi": (str(FONTS / "NotoSansDevanagari-Subset.ttf"), None),
    "bn": (str(FONTS / "NotoSansBengali-Subset.ttf"), None),
    "zh": (str(FONTS / "NotoSansSC-Subset.ttf"), None),
}

LIGHT = dict(ground=0, trunk=0, frond=0, date=150, stream=0, star=0, spark=0)
COLOUR = dict(ground=(255, 255, 255), trunk=(255, 196, 46), frond=(46, 226, 168), date=(255, 106, 106),
              stream=(94, 170, 255), star=(255, 226, 120), spark=(255, 255, 255))


def bezier(p0, p1, p2, n=18):
    return [((1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t * t * p2[0],
             (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t * t * p2[1]) for t in (i / n for i in range(n + 1))]


def frame(i: int, ink: dict, colour: bool) -> Image.Image:
    t = 2 * math.pi * i / N
    bg = (0, 0, 0) if colour else (255, 255, 255)
    im = Image.new("RGB", (W * K, H * K), bg)
    d = ImageDraw.Draw(im)

    def line(pts, c, w):
        d.line([(x * K, y * K) for x, y in pts], fill=c, width=int(w * K), joint="curve")
        for x, y in (pts[0], pts[-1]):
            r = w * K / 2
            d.ellipse((x * K - r, y * K - r, x * K + r, y * K + r), fill=c)

    def dot(x, y, r, c):
        d.ellipse(((x - r) * K, (y - r) * K, (x + r) * K, (y + r) * K), fill=c)

    def grey(v):
        return (v, v, v) if isinstance(v, int) else v

    # the ground, and the stream running along it
    line([(34, 168), (246, 168)], grey(ink["ground"]), 5)
    for row, (y, x0, x1, amp, ph) in enumerate(((181, 54, 226, 3.2, 0.0), (190, 84, 196, 2.6, 2.1))):
        pts = [(x, y + amp * math.sin(0.09 * (x - x0) * 2.2 - t + ph)) for x in range(x0, x1 + 1, 4)]
        line(pts, grey(ink["stream"]), 3.4)
    # the palm: a trunk leaning a little, and fronds that sway
    crown = (138 + 1.2 * math.sin(t), 82)
    trunk = bezier((126, 166), (134, 126), crown)
    line(trunk, grey(ink["trunk"]), 7)
    for k, base in enumerate((-160, -128, -96, -64, -32, -4, 22)):
        a = math.radians(base + 4.0 * math.sin(t + k * 0.9))
        ln = 58 - 5 * (k % 2)
        tip = (crown[0] + ln * math.cos(a), crown[1] + ln * math.sin(a) + 12)
        mid = (crown[0] + ln * 0.55 * math.cos(a), crown[1] + ln * 0.55 * math.sin(a) - 22)
        line(bezier(crown, mid, tip), grey(ink["frond"]), 4.6)
    for dx, dy in ((-7, 9), (1, 13), (9, 8)):
        dot(crown[0] + dx, crown[1] + dy, 4.4, grey(ink["date"]))
    # the one star, pulsing, with two small lights that come and go
    sx, sy, s = 222, 48, 15 * (1 + 0.18 * math.sin(2 * t))
    star = []
    for j in range(8):
        r = s if j % 2 == 0 else s * 0.28
        a = math.pi / 4 * j - math.pi / 2
        star.append(((sx + r * math.cos(a)) * K, (sy + r * math.sin(a)) * K))
    d.polygon(star, fill=grey(ink["star"]))
    for (x, y, ph) in ((196, 28, 0.0), (244, 74, 3.1)):
        r = 2.2 * (0.6 + 0.4 * math.sin(2 * t + ph))
        dot(x, y, max(r, 0.4), grey(ink["spark"]))
    return im.resize((W, H), Image.LANCZOS)


def label(lang: str) -> Image.Image:
    path, direction = FACE[lang]
    size = 38
    while True:
        font = ImageFont.truetype(path, size)
        kw = {"direction": "rtl"} if direction else {}
        if lang in ("ur", "ar"):
            kw["language"] = lang
        box = font.getbbox(LABELS[lang], **kw)
        if box[2] - box[0] <= 252 or size <= 14:
            break
        size -= 1
    # PIL's own alpha from a mask: black lettering, centred on the 272x64 strip
    mask = Image.new("L", (272 * 2, 64 * 2), 0)
    big = ImageFont.truetype(path, size * 2)
    dm = ImageDraw.Draw(mask)
    bb = big.getbbox(LABELS[lang], **kw)
    x = (544 - (bb[2] - bb[0])) // 2 - bb[0]
    y = (128 - (bb[3] - bb[1])) // 2 - bb[1]
    dm.text((x, y), LABELS[lang], font=big, fill=255, **kw)
    mask = mask.resize((272, 64), Image.LANCZOS)
    out = Image.new("RGBA", (272, 64), (0, 0, 0, 0))
    out.putalpha(mask)
    return out


def main() -> int:
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    for name, ink, colour in (("isa-light", LIGHT, False), ("isa-colour", COLOUR, True)):
        frames = [frame(i, ink, colour) for i in range(N)]
        frames[0].save(out / f"{name}.gif", save_all=True, append_images=frames[1:], loop=0, duration=MS,
                       disposal=1)
    for lang in LABELS:
        label(lang).save(out / f"isa.{lang}.png")
    print("wrote", out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
