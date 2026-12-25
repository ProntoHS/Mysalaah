#!/usr/bin/env python3
"""Puts a delivered tile into an empty box of the Children or Knowledge menu (3.23).

    python3 tools/add_menu_tile.py children lightletters spare1 TILES_DIR LABELS_DIR
    python3 tools/add_menu_tile.py knowledge-menu angels spare10 TILES_DIR LABELS_DIR

TILES_DIR holds NAME.webp, NAME-mono.webp and NAME-mono-white.webp (see-through, 36 frames, 90 ms);
LABELS_DIR holds NAME.<lang>.png, black lettering on nothing. The box is renamed in menu.json, the
small films copied in, the whole-menu sheets and the words pictures redrawn with the tile in the box,
and (Knowledge menu) the black-and-white fallback films too. The Children menu's fallbacks are made
by tools/build_children_fallbacks.py, which is run after this. Run ONCE.

NAME may be the box's own name, to put a new picture in a box that is taken (3.35). A sixth argument
overrides how much the lettering is scaled up.
"""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

from PIL import Image, ImageSequence

sys.path.insert(0, str(Path(__file__).resolve().parent))
from add_friday_tile import frames_of, write          # noqa: E402

ASSETS = Path(__file__).resolve().parent.parent / "assets"
LABEL_UP = {"children": 70, "knowledge-menu": 46}     # the label's middle above the box's foot
#: The delivered lettering is drawn up to match its neighbours': theirs stands about this much taller.
LABEL_SCALE = {"children": 1.3, "knowledge-menu": 1.14}
SMALL = 1848 / 1980


def film(path: Path) -> list:
    with Image.open(path) as im:
        return [f.convert("RGBA") for f in ImageSequence.Iterator(im)]


def main(menu: str, name: str, slot: str, tiles: str, labels: str, scale: str = "") -> None:
    where = ASSETS / menu
    tiles, labels = Path(tiles), Path(labels)
    meta = json.loads((where / "menu.json").read_text(encoding="utf-8"))
    table = meta["spare"] if slot in meta.get("spare", {}) else meta["tiles"]
    box = table[slot]
    x0, y0, x1, y1 = box

    art = {}
    for suffix in ("", "-mono", "-mono-white"):
        source = tiles / f"{name}{suffix}.webp"
        shutil.copyfile(source, where / "tiles" / source.name)
        art[suffix] = film(source)
    shutil.copyfile(tiles / f"{name}-mono-white.webp", where / "tiles" / f"{name}-black.webp")

    for sheet in sorted(where.glob("menu-transparent*.webp")):
        k = SMALL if "1848" in sheet.name else 1.0
        at = tuple(round(v * k) for v in box)
        stem = sheet.stem.replace("-1848x1008", "")
        suffix = {"menu-transparent": "", "menu-transparent-mono": "-mono",
                  "menu-transparent-mono-white": "-mono-white"}.get(stem)
        if suffix is None:                     # "-black": the set drawn for a black screen
            suffix = "-mono-white"
        with Image.open(sheet) as im:
            held = []
            for f in ImageSequence.Iterator(im):
                f.load()
                held.append(f.info.get("duration", 90))
        frames = film(sheet)
        for i, frame in enumerate(frames):
            tile = art[suffix][i % len(art[suffix])].resize((at[2] - at[0], at[3] - at[1]), Image.LANCZOS)
            frame.paste(tile, at[:2])
        frames[0].save(sheet, format="WEBP", save_all=True, append_images=frames[1:], duration=held,
                       loop=0, quality=88, method=4, lossless=False, exact=True)
        print(sheet.name, len(frames), flush=True)

    def label(lang: str):
        im = Image.open(labels / f"{name}.{lang}.png").convert("RGBA")
        k = float(scale) if scale else LABEL_SCALE[menu]
        im = im.resize((round(im.width * k), round(im.height * k)), Image.LANCZOS)
        im = im.crop(im.getchannel("A").getbbox())      # the slack round the words grows too
        room = x1 - x0 - 30                  # a long name (3.24, Russian) stays inside its box
        if im.width > room:
            im = im.resize((room, round(im.height * room / im.width)), Image.LANCZOS)
        return im.getchannel("A"), ((x0 + x1 - im.width) // 2, y1 - LABEL_UP[menu] - im.height // 2)

    for lang in sorted(meta["films"]):
        words = Image.open(where / "words" / f"{lang}.png").convert("RGBA")
        alpha, at = label(lang)
        white = Image.new("RGBA", alpha.size, (255, 255, 255, 0))
        white.putalpha(alpha)
        words.paste((255, 255, 255, 0), tuple(box))
        words.alpha_composite(white, at)
        words.save(where / "words" / f"{lang}.png", optimize=True)

    if menu == "knowledge-menu":
        size = (x1 - x0, y1 - y0)

        def onto(ground: str, suffix: str) -> list:
            out = []
            for tile in art[suffix]:
                flat = Image.new("RGBA", size, ground)
                flat.alpha_composite(tile.resize(size, Image.LANCZOS))
                out.append(flat.convert("RGB"))
            return out

        line, colour = onto("white", "-mono"), onto("black", "")
        for lang, gif in sorted(meta["films"].items()):
            frames, held = frames_of(where / gif)
            alpha, at = label(lang)
            for i, frame in enumerate(frames):
                frame.paste(line[i % len(line)], (x0, y0))
                frame.paste((0, 0, 0), at, alpha)
            write(where / gif, frames, held, False)
            print(gif, flush=True)
        frames, held = frames_of(where / "menu-colour.gif")
        for i, frame in enumerate(frames):
            frame.paste(colour[i % len(colour)], (x0, y0))
        write(where / "menu-colour.gif", frames, held, True)
        frames, _ = frames_of(where / meta["films"]["en"])
        frames[0].crop(tuple(box)).convert("RGBA").save(where / f"{name}.png", optimize=True)

    if table is meta.get("spare"):
        del meta["spare"][slot]
        meta["tiles"][name] = box
    else:
        meta["tiles"] = {(name if k == slot else k): v for k, v in meta["tiles"].items()}
    (where / "menu.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    print(f"menu.json: {slot} is now {name}")


if __name__ == "__main__":
    main(*sys.argv[1:7])
