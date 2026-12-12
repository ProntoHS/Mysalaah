#!/usr/bin/env python3
"""Draws the five topic tiles into the Knowledge menu's films, captions and all.

    python3 tools/add_knowledge_topics.py TILES_DIR            # rewrites the films in place
    python3 tools/add_knowledge_topics.py TILES_DIR --check    # says what it would do

TILES_DIR holds <name>-light.gif and <name>-colour.gif for pillars, iman, fasting, seerah and
names (608x588, 48 frames, no lettering below y=400 of 588). Each goes into the film's empty slot
-- spare2 to spare6 in menu.json, renamed by this -- scaled to the slot, frame for frame.

CAPTIONS are drawn here, in every language, because the artwork has none. On the light films they
are black bold lettering baked into the frames, as Wu'du's and Kalima's are. On the colour film
they are the white pictures words/<lang>.png lays over it, so the same words are added there. The
Arabic films get Arabic captions, a judgment call recorded in CAPTIONS below: the topic text on an
Arabic mat is English by the standing rule, but a tile is a label rather than text.

Run ONCE, on the 2.82 films: the slots are found empty and a second run finds them full.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
KNOW = ROOT / "assets" / "knowledge-menu"
FONTS = ROOT / "assets" / "fonts"
INTER = "/usr/share/fonts/opentype/inter/Inter-Bold.otf"
GREYS = (0, 96, 176, 255)

ORDER = (("spare2", "pillars"), ("spare3", "iman"), ("spare4", "fasting"),
         ("spare5", "seerah"), ("spare6", "names"))

CAPTIONS = {
    "pillars": {"en": "5 Pillars", "fr": "5 Piliers", "es": "5 Pilares", "pt": "5 Pilares",
                "ru": "5 столпов", "ur": "پانچ ارکان", "hi": "पाँच स्तंभ", "bn": "পাঁচ স্তম্ভ",
                "zh": "五大支柱", "ar": "أركان الإسلام"},
    "iman": {"en": "6 Beliefs", "fr": "6 Croyances", "es": "6 Creencias", "pt": "6 Crenças",
             "ru": "6 основ веры", "ur": "چھ ایمانیات", "hi": "छह ईमान", "bn": "ছয় ঈমান",
             "zh": "六大信条", "ar": "أركان الإيمان"},
    "fasting": {"en": "Ramadan", "fr": "Ramadan", "es": "Ramadán", "pt": "Ramadã",
                "ru": "Рамадан", "ur": "رمضان", "hi": "रमज़ान", "bn": "রমজান",
                "zh": "斋月", "ar": "رمضان"},
    "seerah": {"en": "Prophet's Life", "fr": "Vie du Prophète", "es": "Vida del Profeta",
               "pt": "Vida do Profeta", "ru": "Жизнь Пророка", "ur": "سیرتِ نبوی",
               "hi": "सीरत", "bn": "সীরাত", "zh": "先知生平", "ar": "السيرة النبوية"},
    "names": {"en": "99 Names", "fr": "99 Noms", "es": "99 Nombres", "pt": "99 Nomes",
              "ru": "99 имён", "ur": "99 نام", "hi": "99 नाम", "bn": "99 নাম",
              "zh": "99个名字", "ar": "الأسماء الحسنى"},
}
#: lettering face and size per language: the Latin and Cyrillic in Inter Bold as the drawn
#: captions are, the rest in the app's own faces so the glyphs that exist on the mat are the ones
#: drawn on its tiles.
FACES = {
    "en": (INTER, 40), "fr": (INTER, 40), "es": (INTER, 40), "pt": (INTER, 40), "ru": (INTER, 40),
    "ur": (str(FONTS / "ScheherazadeNew-Bold.ttf"), 46), "ar": (str(FONTS / "ScheherazadeNew-Bold.ttf"), 46),
    "hi": (str(FONTS / "NotoSansDevanagari-Subset.ttf"), 40),
    "bn": (str(FONTS / "NotoSansBengali-Subset.ttf"), 40),
    "zh": (str(FONTS / "NotoSansSC-Subset.ttf"), 42),
}
CENTRE = (152, 243)      # in the tile: where the drawn captions sit
WIDEST = 236
#: the Indic and Chinese faces are only available in regular weight; a pixel of stroke puts them
#: beside the bold Latin lettering the other tiles have
STROKE = {"hi": 1, "bn": 1, "zh": 1}


def caption_mask(text: str, lang: str, size: tuple[int, int]):
    """The caption as an L mask the size of the tile, 255 where there is lettering."""
    from PIL import Image, ImageDraw, ImageFont
    path, px = FACES[lang]
    while True:
        font = ImageFont.truetype(path, px)
        box = font.getbbox(text, anchor="ls", direction="rtl" if lang in ("ur", "ar") else None,
                           features=None)
        if box[2] - box[0] <= WIDEST or px <= 20:
            break
        px -= 2
    mask = Image.new("L", size, 0)
    draw = ImageDraw.Draw(mask)
    draw.text(CENTRE, text, font=font, fill=255, anchor="mm",
              direction="rtl" if lang in ("ur", "ar") else None, language=None,
              stroke_width=STROKE.get(lang, 0), stroke_fill=255)
    return mask


def frames_of(path: Path, mode="RGB"):
    from PIL import ImageSequence, Image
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
    from PIL import Image
    ap = argparse.ArgumentParser()
    ap.add_argument("tiles")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    tiles = Path(args.tiles)
    meta = json.loads((KNOW / "menu.json").read_text(encoding="utf-8"))
    if "spare2" not in meta["tiles"]:
        print("spare2 is gone: the topics are already in", file=sys.stderr)
        return 1
    light = {name: frames_of(tiles / f"{name}-light.gif") for _, name in ORDER}
    colour = {name: frames_of(tiles / f"{name}-colour.gif") for _, name in ORDER}
    for lang, film in sorted(meta["films"].items()):
        frames, held = frames_of(KNOW / film)
        for slot, name in ORDER:
            x0, y0, x1, y1 = meta["tiles"][slot]
            size = (x1 - x0, y1 - y0)
            sheet, _ = light[name]
            mask = caption_mask(CAPTIONS[name][lang], lang, size)
            for i, frame in enumerate(frames):
                art = sheet[int(i / len(frames) * len(sheet))].resize(size, Image.Resampling.LANCZOS)
                art.paste((0, 0, 0), mask=mask.point(lambda v: 255 if v > 127 else 0))
                frame.paste(art, (x0, y0))
        print(f"{film}: {len(frames)} frames", flush=True)
        if not args.check:
            write(KNOW / film, frames, held, False)
    frames, held = frames_of(KNOW / "menu-colour.gif")
    for slot, name in ORDER:
        x0, y0, x1, y1 = meta["tiles"][slot]
        size = (x1 - x0, y1 - y0)
        sheet, _ = colour[name]
        for i, frame in enumerate(frames):
            frame.paste(sheet[int(i / len(frames) * len(sheet))].resize(size, Image.Resampling.LANCZOS),
                        (x0, y0))
    print(f"menu-colour.gif: {len(frames)} frames", flush=True)
    if not args.check:
        write(KNOW / "menu-colour.gif", frames, held, True)
    for lang in sorted(meta["films"]):
        path = KNOW / "words" / f"{lang}.png"
        words = Image.open(path).convert("RGBA")
        for slot, name in ORDER:
            x0, y0, x1, y1 = meta["tiles"][slot]
            mask = caption_mask(CAPTIONS[name][lang], lang, (x1 - x0, y1 - y0))
            white = Image.new("RGBA", mask.size, (255, 255, 255, 0))
            white.putalpha(mask)
            words.alpha_composite(white, (x0, y0))
        if not args.check:
            words.save(path, optimize=True)
    if not args.check:
        # Stills, from the English film: the same cut as wudu.png.
        film, _ = frames_of(KNOW / "menu.gif")
        for slot, name in ORDER:
            box = tuple(meta["tiles"][slot])
            film[0].crop(box).convert("RGBA").save(KNOW / f"{name}.png", optimize=True)
        meta["tiles"] = {dict(ORDER).get(k, k): v for k, v in meta["tiles"].items()}
        (KNOW / "menu.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
        print("menu.json: spare2..spare6 are now", ", ".join(n for _, n in ORDER))
    return 0


if __name__ == "__main__":
    sys.exit(main())
