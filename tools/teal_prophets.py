#!/usr/bin/env python3
"""Turns the black card of the coloured Prophets tiles deep teal (3.22).

    python3 tools/teal_prophets.py

The fill is radio.CARD_FILL, the one value for every teal card. A pixel is moved toward it by
how close to black it is, so the card becomes the fill exactly, the gold and the white are
left alone, and the soft edges between stay soft. Running it twice changes nothing.
"""
from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image, ImageChops

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from salaah.radio import CARD_FILL                                              # noqa: E402

LIT = 100        # a pixel this bright in any channel is drawing, not card


def main() -> None:
    fill = tuple(int(CARD_FILL[i:i + 2], 16) for i in (1, 3, 5))
    for path in sorted((ROOT / "assets/prophets-menu").glob("*-colour.png")):
        image = Image.open(path).convert("RGBA")
        r, g, b, a = image.split()
        if image.getpixel((image.width // 2, 12))[:3] == fill:
            continue
        brightest = ImageChops.lighter(ImageChops.lighter(r, g), b)
        dark = brightest.point(lambda v: max(0, 255 - v * 255 // LIT))
        bands = [ImageChops.add(band, dark.point(lambda t, c=c: (c * t + 127) // 255))
                 for band, c in zip((r, g, b), fill)]
        Image.merge("RGBA", (*bands, a)).save(path, optimize=True)


if __name__ == "__main__":
    main()
