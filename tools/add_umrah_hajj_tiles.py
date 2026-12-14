#!/usr/bin/env python3
"""Draws the Umrah and Hajj tiles into the Knowledge menu's films, labels and all (2.92).

    python3 tools/add_umrah_hajj_tiles.py TILES_DIR LABELS_DIR           # rewrites the films
    python3 tools/add_umrah_hajj_tiles.py TILES_DIR LABELS_DIR --check   # says what it would do

TILES_DIR holds umrah-light.gif and umrah-colour.gif (and the hajj pair): 280x200, 48 frames, 90 ms,
drawn on white (light) and on black (colour). LABELS_DIR holds umrah.<lang>.png and hajj.<lang>.png:
272x64, transparent, black lettering. The *-dark.gif files are not used: the mat turns the light film
over for a dark screen by itself, as it does for every other tile.

Each goes into one of the two empty slots of the film -- spare7 and spare8 in menu.json, renamed by
this. The picture is laid on with DARKER (light film) or LIGHTER (colour film) rather than pasted, so
the rounded border of the slot can never be overdrawn by a corner of the picture's ground.

On the light films the label is baked in, in black, as Wu'du's is. On the colour film the words are
the white pictures words/<lang>.png lays over it, so the same lettering is added there.

Run ONCE: the slots are found empty and a second run finds them full.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
KNOW = ROOT / "assets" / "knowledge-menu"
ORDER = (("spare7", "umrah"), ("spare8", "hajj"))
ART_AT = (12, 14)        # where the 280x200 picture sits inside the 304x294 slot
LABEL_AT = (16, 216)     # where the 272x64 strip sits
GREYS = (0, 96, 176, 255)
ART_SIZE, LABEL_SIZE, ART_FRAMES = (280, 200), (272, 64), 48


def frames_of(path: Path, mode="RGB"):
    from PIL import Image, ImageSequence
    with Image.open(path) as film:
        frames, held = [], []
        for f in ImageSequence.Iterator(film):
            frames.append(f.convert(mode))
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
        kept = [f.convert("L").convert("RGB").quantize(palette=shades, dither=Image.Dither.NONE)
                for f in frames]
    kept[0].save(path, format="GIF", save_all=True, append_images=kept[1:], loop=0,
                 duration=held, optimize=True, disposal=1)


def main() -> int:
    from PIL import Image, ImageChops
    ap = argparse.ArgumentParser()
    ap.add_argument("tiles")
    ap.add_argument("labels")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    tiles, labels = Path(args.tiles), Path(args.labels)
    meta = json.loads((KNOW / "menu.json").read_text(encoding="utf-8"))
    if "spare7" not in meta["tiles"]:
        print("spare7 is gone: Umrah and Hajj are already in", file=sys.stderr)
        return 1
    light = {n: frames_of(tiles / f"{n}-light.gif")[0] for _, n in ORDER}
    colour = {n: frames_of(tiles / f"{n}-colour.gif")[0] for _, n in ORDER}
    for n in light:
        for kind, sheet in (("light", light[n]), ("colour", colour[n])):
            assert len(sheet) == ART_FRAMES and sheet[0].size == ART_SIZE, (n, kind, len(sheet), sheet[0].size)

    def strip(name: str, lang: str):
        im = Image.open(labels / f"{name}.{lang}.png").convert("RGBA")
        assert im.size == LABEL_SIZE, (name, lang, im.size)
        return im.getchannel("A")

    for lang, film in sorted(meta["films"].items()):
        frames, held = frames_of(KNOW / film)
        assert len(frames) == ART_FRAMES, film
        for slot, name in ORDER:
            x0, y0, _, _ = meta["tiles"][slot]
            alpha = strip(name, lang)
            for i, frame in enumerate(frames):
                box = (x0 + ART_AT[0], y0 + ART_AT[1], x0 + ART_AT[0] + ART_SIZE[0], y0 + ART_AT[1] + ART_SIZE[1])
                frame.paste(ImageChops.darker(frame.crop(box), light[name][i]), box[:2])
                frame.paste((0, 0, 0), (x0 + LABEL_AT[0], y0 + LABEL_AT[1]), alpha)
        print(f"{film}: {len(frames)} frames", flush=True)
        if not args.check:
            write(KNOW / film, frames, held, False)
    frames, held = frames_of(KNOW / "menu-colour.gif")
    for slot, name in ORDER:
        x0, y0, _, _ = meta["tiles"][slot]
        for i, frame in enumerate(frames):
            box = (x0 + ART_AT[0], y0 + ART_AT[1], x0 + ART_AT[0] + ART_SIZE[0], y0 + ART_AT[1] + ART_SIZE[1])
            frame.paste(ImageChops.lighter(frame.crop(box), colour[name][i]), box[:2])
    print(f"menu-colour.gif: {len(frames)} frames", flush=True)
    if not args.check:
        write(KNOW / "menu-colour.gif", frames, held, True)
    for lang in sorted(meta["films"]):
        words = Image.open(KNOW / "words" / f"{lang}.png").convert("RGBA")
        for slot, name in ORDER:
            x0, y0, _, _ = meta["tiles"][slot]
            white = Image.new("RGBA", LABEL_SIZE, (255, 255, 255, 0))
            white.putalpha(strip(name, lang))
            words.alpha_composite(white, (x0 + LABEL_AT[0], y0 + LABEL_AT[1]))
        if not args.check:
            words.save(KNOW / "words" / f"{lang}.png", optimize=True)
    if not args.check:
        film, _ = frames_of(KNOW / "menu.gif")
        for slot, name in ORDER:
            film[0].crop(tuple(meta["tiles"][slot])).convert("RGBA").save(KNOW / f"{name}.png", optimize=True)
        meta["tiles"] = {dict(ORDER).get(k, k): v for k, v in meta["tiles"].items()}
        (KNOW / "menu.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
        print("menu.json: spare7 and spare8 are now umrah and hajj")
    return 0


if __name__ == "__main__":
    sys.exit(main())
