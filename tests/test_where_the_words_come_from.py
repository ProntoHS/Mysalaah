"""The About page and the Sources page say what is true of this mat, and nobody is left out.

python3 -m unittest tests.test_where_the_words_come_from
"""
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
CONTENT = ROOT / "assets" / "content"

from salaah import sources  # noqa: E402

LANGS = ("en", "fr", "es", "pt", "ru", "ur", "hi", "bn", "zh")


def ui(lang):
    return json.loads((CONTENT / "packs" / lang / "pack.json").read_text(encoding="utf-8"))["ui"]


class WhereTheWordsComeFromTest(unittest.TestCase):
    def setUp(self):
        self.rows = sources.rest(ROOT / "assets")
        self.page = "\n".join(f"{c.what}: {c.line()}" for c in self.rows)

    def test_everybody_whose_work_is_here_is_named(self):
        for who in ("Mishary Rashid Alafasy", "quran-align", "Mehmood Naqshbandi", "Muhammad Muhsin Khan",
                    "Abdul Hamid Siddiqui", "GeoNames", "Tanzil", "ElevenLabs", "Crown copyright",
                    "Open Government Licence", "Kazimirski", "Jalandhry", "SIL International"):
            self.assertIn(who, self.page)

    def test_a_licence_that_asks_to_be_shown_is_shown(self):
        by = {c.publisher: c.line() for c in self.rows}
        self.assertIn("creativecommons.org/licenses/by/4.0", by["the quran-align project"])

    def test_the_page_says_the_prayer_voice_is_generated(self):
        voice = [c for c in self.rows if "words of the prayer" in c.what and "voice" in c.what]
        self.assertEqual(1, len(voice))
        self.assertIn("AI voice", voice[0].line())

    def test_a_new_topic_cannot_be_forgotten(self):
        """Every topic in the Knowledge section is named in the credit for its words."""
        said = {"adam": "Adam", "angels": "the angels", "ayub": "Ayub", "dawud": "Dawud", "eidadha": "Eid al-Adha",
                "eidfitr": "Eid al-Fitr", "fasting": "fasting", "friday": "Friday", "hajj": "Hajj", "ibrahim": "Ibrahim",
                "iman": "six articles of faith", "isa": "Isa", "musa": "Musa", "names": "99 names", "nuh": "Nuh",
                "pillars": "five pillars", "seerah": "life of the Prophet", "umrah": "Umrah", "wudu": "Wu'du",
                "yunus": "Yunus", "yusuf": "Yusuf"}
        row = next(c.what for c in self.rows if "explanations in the Knowledge" in c.what)
        topics = [f for f in sorted((CONTENT / "topics").glob("*.json"))      # there are other files beside them
                  if "topic" in json.loads(f.read_text(encoding="utf-8"))]
        self.assertGreaterEqual(len(topics), 21)
        for f in topics:
            with self.subTest(f.stem):
                self.assertIn(f.stem, said, "a new topic: name it in sources.json, and here")
                self.assertIn(said[f.stem], row)

    def test_no_promise_that_is_not_kept(self):
        """Du'as from the Qur'an are part of a verse, footnote numbers are left out, and radio is live."""
        line = ui("en")["sources.unaltered"]
        for promise in ("Every text", "Nothing is abridged", "no advertising appears anywhere"):
            self.assertNotIn(promise, line)
        for owned in ("footnote", "du'a", "radio"):
            self.assertIn(owned, line)

    def test_about_says_the_same_in_every_language(self):
        en = ui("en")
        self.assertIn("in the UK", en["about.f7"])
        self.assertIn("English only", en["about.f8"])
        self.assertIn("99", en["about.f5"])
        for lang in LANGS:
            with self.subTest(lang):
                words = ui(lang)
                keys = [f"about.f{n}" for n in range(1, 9)]
                self.assertEqual(8, len({words[k] for k in keys}), "a line is there twice")
                if lang != "en":
                    for k in keys + ["sources.unaltered"]:
                        self.assertNotEqual(en[k], words[k], k)

    def test_the_duas_from_the_quran_begin_where_the_dua_begins(self):
        """The trim counts words, so a newer edition of the translation can leave some behind:
        this one said "the darknesses, There is no deity except You" from 2.15 to 3.41."""
        items = json.loads((CONTENT / "duas" / "duas.json").read_text(encoding="utf-8"))["items"]
        mine = [i for i in items if i.get("verses")]
        self.assertEqual(10, len(mine))
        for i in mine:
            with self.subTest(i["key"]):
                self.assertRegex(i["text"]["en"], r"\A(Our Lord|My Lord|There is no deity except You)\b")

    def test_the_tool_that_makes_them_agrees(self):
        if not (ROOT / "tools" / "retext_duas.py").exists():
            self.skipTest("tools/ does not ship")
        sys.path.insert(0, str(ROOT / "tools"))
        import retext_duas as T
        spec = next(s for s in T.DUAS if s["key"] == "no_deity_but_you")
        self.assertTrue(T.text_for(spec, ("en",))["en"].startswith("There is no deity except You"))

    def test_every_letter_can_be_drawn(self):
        try:
            from fontTools.ttLib import TTFont
        except ImportError:
            self.skipTest("fontTools is not here")
        for lang, face in (("zh", "NotoSansSC-Subset"), ("hi", "NotoSansDevanagari-Subset"), ("bn", "NotoSansBengali-Subset")):
            have = set(TTFont(ROOT / "assets" / "fonts" / f"{face}.ttf").getBestCmap())
            words = "".join(v for k, v in ui(lang).items() if re.match(r"about\.|sources\.", k))
            self.assertEqual(set(), {c for c in words if ord(c) > 0x2ff and ord(c) not in have}, lang)


if __name__ == "__main__":
    unittest.main()
