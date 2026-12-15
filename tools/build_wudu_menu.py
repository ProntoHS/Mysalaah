#!/usr/bin/env python3
"""Puts a picture menu in front of the eight wu'du steps (2.98).

    python3 tools/build_wudu_menu.py WUDU_MENU_DIR

Takes the artwork pack as unzipped (wudu menu.gif, wudu menu rtl.gif, tap areas.json, labels/).
The eight step films move from films/01..08 to films/02..09, the menu is films/01 and 01-rtl, and
the topic gets an introduction as its first page (for the 7in screen) and "menu": true, as the
pillars have had since 2.96. Safe to run once; it refuses if the menu is already there.
"""
import json
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOPICS = HERE.parent / "assets" / "content" / "topics"
STEPS = ["wash-hands", "rinse-mouth", "rinse-nose", "wash-face", "wash-arms", "wipe-head", "wipe-ears", "wash-feet"]

# The words are mine and unreviewed. There is none for Arabic: its pack gets no new strings, and
# the page reads in English as the pillars' introduction does.
HEAD = {
    "en": "Wu'du, step by step", "fr": "Le woudou, pas à pas", "es": "El wudu, paso a paso",
    "pt": "O wudu, passo a passo", "ru": "Омовение по шагам", "ur": "وضو، قدم بہ قدم",
    "hi": "वुज़ू, क़दम-दर-क़दम", "bn": "ওযু, ধাপে ধাপে", "zh": "小净，一步一步",
}
BODY = {
    "en": "Wu'du is the washing before prayer. There are eight steps: the hands, the mouth, the nose, the face, the arms, the head, the ears and the feet. Touch a step to see it.",
    "fr": "Le woudou est la purification avant la prière. Il y a huit étapes : les mains, la bouche, le nez, le visage, les bras, la tête, les oreilles et les pieds. Touchez une étape pour la voir.",
    "es": "El wudu es la ablución antes de la oración. Tiene ocho pasos: las manos, la boca, la nariz, la cara, los brazos, la cabeza, las orejas y los pies. Toca un paso para verlo.",
    "pt": "O wudu é a ablução antes da oração. São oito passos: as mãos, a boca, o nariz, o rosto, os braços, a cabeça, as orelhas e os pés. Toque num passo para vê-lo.",
    "ru": "Омовение (вуду) совершается перед молитвой. В нём восемь шагов: руки, рот, нос, лицо, предплечья, голова, уши и ноги. Коснитесь шага, чтобы увидеть его.",
    "ur": "وضو نماز سے پہلے کی طہارت ہے۔ اس کے آٹھ مراحل ہیں: ہاتھ، منہ، ناک، چہرہ، بازو، سر، کان اور پاؤں۔ کسی مرحلے کو چھوئیں تاکہ اسے دیکھ سکیں۔",
    "hi": "वुज़ू नमाज़ से पहले की पाकी है। इसके आठ चरण हैं: हाथ, मुँह, नाक, चेहरा, बाजू, सिर, कान और पाँव। किसी चरण को छूकर देखें।",
    "bn": "ওযু নামাযের আগের পবিত্রতা। এর আটটি ধাপ: হাত, মুখ, নাক, মুখমণ্ডল, বাহু, মাথা, কান ও পা। কোনো ধাপ ছুঁয়ে দেখুন।",
    "zh": "小净（乌都）是礼拜前的洗涤，共八步：手、口、鼻、脸、手臂、头、耳和脚。点一下某一步就能看到。",
}


def main(src: Path) -> int:
    films = TOPICS / "wudu" / "films"
    data = json.loads((TOPICS / "wudu.json").read_text(encoding="utf-8"))
    if data.get("menu") or len(data["items"]) != 8:
        print("the wu'du menu is already there", file=sys.stderr)
        return 1
    taps = json.loads((src / "tap areas.json").read_text(encoding="utf-8"))
    assert set(taps["ltr"]) == set(STEPS) == set(taps["rtl"]), "the steps are not the eight films'"
    assert len(list((src / "labels").glob("*.png"))) == 80, "a label is missing"
    for n in range(8, 0, -1):
        (films / f"{n:02d}.gif").rename(films / f"{n + 1:02d}.gif")
    shutil.copy(src / "wudu menu.gif", films / "01.gif")
    shutil.copy(src / "wudu menu rtl.gif", films / "01-rtl.gif")
    menu = TOPICS / "wudu" / "menu"
    shutil.rmtree(menu, ignore_errors=True)
    (menu / "labels").mkdir(parents=True)
    taps["order"] = STEPS
    (menu / "taps.json").write_text(json.dumps(taps, indent=1) + "\n", encoding="utf-8")
    for label in sorted((src / "labels").glob("*.png")):
        shutil.copy(label, menu / "labels" / label.name)
    data["items"].insert(0, {"wide": True, "ref": "Qur'an 5:6", "head": HEAD, "body": BODY})
    data["menu"] = True
    (TOPICS / "wudu.json").write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print("wu'du:", len(data["items"]), "pages")
    return 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1])))
