#!/usr/bin/env python3
"""The Children menu's words, laid into the eight-slot tiles of 3.22.

    python3 tools/build_children_words.py OLDWORDS OLDMENU.json

The six labels in ten languages are CUT OUT of the pictures that already shipped for the six big
tiles and set into the narrower ones -- the same lettering, no new strings. A label too wide for
its tile goes on two lines, split at a space; a right-to-left language reads its right-hand piece
first. All six of a language are scaled by one factor so they match.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
LANGS = "ar bn en es fr hi pt ru ur zh".split()
RTL = ("ar", "ur")
WIDE = 435 - 2 * 30          # the words zone: the tile less 30 px each side
TALL = 78                    # of the 110 px zone, clear of the frame
SCALE = 0.86                 # the most a label is drawn at, of its size on the big tiles
CENTRE_UP = 70               # the label's middle, above the tile's bottom edge


def cut(image: Image.Image, box) -> Image.Image:
    x0, y0, x1, y1 = box
    part = image.crop((x0 + 14, y0 + 300, x1 - 14, y1 - 12))
    solid = part.getchannel("A").point(lambda v: 255 if v > 40 else 0).getbbox()
    return part.crop(solid)


def split(label: Image.Image, rtl: bool):
    """The two lines of [label] at the space that evens them best, or None if it has no space."""
    alpha = label.getchannel("A").point(lambda v: 255 if v > 40 else 0)
    wide, tall = alpha.size
    empty = [alpha.crop((x, 0, x + 1, tall)).getbbox() is None for x in range(wide)]
    gaps, start = [], None
    for x, is_empty in enumerate(empty + [False]):
        if is_empty and start is None:
            start = x
        elif not is_empty and start is not None:
            if x - start >= 9:                     # a space, not the gap between two letters
                gaps.append((start, x))
            start = None
    if not gaps:
        return None
    a, b = min(gaps, key=lambda g: max(g[0], wide - g[1]))
    halves = [label.crop((0, 0, a, tall)), label.crop((b, 0, wide, tall))]
    halves = [h.crop(h.getchannel("A").point(lambda v: 255 if v > 40 else 0).getbbox())
              for h in halves]
    return halves[::-1] if rtl else halves


def stack(lines, gap=6) -> Image.Image:
    wide = max(l.width for l in lines)
    tall = sum(l.height for l in lines) + gap * (len(lines) - 1)
    out = Image.new("RGBA", (wide, tall), (255, 255, 255, 0))
    y = 0
    for line in lines:
        out.paste(line, ((wide - line.width) // 2, y))
        y += line.height + gap
    return out


def main(old_words: str, old_menu: str) -> None:
    before = json.loads(Path(old_menu).read_text(encoding="utf-8"))["tiles"]
    now = json.loads((ROOT / "assets/children/menu.json").read_text(encoding="utf-8"))
    for lang in LANGS:
        source = Image.open(Path(old_words) / f"{lang}.png").convert("RGBA")
        labels = {name: cut(source, box) for name, box in before.items()}
        for name, label in labels.items():
            if label.width * SCALE > WIDE:
                lines = split(label, lang in RTL)
                if lines:
                    labels[name] = stack(lines)
        sheet = Image.new("RGBA", tuple(now["size"]), (255, 255, 255, 0))
        for name, label in labels.items():
            s = min(SCALE, WIDE / label.width, TALL / label.height)
            small = label.resize((max(1, round(label.width * s)), max(1, round(label.height * s))),
                                 Image.LANCZOS)
            x0, _y0, x1, y1 = now["tiles"][name]
            sheet.alpha_composite(small, ((x0 + x1 - small.width) // 2,
                                          y1 - CENTRE_UP - small.height // 2))
        sheet.save(ROOT / "assets/children/words" / f"{lang}.png")
        print(lang, {n: l.size for n, l in labels.items()})


if __name__ == "__main__":
    main(*sys.argv[1:3])
