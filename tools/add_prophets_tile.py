#!/usr/bin/env python3
"""Puts the Prophets tile into the Knowledge menu's films and takes the six prophets' tiles out (3.06).

    python3 tools/add_prophets_tile.py TILES_DIR            # rewrites the films
    python3 tools/add_prophets_tile.py TILES_DIR --check    # says what it would do

TILES_DIR is the output of tools/build_prophets.py: prophets-light.gif, prophets-colour.gif and the ten
prophets.<lang>.png label strips.

The six slots of Muhammad (seerah), Isa, Nuh, Musa, Adam and Yusuf are overwritten, frame by frame, with the
pixels of the EMPTY slot spare15 -- every empty square of the sheet is the same drawing, which this checks.
The Muhammad slot (top right) then gets the Prophets picture and its label and is renamed `prophets`; the
other five are renamed spare10 to spare14. The words layers (words/<lang>.png, which the colour theme lays
white lettering from) are cleared over the six slots and given the Prophets label.

Run ONCE: a second run finds `seerah` gone from menu.json.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
KNOW = ROOT / "assets" / "knowledge-menu"
GONE = ("seerah", "isa", "nuh", "musa", "adam", "yusuf")
RENAME = {"seerah": "prophets", "isa": "spare10", "nuh": "spare11", "musa": "spare12", "adam": "spare13",
          "yusuf": "spare14"}
EMPTY = "spare15"
ART_AT, LABEL_AT = (12, 14), (16, 216)
ART_SIZE, LABEL_SIZE, FRAMES = (280, 200), (272, 64), 48
GREYS = (0, 96, 176, 255)


def frames_of(path: Path):
    from PIL import Image, ImageSequence
    with Image.open(path) as film:
        frames, held = [], []
        for f in ImageSequence.Iterator(film):
            frames.append(f.convert("RGB"))
            held.append(f.info.get("duration", 100))
        return frames, held


def write(path: Path, frames, held, colour: bool) -> None:
    from PIL import Image
    if colour:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from install_colour_film import squeeze
        kept = squeeze(frames, 128)
    else:
        shades = Image.new("P", (1, 1))
        shades.putpalette([v for g in GREYS for v in (g, g, g)] + [0] * (768 - 3 * len(GREYS)))
        kept = [f.convert("L").convert("RGB").quantize(palette=shades, dither=Image.Dither.NONE) for f in frames]
    kept[0].save(path, format="GIF", save_all=True, append_images=kept[1:], loop=0, duration=held,
                 optimize=True, disposal=1)


def blank(frames, meta) -> None:
    """Every slot in GONE becomes the empty slot's drawing, frame by frame."""
    ex0, ey0, ex1, ey1 = meta["tiles"][EMPTY]
    for i, frame in enumerate(frames):
        empty = frame.crop((ex0, ey0, ex1, ey1))
        for name in GONE:
            x0, y0, _, _ = meta["tiles"][name]
            frame.paste(empty, (x0, y0))


def main() -> int:
    from PIL import Image, ImageChops
    ap = argparse.ArgumentParser()
    ap.add_argument("tiles")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    tiles = Path(args.tiles)
    meta = json.loads((KNOW / "menu.json").read_text(encoding="utf-8"))
    if "seerah" not in meta["tiles"]:
        print("seerah is gone: the Prophets tile is already in", file=sys.stderr)
        return 1
    sizes = {tuple(b[2] - b[0] for b in (meta["tiles"][n],)) + tuple(b[3] - b[1] for b in (meta["tiles"][n],))
             for n in GONE + (EMPTY,)}
    assert sizes == {(304, 294)}, sizes
    art = {k: frames_of(tiles / f"prophets-{k}.gif")[0] for k in ("light", "colour")}
    for k, sheet in art.items():
        assert len(sheet) == FRAMES and sheet[0].size == ART_SIZE, (k, len(sheet), sheet[0].size)

    def strip(lang: str):
        im = Image.open(tiles / f"prophets.{lang}.png").convert("RGBA")
        assert im.size == LABEL_SIZE, (lang, im.size)
        return im.getchannel("A")

    x0, y0, _, _ = meta["tiles"]["seerah"]
    box = (x0 + ART_AT[0], y0 + ART_AT[1], x0 + ART_AT[0] + ART_SIZE[0], y0 + ART_AT[1] + ART_SIZE[1])
    # the empty slots must all be the same drawing, or copying one over the others is wrong
    for film in sorted(meta["films"].values()) + ["menu-colour.gif"]:
        frames, _ = frames_of(KNOW / film)
        ref = None
        for i in (0, 17, 33):
            crops = [frames[i].crop(tuple(meta["tiles"][n])) for n in ("spare15", "spare16", "spare17")]
            assert not ImageChops.difference(crops[0], crops[1]).getbbox(), (film, i, "spare15 vs spare16")
            assert not ImageChops.difference(crops[0], crops[2]).getbbox(), (film, i, "spare15 vs spare17")
    for lang, film in sorted(meta["films"].items()):
        frames, held = frames_of(KNOW / film)
        assert len(frames) == FRAMES, film
        blank(frames, meta)
        alpha = strip(lang)
        for i, frame in enumerate(frames):
            frame.paste(ImageChops.darker(frame.crop(box), art["light"][i]), box[:2])
            frame.paste((0, 0, 0), (x0 + LABEL_AT[0], y0 + LABEL_AT[1]), alpha)
        print(f"{film}: {len(frames)} frames", flush=True)
        if not args.check:
            write(KNOW / film, frames, held, False)
    frames, held = frames_of(KNOW / "menu-colour.gif")
    blank(frames, meta)
    for i, frame in enumerate(frames):
        frame.paste(ImageChops.lighter(frame.crop(box), art["colour"][i]), box[:2])
    print(f"menu-colour.gif: {len(frames)} frames", flush=True)
    if not args.check:
        write(KNOW / "menu-colour.gif", frames, held, True)
    for lang in sorted(meta["films"]):
        words = Image.open(KNOW / "words" / f"{lang}.png").convert("RGBA")
        for name in GONE:
            gx0, gy0, gx1, gy1 = meta["tiles"][name]
            words.paste((0, 0, 0, 0), (gx0, gy0, gx1, gy1))
        white = Image.new("RGBA", LABEL_SIZE, (255, 255, 255, 0))
        white.putalpha(strip(lang))
        words.alpha_composite(white, (x0 + LABEL_AT[0], y0 + LABEL_AT[1]))
        if not args.check:
            words.save(KNOW / "words" / f"{lang}.png", optimize=True)
    if not args.check:
        film, _ = frames_of(KNOW / "menu.gif")
        film[0].crop(tuple(meta["tiles"]["seerah"])).convert("RGBA").save(KNOW / "prophets.png", optimize=True)
        for name in GONE:
            (KNOW / f"{name}.png").unlink(missing_ok=True)
        meta["tiles"] = {RENAME.get(k, k): v for k, v in meta["tiles"].items()}
        (KNOW / "menu.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
        print("menu.json: seerah is now prophets; isa, nuh, musa, adam, yusuf are spare10 to spare14")
    return 0


if __name__ == "__main__":
    sys.exit(main())
