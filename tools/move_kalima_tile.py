#!/usr/bin/env python3
"""Moves the Six Kalima tile out of the du'a menu's films and into the Knowledge menu's.

    python3 tools/move_kalima_tile.py            # rewrites the films in place
    python3 tools/move_kalima_tile.py --check    # says what it would do, writes nothing

Harry, 11 December 2026: "in the du'as section we have 6 Kalima icon, can you remove it and
place it in knowledge menu next to wu'du -- you will have to do this across all themes."

The tile is part of the DRAWING, not text laid over it, so moving it means changing the films:
every language's du'a film and Knowledge film, and the colour pair. For each one this

  * cuts the Kalima tile out of the du'a film, frame by frame, at the box menu.json gives it,
  * pastes it into the Knowledge film's first empty slot, scaled to that slot, the du'a film's
    frame chosen by position in the loop because the two films do not have the same number of
    frames or the same frame time,
  * and rubs the tile out of the du'a film with the film's own background colour.

IT IS COMPOSITED, NOT REDRAWN. The squares in the two sheets are not quite the same size (311
by 303 against 304 by 294), so the tile is scaled by about 3 per cent. If Harry would rather draw
a Knowledge sheet with Kalima on it by hand, tools/swap_menu_film.py puts it in over the top,
and this is not needed again.

Run it ONCE, on the 2.79 films. A second run finds no Kalima tile in the du'a films and stops.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DUAS = ROOT / "assets" / "duas-menu"
KNOW = ROOT / "assets" / "knowledge-menu"

#: Written down, as in build_menu_film.py, so Pillow does not choose them.
GREYS = (0, 96, 176, 255)


def frames_of(path: Path):
    from PIL import Image, ImageSequence
    with Image.open(path) as film:
        frames, held = [], []
        for frame in ImageSequence.Iterator(film):
            frames.append(frame.convert("RGB"))
            held.append(frame.info.get("duration", 100))
        return frames, held


def write(path: Path, frames, held: list[int], colour: bool) -> None:
    from PIL import Image
    if colour:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from install_colour_film import squeeze
        kept = squeeze(frames, 128)
    else:
        shades = Image.new("P", (1, 1))
        shades.putpalette([v for g in GREYS for v in (g, g, g)] + [0] * (768 - 3 * len(GREYS)))
        kept = [f.convert("L").convert("RGB").quantize(palette=shades, dither=Image.Dither.NONE)
                for f in frames]
    kept[0].save(path, format="GIF", save_all=True, append_images=kept[1:], loop=0,
                 duration=held, optimize=True, disposal=1)


def move(name: str, colour: bool, source_box, slot, check: bool) -> str:
    from PIL import Image
    duas_path, know_path = DUAS / name, KNOW / name
    duas, duas_held = frames_of(duas_path)
    know, know_held = frames_of(know_path)
    sx0, sy0, sx1, sy1 = source_box
    tx0, ty0, tx1, ty1 = slot
    size = (tx1 - tx0, ty1 - ty0)
    pad = 3
    out_know = []
    for i, frame in enumerate(know):
        # The du'a frame at the same point in the loop.
        j = min(len(duas) - 1, int(i / len(know) * len(duas)))
        tile = duas[j].crop((sx0, sy0, sx1, sy1)).resize(size, Image.Resampling.LANCZOS)
        merged = frame.copy()
        merged.paste(tile, (tx0, ty0))
        out_know.append(merged)
    out_duas = []
    for frame in duas:
        cleared = frame.copy()
        ground = cleared.getpixel((5, 5))
        cleared.paste(Image.new("RGB", (sx1 - sx0 + 2 * pad, sy1 - sy0 + 2 * pad), ground),
                      (sx0 - pad, sy0 - pad))
        out_duas.append(cleared)
    if not check:
        write(know_path, out_know, know_held, colour)
        write(duas_path, out_duas, duas_held, colour)
    return f"{name}: {len(duas)} du'a frames -> {len(know)} Knowledge frames"


def move_words(langs, source_box, slot, check: bool) -> None:
    """The colour theme draws the captions as separate white pictures over the film, one per
    language (words/en.png and so on). The Kalima caption goes the same way as the tile."""
    from PIL import Image
    import numpy as np
    sx0, sy0, sx1, sy1 = source_box
    tx0, ty0, tx1, ty1 = slot
    for lang in langs:
        duas_path, know_path = DUAS / "words" / f"{lang}.png", KNOW / "words" / f"{lang}.png"
        duas = Image.open(duas_path).convert("RGBA")
        know = Image.open(know_path).convert("RGBA")
        caption = duas.crop((sx0, sy0, sx1, sy1)).resize((tx1 - tx0, ty1 - ty0),
                                                         Image.Resampling.LANCZOS)
        a = np.array(caption)
        a[..., :3] = np.where(a[..., 3:4] > 0, 255, 0)      # a word picture is white and only white
        know.alpha_composite(Image.fromarray(a), (tx0, ty0))
        blank = Image.new("RGBA", (sx1 - sx0 + 6, sy1 - sy0 + 6), (0, 0, 0, 0))
        duas.paste(blank, (sx0 - 3, sy0 - 3))
        if not check:
            know.save(know_path, optimize=True)
            duas.save(duas_path, optimize=True)
        print(f"words/{lang}.png moved")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--words-only", action="store_true",
                    help="only the caption pictures: for the 2.80 films, already moved")
    args = ap.parse_args()
    if args.words_only:
        duas_json = json.loads((DUAS / "menu.json").read_text(encoding="utf-8"))
        know_json = json.loads((KNOW / "menu.json").read_text(encoding="utf-8"))
        # The du'a menu has already lost its kalima box, so the box is the one it had.
        move_words(sorted(duas_json["films"]), (1638, 710, 1949, 1013),
                   know_json["tiles"]["kalima"], args.check)
        return 0
    duas_json = json.loads((DUAS / "menu.json").read_text(encoding="utf-8"))
    know_json = json.loads((KNOW / "menu.json").read_text(encoding="utf-8"))
    if "kalima" not in duas_json["tiles"]:
        print("the du'a menu has no kalima tile any more; nothing to move", file=sys.stderr)
        return 1
    films = sorted(set(duas_json["films"].values()))
    films.append("menu-colour.gif")
    for name in films:
        print(move(name, name == "menu-colour.gif", duas_json["tiles"]["kalima"],
                   know_json["tiles"]["spare1"], args.check), flush=True)
    move_words(sorted(duas_json["films"]), duas_json["tiles"]["kalima"],
               know_json["tiles"]["spare1"], args.check)
    if not args.check:
        # The boxes follow the pictures: the du'a menu loses its eighteenth, the Knowledge menu
        # names its first spare.
        del duas_json["tiles"]["kalima"]
        renamed = {("kalima" if k == "spare1" else k): v for k, v in know_json["tiles"].items()}
        know_json["tiles"] = renamed
        (DUAS / "menu.json").write_text(json.dumps(duas_json, indent=2) + "\n", encoding="utf-8")
        (KNOW / "menu.json").write_text(json.dumps(know_json, indent=2) + "\n", encoding="utf-8")
        print("menu.json: du'a menu lost kalima; Knowledge menu's spare1 is now kalima")
    return 0


if __name__ == "__main__":
    sys.exit(main())
