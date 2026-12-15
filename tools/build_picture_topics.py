#!/usr/bin/env python3
"""Builds the pillars and the articles of faith as picture-menu topics (2.96).

    python3 tools/build_picture_topics.py FIVE_PILLARS_DIR SIX_ARTICLES_DIR

Takes the two artwork packs as unzipped, copies their films, labels and tap areas into
assets/content/topics/<topic>/ and writes the two topic files. The pillars' words come from the
old board's columns (what shipped) and tools/pillars_text.py; the articles keep their pages.
"""
import json
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import pillars_text as T  # noqa: E402

TOPICS = HERE.parent / "assets" / "content" / "topics"
SHAHADA_AR = "لَا إِلَٰهَ إِلَّا ٱللَّهُ مُحَمَّدٌ رَسُولُ ٱللَّهِ"
SHAHADA_SAID = "La ilaha illa Allah, Muhammadur Rasulullah."
PILLARS = [("shahada", "pillar 1 shahada.gif"), ("salah", "pillar 2 salah.gif"), ("zakat", "pillar 3 zakat.gif"),
           ("sawm", "pillar 4 sawm.gif"), ("hajj", "pillar 5 hajj.gif")]
ARTICLES = [("allah", "faith 1 allah.gif"), ("angels", "faith 2 angels.gif"), ("books", "faith 3 books.gif"),
            ("prophets", "faith 4 prophets.gif"), ("last day", "faith 5 last day.gif"),
            ("qadar", "faith 6 qadar.gif")]


def pack(topic: str, src: Path, menu: str, menu_rtl: str, parts: list) -> None:
    out = TOPICS / topic
    for sub in ("films", "menu/labels"):
        shutil.rmtree(out / sub, ignore_errors=True)
        (out / sub).mkdir(parents=True)
    shutil.copy(src / menu, out / "films" / "01.gif")
    shutil.copy(src / menu_rtl, out / "films" / "01-rtl.gif")
    for i, (_, name) in enumerate(parts, start=2):
        shutil.copy(src / name, out / "films" / f"{i:02d}.gif")
    taps = json.loads((src / "tap areas.json").read_text(encoding="utf-8"))
    keys = [k.replace(" ", "_") for k, _ in parts]
    for side in ("ltr", "rtl"):
        taps[side] = {k.replace(" ", "_"): v for k, v in taps[side].items()}
    taps["order"] = keys
    (out / "menu" / "taps.json").write_text(json.dumps(taps, indent=1) + "\n", encoding="utf-8")
    for label in sorted((src / "labels").glob("*.png")):
        shutil.copy(label, out / "menu" / "labels" / label.name.replace(" ", "_"))


def main(five: Path, six: Path) -> int:
    pillars = json.loads((TOPICS / "pillars.json").read_text(encoding="utf-8"))
    columns = pillars.pop("columns")
    pack("pillars", five, "five pillars.gif", "five pillars rtl.gif", PILLARS)
    items = [pillars["items"][0]]
    for (key, _), col in zip(PILLARS, columns):
        item = {"head": {l: f"{col['name'][l]} — {col['gloss'][l]}" for l in T.LANGS},
                "body": {l: f"{col['text'][l]} {T.EXTRA[key][l]}" for l in T.LANGS}}
        if key == "zakat":      # the artwork's own label says Charity, not Almsgiving
            item["head"]["en"] = "Zakat — Charity"
        if key == "shahada":
            item["arabic"], item["said"] = SHAHADA_AR, SHAHADA_SAID
        items.append(item)
    pillars.pop("layout", None)
    pillars["items"], pillars["menu"] = items, True
    (TOPICS / "pillars.json").write_text(json.dumps(pillars, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    iman = json.loads((TOPICS / "iman.json").read_text(encoding="utf-8"))
    pack("iman", six, "six beliefs.gif", "six beliefs rtl.gif", ARTICLES)
    for k in ("layout", "images", "picture"):
        iman.pop(k, None)
    iman["menu"] = True
    (TOPICS / "iman.json").write_text(json.dumps(iman, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    for old in ("colour", "dark", "light"):
        shutil.rmtree(TOPICS / "iman" / old, ignore_errors=True)
    print("pillars", len(items), "pages; iman", len(iman["items"]), "pages")
    return 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1]), Path(sys.argv[2])))
