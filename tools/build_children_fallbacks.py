#!/usr/bin/env python3
"""The Children menu's fallback films, made from the eight-slot see-through ones (3.22).

    python3 tools/build_children_fallbacks.py

The mat shows the see-through films and the tile films. These stand behind them, and must have
the same boxes: the whole-menu sheets (black on white per language, and the coloured one on
black with no captions) and the "-black" set, which is the white line drawing.
"""
from __future__ import annotations

import json
import shutil
from pathlib import Path

from PIL import Image, ImageSequence

HERE = Path(__file__).resolve().parent.parent / "assets" / "children"


def frames(name: str, ground: str, every: int = 3):
    with Image.open(HERE / name) as film:
        for n, frame in enumerate(ImageSequence.Iterator(film)):
            if n % every:
                continue
            flat = Image.new("RGBA", film.size, ground)
            flat.alpha_composite(frame.convert("RGBA"))
            yield flat


def save(name: str, pictures) -> None:
    out = [p.convert("RGB").quantize(8, dither=Image.Dither.NONE) for p in pictures]
    out[0].save(HERE / name, save_all=True, append_images=out[1:], duration=270, loop=0,
                optimize=True, disposal=1)


def main() -> None:
    films = json.loads((HERE / "menu.json").read_text(encoding="utf-8"))["films"]
    save("menu-colour.gif", frames("menu-transparent.webp", "black"))
    line = list(frames("menu-transparent-mono.webp", "white"))
    for lang, name in films.items():
        with Image.open(HERE / "words" / f"{lang}.png") as words:
            ink = Image.new("RGBA", words.size, "black")
            ink.putalpha(words.convert("RGBA").getchannel("A"))
        save(name, [Image.alpha_composite(f, ink) for f in line])
    pairs = [("menu-transparent-mono-white.webp", "menu-transparent-black.webp"),
             ("menu-transparent-1848x1008-mono-white.webp", "menu-transparent-1848x1008-black.webp")]
    for tile in ("timekeeper", "qiblaquest", "jigsaw", "bridge", "pillars", "mosque", "lightletters", "starrally"):
        pairs.append((f"tiles/{tile}-mono-white.webp", f"tiles/{tile}-black.webp"))
    for was, now in pairs:
        shutil.copyfile(HERE / was, HERE / now)


if __name__ == "__main__":
    main()
