#!/usr/bin/env python3
"""The second page of the children's menu (3.39): assets/children-2/, built like the first.

Eight boxes, the same places as page 1. A box with a game has its own small film in tiles/; the
rest are the empty frame ("spare" in menu.json). Run this again after adding a tile: put its name
in GAMES, its films in tiles/ and its names in labels/<tile>.<lang>.png.
"""
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
PAGE = ROOT / "assets" / "children-2"
LANGS = ("en", "ar", "fr", "es", "ur", "hi", "zh", "ru", "pt", "bn")
GAMES = ("wuduguide",)
BOXES = 8
SIZE = (1980, 1080)
#: The names arrived about three quarters of the size of the names on page 1.
ENLARGE, WIDEST = 1.33, 390
#: The middle of a name inside its box, as on page 1.
CENTRE = (217, 391)


def box(i):
    x, y = (60, 535, 1010, 1485)[i % 4], (60, 560)[i // 4]
    return [x, y, x + 435, y + 461]


def names():
    return list(GAMES) + [f"blank{n}" for n in range(1, BOXES - len(GAMES) + 1)]


def words(lang):
    sheet = Image.new("RGBA", SIZE, (0, 0, 0, 0))
    for i, game in enumerate(GAMES):
        label = Image.open(PAGE / "labels" / f"{game}.{lang}.png").convert("RGBA")
        label = label.crop(label.getbbox())
        scale = min(ENLARGE, WIDEST / label.width)
        label = label.resize((round(label.width * scale), round(label.height * scale)),
                             Image.LANCZOS)
        x, y = box(i)[:2]
        sheet.alpha_composite(label, (x + CENTRE[0] - label.width // 2,
                                      y + CENTRE[1] - label.height // 2))
    return sheet


def film(suffix):
    """The whole page as one film: what is shown where the small films cannot be."""
    loaded = []
    for i, name in enumerate(names()):
        file = f"{name}{suffix}.webp" if name in GAMES else f"blank{suffix}.webp"
        source = Image.open(PAGE / "tiles" / file)
        frames = []
        for n in range(getattr(source, "n_frames", 1)):
            source.seek(n)
            frames.append(source.convert("RGBA").resize((435, 461), Image.LANCZOS))
        loaded.append((box(i)[:2], frames))
    out = []
    for n in range(36):
        canvas = Image.new("RGBA", SIZE, (0, 0, 0, 0))
        for at, frames in loaded:
            canvas.alpha_composite(frames[n % len(frames)], tuple(at))
        out.append(canvas)
    return out


def main():
    import json
    (PAGE / "words").mkdir(exist_ok=True)
    for lang in LANGS:
        words(lang).save(PAGE / "words" / f"{lang}.png")
    for suffix in ("", "-black", "-mono", "-mono-white"):
        frames = film(suffix)
        frames[0].save(PAGE / f"menu-transparent{suffix}.webp", save_all=True,
                       append_images=frames[1:], duration=90, loop=0, lossless=True, method=2)
    # What a mat with nothing else would show: the colour page on cream.
    still = []
    for frame in film("")[::3]:
        ground = Image.new("RGBA", SIZE, "#fdf8ec")
        ground.alpha_composite(frame)
        still.append(ground.convert("P", palette=Image.ADAPTIVE))
    still[0].save(PAGE / "menu.gif", save_all=True, append_images=still[1:], duration=270, loop=0)
    described = {"schema": 1, "film": "menu.gif", "size": list(SIZE),
                 "tiles": {game: box(i) for i, game in enumerate(GAMES)},
                 "spare": {name: box(i) for i, name in enumerate(names()) if name not in GAMES}}
    (PAGE / "menu.json").write_text(json.dumps(described, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
