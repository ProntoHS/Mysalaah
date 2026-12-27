#!/usr/bin/env python3
"""The pieces of the menus shown eight to a page (3.44): names, night films and the layout.

    python3 tools/build_paged_menus.py [folder of the new Knowledge icons]

For each menu: labels/<tile>.<lang>.png is one tile's name, cut from the drawn sheet of names and
drawn at the size it is shown; tiles/<tile>-night.webp is the coloured tile with a cream rim round
the art, so its dark outlines and sparkles show on black; and "paged" in menu.json is where the
eight boxes are. The names are cut from the old sheets once; after that the labels are the source.
"""
import json
import shutil
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

ASSETS = Path(__file__).resolve().parents[1] / "assets"
LANGS = ("en", "ar", "fr", "es", "ur", "hi", "zh", "ru", "pt", "bn")
ENLARGE, WIDEST = 1.33, 390
SLOTS = [[x, y, x + 435, y + 461] for y in (60, 560) for x in (60, 535, 1010, 1485)]
#: The middle of a name inside its box.
NAME_AT = (217, 391)
CREAM = (248, 236, 200)


def cut(sheet: Image.Image, box, scale: float) -> "Image.Image | None":
    """The name at the foot of one box of a sheet of names. None where the sheet has none."""
    left, top, right, bottom = box
    part = sheet.crop((left, top + int((bottom - top) * 0.70), right, bottom))
    found = part.getbbox()
    if found is None:
        return None
    part = part.crop(found)
    k = min(scale, WIDEST / part.width)
    return part.resize((round(part.width * k), round(part.height * k)), Image.LANCZOS)


def labels(folder: Path) -> None:
    boxes = json.loads((folder / "menu.json").read_text(encoding="utf-8"))["tiles"]
    (folder / "labels").mkdir(exist_ok=True)
    for lang in LANGS:
        sheet = Image.open(folder / "words" / f"{lang}.png").convert("RGBA")
        for name, box in boxes.items():
            if name.startswith("spare"):
                continue
            # The Knowledge names were drawn for boxes two thirds the size of these.
            scale = ENLARGE if box[2] - box[0] < 400 else 1.0
            found = cut(sheet, box, scale)
            if found is None:
                print("no name drawn:", folder.name, name, lang)
            else:
                found.save(folder / "labels" / f"{name}.{lang}.png")


def rimmed(frame: Image.Image) -> Image.Image:
    a = np.array(frame.convert("RGBA"))
    alpha = a[..., 3]
    # The art only: not the gold frame round the tile, and not the soft glows behind the art.
    inner = np.zeros_like(alpha)
    inner[24:-24, 24:-24] = 255
    solid = cv2.bitwise_and(np.where(alpha > 190, 255, 0).astype(np.uint8), inner)
    big = cv2.resize(solid, None, fx=2, fy=2, interpolation=cv2.INTER_LINEAR)
    big = cv2.dilate(big, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (17, 17)))
    rim = cv2.resize(big, (a.shape[1], a.shape[0]), interpolation=cv2.INTER_AREA)
    under = np.zeros_like(a)
    under[..., :3] = CREAM
    under[..., 3] = rim
    out = Image.fromarray(under, "RGBA")
    out.alpha_composite(Image.fromarray(a, "RGBA"))
    return out


def night(tile: Path) -> None:
    source = Image.open(tile)
    frames = []
    for n in range(getattr(source, "n_frames", 1)):
        source.seek(n)
        frames.append(rimmed(source))
    frames[0].save(tile.with_name(f"{tile.stem}-night.webp"), save_all=True,
                   append_images=frames[1:], duration=source.info.get("duration", 90), loop=0,
                   quality=90, method=4)


def main() -> None:
    children, knowledge = ASSETS / "children", ASSETS / "knowledge-menu"
    if len(sys.argv) > 1:
        for file in sorted(Path(sys.argv[1]).glob("*.webp")):
            shutil.copyfile(file, knowledge / "tiles" / file.name)
    for file in sorted((ASSETS / "children-2" / "tiles").glob("*.webp")):
        shutil.copyfile(file, children / "tiles" / file.name)
        if file.stem.split("-")[0] == "blank":
            shutil.copyfile(file, knowledge / "tiles" / file.name)
    if not (children / "labels").is_dir():
        labels(children)
        labels(knowledge)
        for lang in LANGS:
            made = Image.open(ASSETS / "children-2" / "labels" / f"wuduguide.{lang}.png")
            made = made.convert("RGBA")
            made = made.crop(made.getbbox())
            k = min(ENLARGE, WIDEST / made.width)
            made.resize((round(made.width * k), round(made.height * k)), Image.LANCZOS).save(
                children / "labels" / f"wuduguide.{lang}.png")
    for folder in (children, knowledge):
        for tile in sorted((folder / "tiles").glob("*.webp")):
            name = tile.stem
            if "-" not in name and not name.startswith("blank"):
                night(tile)
        path = folder / "menu.json"
        described = json.loads(path.read_text(encoding="utf-8"))
        described["paged"] = {"slots": SLOTS, "name_at": list(NAME_AT)}
        path.write_text(json.dumps(described, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
