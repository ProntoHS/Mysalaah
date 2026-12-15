#!/usr/bin/env python3
"""Rebuilds the 99 Names for the new parchment artwork (2.97).

    python3 tools/build_names_topic.py LONG_PICTURE.png NAMES_SIDE_DIR

Copies the one long picture and the 99 cards for the 7in screen into
assets/content/topics/names/, writes tiles.json (where each tile stands in the picture) and
rewrites names.json for the artwork's list: ALLAH is number 1, there is no Al-Ahad, and every
other name is one place later than it was up to Al-Wahid. The meaning in English is the long
picture's own; in the other eight languages it is the translation the old list had for the same
name (Allah's is the Name itself). Run once, from the 2.96 names.json.
"""
import json
import shutil
import sys
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
NAMES = HERE.parent / "assets" / "content" / "topics" / "names"

# (transliteration, English) as drawn on the long picture, numbers 1 to 99
LIST = """Allah|Allah
Ar-Rahman|The Most Compassionate
Ar-Raheem|The Most Merciful
Al-Malik|The King
Al-Quddus|The Most Holy
As-Salam|The Source of Peace
Al-Mu'min|The Granter of Security
Al-Muhaymin|The Guardian
Al-Azeez|The Almighty
Al-Jabbar|The Compeller
Al-Mutakabbir|The Supreme
Al-Khaliq|The Creator
Al-Bari'|The Originator
Al-Musawwir|The Fashioner
Al-Ghaffar|The Constant Forgiver
Al-Qahhar|The Subduer
Al-Wahhab|The Bestower
Ar-Razzaq|The Provider
Al-Fattah|The Opener
Al-Aleem|The All-Knowing
Al-Qabid|The Withholder
Al-Basit|The Expander
Al-Khafid|The Abaser
Ar-Rafi'|The Exalter
Al-Mu'izz|The Honorer
Al-Mudhill|The Humiliator
As-Samee'|The All-Hearing
Al-Baseer|The All-Seeing
Al-Hakam|The Judge
Al-Adl|The Just
Al-Lateef|The Subtle
Al-Khabeer|The All-Aware
Al-Haleem|The Forbearing
Al-Azeem|The Magnificent
Al-Ghafoor|The Oft-Forgiving
Ash-Shakoor|The Appreciative
Al-Aliyy|The Most High
Al-Kabeer|The Great
Al-Hafeez|The Preserver
Al-Muqeet|The Sustainer
Al-Haseeb|The Reckoner
Al-Jaleel|The Majestic
Al-Kareem|The Generous
Ar-Raqeeb|The Watchful
Al-Mujeeb|The Responsive
Al-Wasi'|The All-Encompassing
Al-Hakeem|The Wise
Al-Wadood|The Loving
Al-Majeed|The Glorious
Al-Ba'ith|The Resurrector
Ash-Shaheed|The Witness
Al-Haqq|The Truth
Al-Wakeel|The Trustee
Al-Qawiyy|The Strong
Al-Mateen|The Firm
Al-Waliyy|The Protecting Friend
Al-Hameed|The Praiseworthy
Al-Muhsi|The Enumerator
Al-Mubdi'|The Initiator
Al-Mu'eed|The Restorer
Al-Muhyi|The Giver of Life
Al-Mumeet|The Bringer of Death
Al-Hayy|The Living
Al-Qayyum|The Self-Sustaining
Al-Wajid|The Finder
Al-Majid|The Illustrious
Al-Wahid|The One
As-Samad|The Eternal Refuge
Al-Qadir|The Able
Al-Muqtadir|The Powerful
Al-Muqaddim|The Expediter
Al-Mu'akhkhir|The Delayer
Al-Awwal|The First
Al-Akhir|The Last
Az-Zahir|The Manifest
Al-Batin|The Hidden
Al-Wali|The Governor
Al-Muta'ali|The Supremely Exalted
Al-Barr|The Beneficent
At-Tawwab|The Acceptor of Repentance
Al-Muntaqim|The Avenger
Al-Afuww|The Pardoner
Ar-Ra'uf|The Kind
Malik-ul-Mulk|Owner of Dominion
Dhul-Jalali wal-Ikram|Possessor of Majesty
Al-Muqsit|The Equitable
Al-Jami'|The Gatherer
Al-Ghaniyy|The Rich
Al-Mughni|The Enricher
Al-Mani'|The Preventer
Ad-Darr|The Harmer
An-Nafi'|The Benefiter
An-Nur|The Light
Al-Hadi|The Guide
Al-Badi'|The Originator
Al-Baqi|The Everlasting
Al-Warith|The Inheritor
Ar-Rasheed|The Rightly Guiding
As-Sabur|The Patient""".split("\n")

ALLAH = {"en": "Allah", "fr": "Allah", "es": "Allah", "pt": "Allah", "ru": "Аллах", "ur": "اللہ",
         "hi": "अल्लाह", "bn": "আল্লাহ", "zh": "真主"}
ALLAH_ARABIC = "اللّٰه"
CARD_BAND = (1400, 1880)       # y at 1200 x 2048, left plain by the artwork for the meaning


def grid_of(picture: Path) -> dict:
    """The five columns and twenty rows of tiles, found by the cream inside each tile."""
    a = np.asarray(Image.open(picture).convert("RGB")).astype(int)
    cream = np.abs(a - np.array([252, 247, 235])).sum(axis=2) <= 10

    def runs(p, th=0.3):
        out, s = [], None
        for i, v in enumerate(p > th):
            if v and s is None:
                s = i
            if not v and s is not None:
                out.append((s, i - s))
                s = None
        return out
    cols = runs(cream.mean(axis=0))
    assert len(cols) == 5, cols
    top, high = 124, 208           # the first row; the rows go on every 234
    rows = [[top - 4 + 234 * k, high + 8] for k in range(20)]
    return {"size": [a.shape[1], a.shape[0]], "cols": [[x - 4, w + 8] for x, w in cols], "rows": rows,
            "rtl": False, "band": list(CARD_BAND)}


def main(picture: Path, side: Path) -> int:
    old = json.loads((NAMES.parent / "names.json").read_text(encoding="utf-8"))
    olds = old["items"][1:]
    assert len(olds) == 99 and len(LIST) == 99
    # old k is new k + 1 up to Al-Wahid (old 66), the old 67 (Al-Ahad) has no place, then equal
    new_from_old = {k: (k + 1 if k <= 66 else k) for k in range(1, 100) if k != 67}
    by_new = {new_from_old[o["n"]]: o for o in olds if o["n"] in new_from_old}
    items = [old["items"][0]]
    for n, line in enumerate(LIST, start=1):
        translit, english = line.split("|")
        if n == 1:
            arabic, body = ALLAH_ARABIC, dict(ALLAH)
        else:
            o = by_new[n]
            arabic, body = o["arabic"], dict(o["body"])
            body["en"] = english
        items.append({"n": n, "arabic": arabic, "translit": translit, "body": body})
    old["items"] = items
    (NAMES.parent / "names.json").write_text(json.dumps(old, ensure_ascii=False, indent=1) + "\n",
                                             encoding="utf-8")
    for gone in ("light", "dark", "colour", "tiles"):
        shutil.rmtree(NAMES / gone, ignore_errors=True)
    (NAMES / "cards").mkdir(parents=True, exist_ok=True)
    for n in range(1, 100):
        shutil.copy(side / "names-side" / f"{n:02d}.png", NAMES / "cards" / f"{n:02d}.png")
    Image.open(picture).convert("RGB").save(NAMES / "99-names.png", optimize=True)
    (NAMES / "tiles.json").write_text(json.dumps({"all": grid_of(picture)}) + "\n", encoding="utf-8")
    print("names rebuilt:", len(items) - 1)
    return 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1]), Path(sys.argv[2])))
