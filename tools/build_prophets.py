#!/usr/bin/env python3
"""Draws the Prophets menu and the Prophets tile of the Knowledge menu (3.06).

    python3 tools/build_prophets.py MENU_DIR TILE_DIR

MENU_DIR gets, for the seven prophets, a still tile in each of the ten languages and two looks:
    <name>.png, <name>.<lang>.png                 black on white (the mat turns it over for the dark screen)
    <name>-colour.png, <name>.<lang>-colour.png   gold on black (the colour theme)
376x430 px: a rounded frame, an eight-pointed star, the prophet's name in Arabic in Amiri, and underneath it
the name in the language of the mat. The ARABIC mat shows the Arabic name only (the Arabic pack gets no
new strings), so its tiles have nothing underneath.

TILE_DIR gets what add_prophets_tile.py lays into the Knowledge menu's films: prophets-light.gif and
prophets-colour.gif (280x200, 48 frames at 90 ms: "الأنبياء" under a twinkling eight-pointed star) and the
label strips prophets.<lang>.png (272x64, black lettering on transparent). The wording is mine and
unreviewed in every language but English.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_isa_tile as B  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
FONTS = ROOT / "assets" / "fonts"
AMIRI = str(FONTS / "Amiri-Regular.ttf")
LANGS = ("en", "fr", "es", "pt", "ru", "ur", "hi", "bn", "zh", "ar")

#: All ten places of the menu, in order: Muhammad first, then the others in the order of their stories, Isa last.
ALL = ("seerah", "adam", "nuh", "ibrahim", "yusuf", "ayub", "musa", "dawud", "yunus", "isa")
#: Those that have a tile in the release being built: all ten since 3.08 (Ayub came with 3.07).
PROPHETS = ALL
ARABIC = {"seerah": "محمد", "adam": "آدم", "nuh": "نوح", "ibrahim": "إبراهيم", "yusuf": "يوسف", "ayub": "أيوب",
          "musa": "موسى", "dawud": "داود", "yunus": "يونس", "isa": "عيسى"}
NAMES = {
    "en": ("Muhammad", "Adam", "Nuh (Noah)", "Ibrahim (Abraham)", "Yusuf (Joseph)", "Ayub (Job)", "Musa (Moses)", "Dawud (David)", "Yunus (Jonah)", "Isa (Jesus)"),
    "fr": ("Muhammad", "Adam", "Nouh (Noé)", "Ibrahim (Abraham)", "Youssouf (Joseph)", "Ayyoub (Job)", "Moussa (Moïse)", "Daoud (David)", "Younes (Jonas)", "Issa (Jésus)"),
    "es": ("Muhammad", "Adán", "Nuh (Noé)", "Ibrahim (Abraham)", "Yusuf (José)", "Ayub (Job)", "Musa (Moisés)", "Dawud (David)", "Yunus (Jonás)", "Isa (Jesús)"),
    "pt": ("Muhammad", "Adão", "Nuh (Noé)", "Ibrahim (Abraão)", "Yusuf (José)", "Ayub (Jó)", "Musa (Moisés)", "Dawud (Davi)", "Yunus (Jonas)", "Isa (Jesus)"),
    "ru": ("Мухаммад", "Адам", "Нух (Ной)", "Ибрахим (Авраам)", "Юсуф (Иосиф)", "Айюб (Иов)", "Муса (Моисей)", "Дауд (Давид)", "Юнус (Иона)", "Иса (Иисус)"),
    "ur": ("حضرت محمد", "حضرت آدم", "حضرت نوح", "حضرت ابراہیم", "حضرت یوسف", "حضرت ایوب", "حضرت موسیٰ", "حضرت داؤد", "حضرت یونس", "حضرت عیسیٰ"),
    "hi": ("मुहम्मद", "आदम", "नूह", "इब्राहीम", "यूसुफ़", "अय्यूब", "मूसा", "दाऊद", "यूनुस", "ईसा"),
    "bn": ("মুহাম্মদ", "আদম", "নূহ", "ইব্রাহিম", "ইউসুফ", "আইয়ুব", "মূসা", "দাউদ", "ইউনুস", "ঈসা"),
    "zh": ("穆罕默德", "阿丹（亚当）", "努哈（诺亚）", "易卜拉欣（亚伯拉罕）", "优素福（约瑟）", "艾尤卜（约伯）", "穆萨（摩西）", "达五德（大卫）", "优努斯（约拿）", "尔萨（耶稣）"),
    "ar": ("",) * 10,
}
#: "Prophets" under the Knowledge tile, and the title over the Prophets menu (banner-titles.json). Arabic: the
#: tile says it in its own lettering and the banner falls back to English like every Arabic topic banner.
TITLE = {"en": "Prophets", "fr": "Les prophètes", "es": "Los profetas", "pt": "Os profetas", "ru": "Пророки",
         "ur": "انبیاء", "hi": "नबी", "bn": "নবীগণ", "zh": "先知", "ar": ""}

W, H, K = 376, 430, 3
LIGHT = dict(paper=(255, 255, 255), frame=(0, 0, 0), star=(0, 0, 0), arabic=(0, 0, 0), name=(0, 0, 0))
#: THE COLOURED TILE, 3.09: a black card with a gold-brown (#986C28) frame and ROUNDED, SEE-THROUGH
#: corners, so it sits on the parchment the way the Knowledge menu's cards do. `card` says so.
COLOUR = dict(paper=(0, 0, 0), frame=(0x98, 0x6C, 0x28), star=(255, 214, 120), arabic=(255, 214, 120),
              name=(255, 255, 255), card=True)


def fit(path, text, width, top, bottom, rtl=False, lang=None):
    """The largest size of the face at which [text] fits [width] and [bottom] - [top] pixels high."""
    kw = {"direction": "rtl", "language": lang or "ar"} if rtl else {}
    size = top
    while size > 12:
        font = ImageFont.truetype(path, size)
        box = font.getbbox(text, **kw)
        if box[2] - box[0] <= width and box[3] - box[1] <= bottom:
            return font, kw, box
        size -= 2
    font = ImageFont.truetype(path, 12)
    return font, kw, font.getbbox(text, **kw)


def star(d, cx, cy, r, colour, width):
    """An eight-pointed star: two squares, one turned an eighth of a turn."""
    for turn in (0, math.pi / 4):
        pts = [(cx + r * math.cos(turn + math.pi / 4 + k * math.pi / 2),
                cy + r * math.sin(turn + math.pi / 4 + k * math.pi / 2)) for k in range(4)]
        d.polygon(pts, outline=colour, width=width)


def tile(name: str, lang: str, ink) -> Image.Image:
    s = K
    if ink.get("card"):
        im = Image.new("RGBA", (W * s, H * s), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.rounded_rectangle((0, 0, W * s - 1, H * s - 1), radius=36 * s, fill=ink["frame"])
        d.rounded_rectangle((7 * s, 7 * s, (W - 7) * s - 1, (H - 7) * s - 1), radius=29 * s, fill=ink["paper"])
    else:
        im = Image.new("RGB", (W * s, H * s), ink["paper"])
        d = ImageDraw.Draw(im)
        d.rounded_rectangle((6 * s, 6 * s, (W - 6) * s, (H - 6) * s), radius=30 * s, outline=ink["frame"], width=5 * s)
    star(d, W * s // 2, 70 * s, 30 * s, ink["star"], 3 * s)
    d.ellipse((W * s // 2 - 4 * s, 70 * s - 4 * s, W * s // 2 + 4 * s, 70 * s + 4 * s), fill=ink["star"])
    arabic = ARABIC[name]
    below = NAMES[lang][ALL.index(name)]
    font, kw, box = fit(AMIRI, arabic, 300 * s, 150 * s, 150 * s, rtl=True)
    y_mid = (150 if below else 170) * s + 70 * s
    d.text((W * s // 2 - (box[0] + box[2]) // 2, y_mid - (box[1] + box[3]) // 2 - 10 * s), arabic,
           font=font, fill=ink["arabic"], **kw)
    if name == "seerah":        # the blessing, small, under the name: the ligature is too big to sit beside it
        font = ImageFont.truetype(AMIRI, 46 * s)
        box = font.getbbox("ﷺ", direction="rtl", language="ar")
        d.text((W * s // 2 - (box[0] + box[2]) // 2, (292 if below else 340) * s - (box[1] + box[3]) // 2), "ﷺ", font=font,
               fill=ink["arabic"], direction="rtl", language="ar")
    if below:
        path, direction = B.FACE[lang]
        font, kw, box = fit(path, below, 320 * s, 40 * s, 52 * s, rtl=bool(direction), lang=lang)
        d.line([(110 * s, 326 * s), ((W - 110) * s, 326 * s)], fill=ink["frame"], width=2 * s)
        d.text((W * s // 2 - (box[0] + box[2]) // 2, 372 * s - (box[1] + box[3]) // 2), below,
               font=font, fill=ink["name"], **kw)
    return im.resize((W, H), Image.LANCZOS)


def label(lang: str) -> Image.Image:
    if not TITLE[lang]:
        return Image.new("RGBA", (272, 64), (0, 0, 0, 0))
    B.LABELS = TITLE
    return B.label(lang)


def art(i: int, ink, colour: bool) -> Image.Image:
    t = 2 * math.pi * i / 48
    k = 4
    im = Image.new("RGB", (280 * k, 200 * k), (0, 0, 0) if colour else (255, 255, 255))
    d = ImageDraw.Draw(im)
    gold = (255, 214, 120) if colour else (0, 0, 0)
    r = (24 + 2.5 * math.sin(t)) * k
    star(d, 140 * k, 52 * k, r, gold, 3 * k)
    d.ellipse((140 * k - 4 * k, 52 * k - 4 * k, 140 * k + 4 * k, 52 * k + 4 * k), fill=gold)
    for x, y, ph in ((46, 40, 0.0), (234, 40, 2.1), (70, 92, 4.2), (210, 92, 1.0)):
        rr = (3.4 * (0.5 + 0.5 * math.sin(2 * t + ph)) + 0.6) * k
        d.line([(x * k - rr, y * k), (x * k + rr, y * k)], fill=gold, width=2 * k)
        d.line([(x * k, y * k - rr), (x * k, y * k + rr)], fill=gold, width=2 * k)
    text = "الأنبياء"
    font, kw, box = fit(AMIRI, text, 250 * k, 96 * k, 96 * k, rtl=True)
    d.text((140 * k - (box[0] + box[2]) // 2, 140 * k - (box[1] + box[3]) // 2), text, font=font, fill=gold, **kw)
    return im.resize((280, 200), Image.LANCZOS)


def main() -> int:
    menu, tiles = Path(sys.argv[1]), Path(sys.argv[2])
    menu.mkdir(parents=True, exist_ok=True)
    tiles.mkdir(parents=True, exist_ok=True)
    for name in PROPHETS:
        for lang in LANGS:
            stem = name if lang == "en" else f"{name}.{lang}"
            tile(name, lang, LIGHT).save(menu / f"{stem}.png", optimize=True)
            tile(name, lang, COLOUR).save(menu / f"{stem}-colour.png", optimize=True)
    for kind, colour in (("light", False), ("colour", True)):
        frames = [art(i, None, colour) for i in range(48)]
        frames[0].save(tiles / f"prophets-{kind}.gif", save_all=True, append_images=frames[1:], loop=0,
                       duration=90, disposal=1)
    for lang in LANGS:
        label(lang).save(tiles / f"prophets.{lang}.png")
    print("wrote", menu, tiles)
    return 0


if __name__ == "__main__":
    sys.exit(main())
