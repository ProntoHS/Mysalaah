"""Core checks. Run on the Pi or any computer: python3 -m unittest discover -s tests"""
import itertools
import json
import math
import os
import random
import re
import signal
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

from salaah import challenge, challenge_ui
from salaah.buttons import BACK, NEXT, PressFilter
from salaah.content import PRAYERS, available_packs, load, UnitEntry
from salaah.pages import build_pages, posture_image
from salaah.qt import QtWidgets
from salaah.settings import Settings
from salaah.session import Debouncer, PrayerSession, assign_rakats
from salaah.validator import check

ASSETS = Path(__file__).resolve().parent.parent / "assets"
CONTENT = load(ASSETS)

# "Arabic only" is a pack, because that is how the mat reaches Harry's Arabic menu drawings and
# gets a right-to-left layout -- but it is a DELIBERATELY PARTIAL one. It carries the menu
# headings, transcribed off those drawings so the words over a board match the tile that opened
# it, and nothing else. The rest falls back to English through the fallback LanguagePack.t has
# always had.
#
# That is a decision, not an unfinished job. Filling it would mean writing a couple of hundred
# interface strings -- Settings rows, update messages, error text -- in a language nobody here
# can check, to be read by a child, in the one mode whose whole point is that the SCRIPTURE is
# in Arabic. So the tests that say "every language the mat speaks can name this" mean the six
# it is written in. What Arabic must carry is checked separately and exactly.
WRITTEN_IN = ("en", "fr", "es", "ur", "hi", "zh")
ARABIC_ONLY = "ar"


def full_packs(packs: dict) -> dict:
    """The packs the mat is written in: everything but the partial Arabic one."""
    return {lang: pack for lang, pack in packs.items() if lang != ARABIC_ONLY}


# --- running this suite somewhere that is not a mat ------------------------------------------
#
# From 2.68 Harry runs both suites himself, on Windows, against a PyQt that bundles the mat's
# exact Qt. That found thirty-four results in this file which say nothing about the code: a
# dozen tests run `bash`, four need a symlink, nine import SciPy, two want a timezone database
# and two stand a Unix command in for an audio player. On Windows every one of them FAILS, and
# a suite that always says FAILED is a suite nobody can read a regression out of.
#
# So each of those is either made portable, where the test does not care (the audio stand-ins,
# the path spelling), or SKIPPED with its reason said out loud. A skip is not a loosening: on
# the mat, and in the container these were written in, all of them still run. What must not
# happen is an environment gap that reads as a pass, so the count of skips is published in the
# release notes and a change in it is itself a signal.
ON_LINUX = sys.platform.startswith("linux")
NOT_LINUX = "this is mat behaviour: a Linux shell, an executable bit, or a symlink"


def a_process_that_lasts(seconds: float) -> list:
    """A stand-in for an audio player that stays up while it plays.

    `sleep` would do on the mat and does not exist on Windows. The interpreter running the
    test is on every machine that can run the test at all, so the stand-in is portable and
    the thing being tested -- what the player wrapper does with a process that lives -- is
    unchanged.
    """
    return [sys.executable, "-c", "import sys, time; time.sleep(float(sys.argv[1]))",
            f"{seconds:.2f}"]


def a_process_that_ends() -> list:
    """The other stand-in: a player handed something it cannot use, which dies at once.
    `true` on the mat, and no such program on Windows."""
    return [sys.executable, "-c", ""]


#: Suspending a process is a POSIX idea, and Windows has no SIGSTOP at all. The mat is Linux,
#: so the middle button really does pause a recitation there; on a machine without the signal
#: Recitation.hold() returns False by design and the tests that watch a player freeze have
#: nothing to watch. The RADIO half needs no signal -- it stops and rejoins -- so those tests
#: are left alone and still run everywhere.
CAN_SUSPEND = hasattr(signal, "SIGSTOP") and hasattr(signal, "SIGCONT")
NO_SUSPEND = "pausing a player needs SIGSTOP, which only a POSIX machine has"


def no_timezone_database() -> str:
    """Why a timezone test would be skipped here, or "" when the database is present.

    Linux keeps the zone files in /usr/share/zoneinfo. Windows has none, and Python falls
    back to the `tzdata` package, which is not installed by default. Without it EVERY zone
    looks unresolvable -- which would turn one honest failure, a mat carrying a zone that is
    not real, into three hundred of them, and turn the clock check into a test that cannot
    complain about anything. So the database is PROVED first, on a zone that has existed as
    long as zone files have, and only its absence is skipped. A mat always has it.
    """
    from zoneinfo import ZoneInfo
    try:
        ZoneInfo("Europe/London")
    except Exception:
        return "no timezone database on this machine -- pip install tzdata"
    return ""


def no_scipy() -> str:
    """SciPy is a build-time dependency -- the tile cutter and the arch drawings use it -- and
    is deliberately not on the mat. These tests measure the ink in drawings that were already
    built, so the absence is a gap in the checking, not a fault, and it is said as one.
    Same wording as the guard this file's UI twin has carried since 2.41."""
    try:
        import scipy  # noqa: F401
    except ImportError:                                       # pragma: no cover
        return "measuring ink needs SciPy, which is a build-time thing -- pip install scipy"
    return ""

# Several of these load fonts or build a widget, which needs an application to exist first --
# loading a font without one segfaults. It used to work by luck: some other test class happened
# to make one earlier, and unittest runs classes in alphabetical order, so adding a class whose
# name sorted earlier moved the luck and the suite started crashing. Made here, once, on purpose.
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


class ContentTest(unittest.TestCase):
    def test_loads_everything(self):
        self.assertEqual(35, len(CONTENT.steps))
        self.assertEqual({"two_rakat", "three_farz", "three_witr", "four_farz", "four_sunnah"}, set(CONTENT.units))
        for step in CONTENT.steps.values():
            self.assertIn(step.posture, ("standing", "ruku", "sujood", "sitting", "salam"))
        en = available_packs(ASSETS)["en"]
        self.assertEqual("Rakat 2 of 4", en.t("player.rakat", n=2, total=4))

    def test_every_prayer_has_an_arabic_name(self):
        for prayer in PRAYERS:
            name = CONTENT.prayer_names.get(prayer, "")
            self.assertTrue(name, prayer)
            self.assertTrue(any("\u0621" <= ch <= "\u064A" for ch in name), f"{prayer}: {name}")

    def test_witr_has_the_qunut_in_the_third_rakat(self):
        """After the surah in the last rakat: the takbir with hands raised, then the dua."""
        from salaah.session import PrayerSession as Session
        pages = Session(CONTENT.units["three_witr"], CONTENT).pages
        third = [p for p in pages if p.rakat == 3]
        recitations = [p.step.recitation for p in third]
        self.assertIn("qunut_1", recitations)
        self.assertIn("qunut_2", recitations)
        surah = recitations.index("ikhlas")
        qunut = recitations.index("qunut_1")
        ruku = next(i for i, p in enumerate(third) if p.step.posture == "ruku")
        self.assertLess(surah, qunut, "the dua comes after the surah")
        self.assertLess(qunut, ruku, "and before bowing")
        self.assertEqual("takbir", recitations[qunut - 1], "with a takbir before it")

    def test_maghrib_farz_is_three_rakats(self):
        self.assertEqual(UnitEntry("farz", "three_farz"), CONTENT.schools["hanafi"].prayers["maghrib"][0])

    def test_the_content_passes_every_check(self):
        """Both findings from the old slides are fixed: the qunut is in the last rakat of the
        witr only, and every unit has the takbir between the last sujood and the tashahhud."""
        self.assertEqual([], check(CONTENT))

    def test_the_qunut_is_only_in_the_last_rakat(self):
        from salaah.session import PrayerSession as Session
        for unit in CONTENT.units.values():
            for page in Session(unit, CONTENT).pages:
                if page.step.recitation.startswith("qunut"):
                    self.assertEqual(unit.rakats, page.rakat, f"{unit.id}/{page.step.id}")

    def test_every_unit_takes_a_takbir_into_the_tashahhud(self):
        from salaah.session import PrayerSession as Session
        for unit in CONTENT.units.values():
            pages = Session(unit, CONTENT).pages
            for i, page in enumerate(pages[1:], start=1):
                if page.step.recitation == "tashahhud":
                    self.assertEqual("takbir", pages[i - 1].step.recitation,
                                     f"{unit.id}: nothing said on the way into the tashahhud")

    def test_catches_the_pi_maghrib_bug(self):
        school = CONTENT.schools["hanafi"]
        broken = replace(school, prayers={**school.prayers, "maghrib": [UnitEntry("farz", "four_farz")]})
        problems = check(replace(CONTENT, schools={"hanafi": broken}))
        self.assertIn("hanafi/maghrib: farz uses 4-rakat unit, expected 3", problems)


class StepListTest(unittest.TestCase):
    """The prayer follows the steps on quranmualim.com/arabic-prayer: takbir, the opening dua,
    seeking refuge, Al-Fatiha (and a surah), ruku, rising, sujood, the dua between the sujood,
    tashahhud, salawat, salam."""

    def recitations(self, unit_id):
        return [p.step.recitation for p in PrayerSession(CONTENT.units[unit_id], CONTENT).pages]

    def test_every_unit_opens_in_that_order(self):
        for unit in CONTENT.units:
            self.assertEqual(["intention", "takbir", "istiftah", "taawwudh_basmala", "fatiha"],
                             self.recitations(unit)[:5], unit)

    def test_it_ends_salawat_rabbana_atina_salam(self):
        for unit in CONTENT.units:
            r = self.recitations(unit)
            self.assertEqual(["tashahhud", "salawat", "rabbana_atina", "salam"], r[-4:], unit)
            for gone in ("wajjahtu", "thana", "rabbij_alni"):
                self.assertNotIn(gone, r, unit)
                self.assertNotIn(gone, CONTENT.arabic)

    def test_the_dua_between_the_sujood_has_a_takbir_either_side(self):
        for unit in CONTENT.units.values():
            pages = PrayerSession(unit, CONTENT).pages
            r = [p.step.recitation for p in pages]
            duas = [i for i, x in enumerate(r) if x == "jalsa_dua"]
            self.assertEqual(unit.rakats, len(duas), f"{unit.id}: once in every rakat")
            for i in duas:
                self.assertEqual(["sujood_tasbih", "takbir", "jalsa_dua", "takbir", "sujood_tasbih"],
                                 r[i - 2:i + 3], unit.id)
                self.assertEqual("sitting", pages[i].step.posture)
                self.assertEqual(1, pages[i - 1].step.repeat, "one takbir each side, not X2")
                self.assertEqual(2, pages[i].step.repeat, "rabbi ghfir li is said twice (X2)")

    def test_the_opening_dua_and_refuge_are_only_in_the_first_rakat(self):
        for unit in CONTENT.units.values():
            for page in PrayerSession(unit, CONTENT).pages:
                if page.step.recitation in ("istiftah", "taawwudh_basmala"):
                    self.assertEqual(1, page.rakat, f"{unit.id}/{page.step.id}")

    def test_every_screen_of_every_prayer_has_a_recording(self):
        from salaah.render import load_timings
        recorded = set(load_timings(ASSETS))
        unrecorded = {p.step.recitation for u in CONTENT.units.values()
                      for p in PrayerSession(u, CONTENT).pages} - recorded
        self.assertEqual({"intention"}, unrecorded, "only the intention, which is read, not recited")


class AameenTest(unittest.TestCase):
    def test_aameen_follows_every_fatiha_standing(self):
        pack = available_packs(ASSETS)["en"]
        for unit in CONTENT.units.values():
            pages = build_pages(PrayerSession(unit, CONTENT).pages, CONTENT, pack)
            fatihas = [i for i, p in enumerate(pages) if p.recitation == "fatiha"]
            self.assertEqual(unit.rakats, len(fatihas), unit.id)
            for i in fatihas:
                after = pages[i + 1]
                self.assertEqual("ameen", after.recitation, f"{unit.id} rakat {pages[i].rakat}")
                self.assertEqual(pages[i].posture_image, after.posture_image, "still standing")
                self.assertEqual(pages[i].rakat, after.rakat)
        self.assertEqual(["آمِين"], CONTENT.arabic["ameen"])

    def test_every_recording_is_in_the_tap_along_list(self):
        from salaah.render import load_timings
        from salaah.timing import ORDER
        self.assertEqual(set(), set(load_timings(ASSETS)) - set(ORDER))


class NewScreensTest(unittest.TestCase):
    """The intention first, the subhanaka opening, rabbi ghfir li X2, rabbana atina after salawat."""

    def pages(self, unit_id, intention=None):
        pack = available_packs(ASSETS)["en"]
        return build_pages(PrayerSession(CONTENT.units[unit_id], CONTENT).pages, CONTENT, pack,
                           intention=intention)

    def test_the_intention_is_the_first_screen_standing_with_arms_down(self):
        for unit in CONTENT.units:
            first = self.pages(unit, "I intend to perform 2 Rakats Sunnah of Fajr")[0]
            self.assertEqual(["I intend to perform 2 Rakats Sunnah of Fajr"], first.arabic)
            self.assertTrue(first.latin, "written left to right, in English")
            self.assertEqual("postures/standing_arms_down.png", first.posture_image)
            self.assertEqual(1, first.rakat)

    def test_the_opening_dua_is_subhanaka_in_three_lines(self):
        lines = CONTENT.arabic["istiftah"]
        self.assertEqual(3, len(lines))
        self.assertTrue(lines[0].startswith("سُبْحَانَكَ"))
        self.assertTrue(lines[-1].endswith("غَيْرُكَ"))

    def test_rabbana_atina_is_sat_like_the_salawat(self):
        for unit in CONTENT.units:
            pages = self.pages(unit)
            i = next(n for n, p in enumerate(pages) if p.recitation == "rabbana_atina")
            self.assertEqual("salawat", pages[i - 1].recitation)
            self.assertEqual(pages[i - 1].posture_image, pages[i].posture_image, "same picture")
            self.assertEqual(2, len(pages[i].arabic))

    def test_rabbi_ghfir_li_is_one_short_line(self):
        self.assertEqual(["رَبِّ اغْفِرْ لِي"], CONTENT.arabic["jalsa_dua"])


class TextPageTest(unittest.TestCase):
    def test_every_step_has_arabic_and_a_posture(self):
        pack = available_packs(ASSETS)["en"]
        for unit in CONTENT.units.values():
            s = PrayerSession(unit, CONTENT)
            for page in build_pages(s.pages, CONTENT, pack):
                self.assertTrue(page.arabic, f"{unit.id}/{page.ref}: no Arabic")
                self.assertTrue((ASSETS / page.posture_image).is_file(), page.posture_image)

    def test_a_recitation_is_one_screen_but_the_two_asked_for(self):
        """REWRITTEN AT 2.74, AND IT REVERSES PART OF WHAT IT SAID. Every recitation was one
        screen. Harry, 9 December 2026: "the Tashahhud and salawat are currently on one 1 page
        each, split into 2, this will allow the text to be bigger visually, better for
        learning." So those two are exactly two pages that between them carry every line, in
        order, and every other recitation is still one screen -- written out here by name, not
        read from pages.SPLIT_PAGES, so the test cannot agree with a constant that drifts."""
        split = {"tashahhud": 2, "salawat": 2}
        pack = available_packs(ASSETS)["en"]
        for unit in CONTENT.units.values():
            pages = build_pages(PrayerSession(unit, CONTENT).pages, CONTENT, pack)
            for page in pages:
                if page.latin:
                    self.assertEqual(1, page.pages_in_step)
                    continue                      # the intention: one sentence, not from the file
                key = page.step.recitation
                self.assertEqual(split.get(key, 1), page.pages_in_step,
                                 f"{unit.id}/{page.ref} is in {page.pages_in_step} pages")
                if key not in split:
                    self.assertEqual(len(CONTENT.arabic[key]), len(page.arabic))
                    self.assertEqual(0, page.first_segment)
            for key in split:
                for at, page in enumerate(pages):
                    if page.step.recitation == key and page.page_in_step == 0:
                        pair = pages[at:at + split[key]]
                        lines = [line for p in pair for line in p.arabic]
                        self.assertEqual(CONTENT.arabic[key], lines,
                                         f"{unit.id}/{key}: the pages do not carry every line in order")

    def test_hands_are_down_after_bowing(self):
        """Standing after bowing, and the takbir down into sujood, use the side view with the
        hands at the sides."""
        pack = available_packs(ASSETS)["en"]
        for unit in CONTENT.units.values():
            pages = build_pages(PrayerSession(unit, CONTENT).pages, CONTENT, pack)
            firsts = [p for p in pages if p.is_first_of_step]
            for i, page in enumerate(firsts):
                after_bowing = i > 0 and firsts[i - 1].step.posture == "ruku"
                itidal = page.step.recitation == "tasmi_tahmid"
                if itidal or after_bowing or (i > 0 and firsts[i - 1].step.recitation == "tasmi_tahmid"
                                              and page.step.posture == "standing"):
                    self.assertEqual("postures/standing_itidal.png", page.posture_image,
                                     f"{unit.id}/{page.step.id}")
            # and the hands are folded again for the recitation in a new rakat
            for page in firsts:
                if page.step.recitation in ("fatiha", "istiftah", "taawwudh_basmala"):
                    self.assertEqual("postures/standing_folded.png", page.posture_image,
                                     f"{unit.id}/{page.step.id}")

    def test_the_salam_is_one_step_said_twice(self):
        """One picture shows the turn to each side, so the prayer ends on a single screen."""
        for unit in CONTENT.units.values():
            pages = build_pages(PrayerSession(unit, CONTENT).pages, CONTENT, available_packs(ASSETS)["en"])
            salam = [p for p in pages if p.step.posture == "salam"]
            self.assertEqual(1, len(salam), unit.id)
            self.assertEqual("postures/salam.png", salam[0].posture_image)
            self.assertEqual(2, salam[0].repeat, "said to the right, then the left")
            self.assertIs(salam[0], pages[-1], f"{unit.id} ends with the salam")

    def test_splitting_still_works_if_it_is_ever_wanted(self):
        from salaah.pages import group_segments
        ar = [f"line {i}" for i in range(7)]
        self.assertEqual([range(0, 7)], group_segments(ar, ar, 2))
        self.assertEqual([range(0, 2), range(2, 4), range(4, 6), range(6, 7)],
                         group_segments(ar, ar, 2, one_page=False))


class AudioTest(unittest.TestCase):
    def setUp(self):
        from salaah.render import load_timings
        self.all = load_timings(ASSETS)
        self.t = self.all["fatiha"]

    def test_every_recording_matches_its_text(self):
        self.assertEqual({"takbir", "istiftah", "taawwudh_basmala", "fatiha", "kawthar", "ikhlas",
                          "ruku_tasbih", "tasmi_tahmid", "sujood_tasbih", "jalsa_dua",
                          "tashahhud", "salawat", "salam", "qunut_1", "qunut_2",
                          "falaq", "nas", "rabbana_atina", "istighfar", "dhikr_salam",
                          "subhanallah", "alhamdulillah", "allahu_akbar", "dhikr_tahlil",
                          "ameen", "ayat_kursi"}, set(self.all))
        for key, timings in self.all.items():
            verses = CONTENT.arabic[key]
            self.assertEqual(len(verses), len(timings.segments), key)
            for i, verse in enumerate(verses):
                self.assertEqual(len(verse.split()), len(timings.words[i]), f"{key} verse {i + 1}")

    def test_timings_run_forwards(self):
        for key, timings in self.all.items():
            last = -1.0
            for i, seg in enumerate(timings.segments):
                # A zero-length span means that segment is not in the recording at all.
                self.assertLessEqual(seg.start, seg.end, f"{key} verse {i + 1}")
                self.assertGreaterEqual(seg.start, last, f"{key} verses are in order")
                last = seg.end
                for w in timings.words[i]:
                    self.assertLessEqual(seg.start - 0.01, w.start)
                    self.assertLessEqual(w.end, seg.end + 0.01)

    def test_a_recording_may_cover_only_part_of_the_text(self):
        """A recording need not hold every line on a screen. Lines it does not cover get a
        moment with no length, so nothing is highlighted for them rather than the wrong word
        being lit. Nothing uses that at the moment, but the tool and the player both support it."""
        from salaah.audio import Span, Timings
        timings = Timings(audio=self.all["fatiha"].audio,
                          segments=[Span(0.0, 3.0), Span(3.0, 3.0)],
                          words=[[Span(0.0, 3.0)], [Span(3.0, 3.0)]])
        self.assertIsNotNone(timings.word_at(0, 1.0))
        self.assertIsNone(timings.word_at(1, 3.0), "a line with no audio never lights up")
        self.assertEqual(3.0, timings.span_for(0, 1).end)

    def test_the_taawwudh_screen_is_one_line(self):
        """The basmala was taken off this screen: it is recited at the start of the Fatiha,
        which is the screen straight after, and the recording matches."""
        self.assertEqual(1, len(CONTENT.arabic["taawwudh_basmala"]))
        timings = self.all["taawwudh_basmala"]
        self.assertEqual(1, len(timings.segments))
        self.assertGreater(timings.segments[0].end, 1.0)

    def test_recordings_cover_their_audio(self):
        """The last verse should end near the end of the recording. The slack allows for
        trailing silence, but still catches a file missing its basmala (about five seconds)
        or a recording of something else entirely."""
        import subprocess
        for key, timings in self.all.items():
            out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                  "-of", "csv=p=0", str(timings.audio)], capture_output=True, text=True)
            if out.returncode != 0:
                self.skipTest("ffprobe not available")
            duration = float(out.stdout.strip())
            self.assertLess(abs(duration - timings.segments[-1].end), 2.5, key)

    def test_a_screenful_plays_as_one_span(self):
        span = self.t.span_for(0, 2)
        self.assertEqual(self.t.segments[0].start, span.start)
        self.assertEqual(self.t.segments[2].end, span.end)
        self.assertIsNone(self.t.span_for(0, 99))

    def test_rising_from_ruku_is_both_phrases_and_all_of_it_is_recorded(self):
        """Praying alone, both are said: sami'a llahu liman hamidah, then rabbana laka l-hamd.
        The recording holds both, so each line has its own stretch of audio."""
        self.assertEqual(["سَمِعَ ٱللَّهُ لِمَنۡ حَمِدَهُۥ", "رَبَّنَا لَكَ ٱلۡحَمۡدُ"],
                         CONTENT.arabic["tasmi_tahmid"])
        t = self.all["tasmi_tahmid"]
        self.assertEqual(2, len(t.segments))
        for seg in t.segments:
            self.assertGreater(seg.end - seg.start, 1.0)

    def test_ayat_al_kursi_is_split_where_the_reciter_pauses(self):
        """2:255 in nine lines, one per pause mark, and the recording's eight pauses fall
        exactly between them."""
        lines = CONTENT.arabic["ayat_kursi"]
        self.assertEqual(9, len(lines))
        import re

        def bare(text):          # letters only, so the test doesn't depend on how marks are typed
            return re.sub(r"[^\u0621-\u064A ]", "", text.replace("\u0671", "\u0627"))
        self.assertTrue(bare(lines[0]).startswith("الله لا إله إلا هو الحي القيوم"), bare(lines[0]))
        self.assertTrue(bare(lines[-1]).endswith("العلي العظيم"), bare(lines[-1]))
        t = self.all["ayat_kursi"]
        for a, b in zip(t.segments, t.segments[1:]):
            self.assertLess(a.end, b.start, "a real pause between every line")

    def test_fatiha_waits_through_the_breath_in_the_last_verse(self):
        """This reciter breathes after 'an'amta 'alayhim'. No word is lit in the silence."""
        t = self.all["fatiha"]
        last = t.words[6]
        self.assertLess(last[3].end, last[4].start - 0.3, "a gap between the 4th and 5th word")
        self.assertGreater(t.segments[3].start, t.segments[2].start + 1.0,
                           "verses 3 and 4 run together but each gets its own time")

    def test_the_qunut_is_one_recording_cut_between_its_two_screens(self):
        """Both halves come from witr_qunut.mp3, cut in the pause before the second Allahumma,
        so neither screen starts or ends part way through a word."""
        first, second = self.all["qunut_1"], self.all["qunut_2"]
        self.assertEqual(3, len(first.segments))
        self.assertEqual(3, len(second.segments))
        self.assertAlmostEqual(11.1, first.segments[-1].end, delta=0.2)
        self.assertGreater(second.segments[0].start, 0.1, "starts in the silence it was cut in")

    def test_a_repeated_phrase_plays_as_many_times_as_the_circle_says(self):
        """X3 plays three times with a breath between; the position starts from the top each
        time, so the red follows every saying. A 'sleep' stands in for the audio player."""
        import time
        from salaah import audio
        from salaah.audio import Recitation, Span
        audio.PLAYERS["test"] = lambda f, s, d, v: a_process_that_lasts(d)
        old_rest, audio.REST = audio.REST, 0.1
        try:
            r = Recitation(player="test")
            self.assertTrue(r.play(self.t.audio, Span(0.0, 0.25), times=3))
            starts, was_sounding, deadline = 0, False, time.monotonic() + 3
            while r.busy and time.monotonic() < deadline:
                p = r.position()
                if p is not None and not was_sounding:
                    starts += 1
                    self.assertLess(p, 0.1, "each saying starts from the top")
                was_sounding = p is not None
                time.sleep(0.01)
            self.assertEqual(3, starts, "said three times")
            self.assertFalse(r.busy)
            self.assertIsNone(r.position())

            self.assertTrue(r.play(self.t.audio, Span(0.0, 0.25), times=3))
            r.stop()                                  # moving on stops the repeats too
            self.assertFalse(r.busy)
        finally:
            audio.PLAYERS.pop("test", None)
            audio.REST = old_rest

    def test_the_x3_and_x2_screens_ask_for_repeats(self):
        pack = available_packs(ASSETS)["en"]
        pages = build_pages(PrayerSession(CONTENT.units["two_rakat"], CONTENT).pages, CONTENT, pack)
        repeats = {p.step.recitation: p.repeat for p in pages}
        self.assertEqual(3, repeats["ruku_tasbih"])
        self.assertEqual(3, repeats["sujood_tasbih"])
        self.assertEqual(2, repeats["salam"])
        self.assertEqual(1, repeats["fatiha"])

    def test_word_lookup(self):
        first = self.t.words[0][0]
        self.assertEqual(0, self.t.word_at(0, first.start + 0.01))
        self.assertIsNone(self.t.word_at(0, self.t.segments[-1].end + 5))
        self.assertIsNone(self.t.word_at(99, 1.0))

    def test_every_player_is_told_the_volume(self):
        from salaah.audio import PLAYERS
        for name, build in PLAYERS.items():
            quiet = " ".join(build(self.t.audio, 1.0, 2.0, 20))
            loud = " ".join(build(self.t.audio, 1.0, 2.0, 100))
            self.assertNotEqual(quiet, loud, f"{name} takes notice of the volume")

    def test_volume_is_kept_inside_nought_to_a_hundred(self):
        from salaah.audio import Recitation, clamp_volume
        self.assertEqual(0, clamp_volume(-30))
        self.assertEqual(100, clamp_volume(140))
        player = Recitation(player="ffplay", volume=250)
        self.assertEqual(100, player.volume)
        player.set_volume(-5)
        self.assertEqual(0, player.volume)

    def test_turned_all_the_way_down_plays_nothing(self):
        from salaah.audio import Recitation
        player = Recitation(player="ffplay", volume=0)
        self.assertFalse(player.play(self.t.audio, self.t.segments[0]))
        self.assertFalse(player.playing)


class DhikrTest(unittest.TestCase):
    """The dhikr counted after a fardh prayer."""

    def test_every_part_has_its_words_and_a_recording(self):
        from salaah.render import load_timings
        timings = load_timings(ASSETS)
        d = CONTENT.dhikr
        for key in [d.salam_key, d.tahlil_key] + [b.key for b in d.beads] + ["istighfar"]:
            self.assertIn(key, CONTENT.arabic, key)
            self.assertIn(key, timings, key)
            self.assertEqual(len(CONTENT.arabic[key]), len(timings[key].segments), key)
        self.assertEqual(d.salam, " ".join(CONTENT.arabic[d.salam_key]), "shown as one line")
        self.assertEqual(3, len(CONTENT.arabic[d.tahlil_key]), "split at the recording's two pauses")

    def test_three_beads_of_thirty_three(self):
        d = CONTENT.dhikr
        self.assertTrue(d.usable)
        self.assertEqual(3, len(d.beads))
        self.assertEqual([33, 33, 33], [b.count for b in d.beads])

    def test_the_words_are_the_three_tasbih_in_order(self):
        subhan, hamd, akbar = CONTENT.dhikr.beads
        self.assertIn("سُبْحَانَ", subhan.text)
        self.assertIn("حَمْدُ", hamd.text)
        self.assertIn("أَكْبَرُ", akbar.text)

    def test_both_duas_are_there_and_whole(self):
        d = CONTENT.dhikr
        self.assertTrue(d.salam.startswith("اللَّهُمَّ"), "the salam dua")
        self.assertIn("الْجَلاَلِ", d.salam)
        # The tahlil must start with the whole of "laa ilaaha" — its lam is easy to drop.
        self.assertTrue(d.tahlil.startswith("لاَ إِلَهَ إِلاَّ اللَّهُ"), d.tahlil[:20])
        self.assertTrue(d.tahlil.rstrip().endswith("قَدِيرٌ"))
        for text in (d.salam, d.tahlil):
            self.assertLess(len(text), 160, "short enough to fit across the screen on one line")

    def test_every_word_is_vowelled_for_a_beginner(self):
        """A beginner reads the marks, so every bead and dua carries them."""
        marks = set("ًٌٍَُِّْٰ")
        d = CONTENT.dhikr
        for text in [d.salam, d.tahlil] + [b.text for b in d.beads]:
            self.assertTrue(marks & set(text), text)
        self.assertNotIn("ـ", d.salam + d.tahlil + "".join(b.text for b in d.beads),
                         "no tatweel: it stretches letters and confuses a learner")


class QiblaTest(unittest.TestCase):
    def test_the_bearing_from_places_whose_qibla_is_well_known(self):
        from salaah.qibla import bearing_to_kaaba
        self.assertAlmostEqual(118.5, bearing_to_kaaba(53.5933, -2.2966), delta=0.2)   # Bury
        self.assertAlmostEqual(119.0, bearing_to_kaaba(51.5074, -0.1278), delta=0.5)   # London
        self.assertAlmostEqual(58.5, bearing_to_kaaba(40.7128, -74.0060), delta=0.5)   # New York
        self.assertAlmostEqual(295.1, bearing_to_kaaba(-6.2088, 106.8456), delta=0.5)  # Jakarta

    def test_which_way_to_turn(self):
        from salaah.qibla import turn_needed
        self.assertAlmostEqual(18.5, turn_needed(100, 118.5))
        self.assertAlmostEqual(-41.5, turn_needed(160, 118.5))
        self.assertAlmostEqual(20, turn_needed(350, 10), msg="across north, the short way")
        self.assertAlmostEqual(-20, turn_needed(10, 350))

    def test_the_smoother_averages_across_north(self):
        from salaah.qibla import Smoother
        s = Smoother(weight=0.5)
        s.add(350)
        value = s.add(10)
        self.assertTrue(value > 355 or value < 5, value)

    def test_no_chip_means_no_compass(self):
        from salaah.qibla import find_compass
        compass = find_compass()
        self.assertFalse(compass.fitted)          # nothing on I2C here
        self.assertIsNone(compass.heading())


class PrayerTimesTest(unittest.TestCase):
    """Muslim World League method, worked out on the device."""

    def test_the_default_location_is_bury(self):
        from salaah.settings import Settings
        s = Settings()
        self.assertEqual("Bury", s.place)
        self.assertAlmostEqual(53.5933, s.latitude, places=3)
        self.assertAlmostEqual(-2.2966, s.longitude, places=3)

    def setUp(self):
        from salaah.prayer_times import Place
        self.bury = Place(53.5933, -2.2966, "Bury")
        self.makkah = Place(21.4225, 39.8262, "Makkah")

    def times(self, place, day, offset):
        from datetime import date
        from salaah.prayer_times import times_for
        return times_for(date(*day), place, "hanafi", offset)

    def test_times_are_in_order_and_about_right(self):
        t = self.times(self.makkah, (2026, 9, 13), 3.0)
        minutes = {k: v.hour * 60 + v.minute for k, v in t.items()}
        self.assertLess(minutes["fajr"], minutes["dhuhr"])
        self.assertLess(minutes["dhuhr"], minutes["asr"])
        self.assertLess(minutes["asr"], minutes["maghrib"])
        self.assertLess(minutes["maghrib"], minutes["isha"])
        # Makkah in mid-September: noon is around quarter past twelve, sunset around half six
        self.assertAlmostEqual(12 * 60 + 17, minutes["dhuhr"], delta=8)
        self.assertAlmostEqual(18 * 60 + 26, minutes["maghrib"], delta=10)

    def test_hanafi_asr_is_later_than_the_others(self):
        from datetime import date
        from salaah.prayer_times import times_for
        day = date(2026, 9, 13)
        hanafi = times_for(day, self.bury, "hanafi", 1.0)["asr"]
        standard = times_for(day, self.bury, "standard", 1.0)["asr"]
        self.assertGreater(hanafi, standard)

    def test_far_north_summer_has_no_fajr_or_isha_of_its_own(self):
        """At this latitude the sun never dips 18 degrees under in June, so those moments do not
        exist. That is the astronomy, and it is why the mat needs a convention for those weeks --
        this checks the sums still say so plainly, with no rule applied. What the mat then SHOWS
        is Aqrab al-Ayyam, which HighLatitudeTest covers."""
        from salaah.prayer_times import times_for
        from datetime import date
        t = times_for(date(2026, 6, 21), self.bury, "hanafi", 1.0, high_latitude="none")
        self.assertIsNone(t["fajr"])
        self.assertIsNone(t["isha"])
        self.assertIsNotNone(t["dhuhr"])

    def test_no_prayer_is_due_between_sunrise_and_dhuhr(self):
        from datetime import date, datetime, time as clock
        from salaah.prayer_times import current_prayer
        t = self.times(self.bury, (2026, 9, 14), 1.0)

        def at(hh, mm):
            return datetime.combine(date(2026, 9, 14), clock(hh, mm))

        self.assertEqual("fajr", current_prayer(at(5, 30), t), "Fajr runs until sunrise")
        self.assertIsNone(current_prayer(at(7, 30), t), "after sunrise, nothing is due")
        self.assertIsNone(current_prayer(at(12, 0), t), "still nothing, just before Dhuhr")
        self.assertEqual("dhuhr", current_prayer(at(13, 30), t))

    def test_sun_and_moon_move_across_the_sky(self):
        from datetime import date, datetime, time as clock
        from salaah.prayer_times import day_fraction
        t = self.times(self.bury, (2026, 9, 14), 1.0)

        def at(hh, mm):
            return day_fraction(datetime.combine(date(2026, 9, 14), clock(hh, mm)), t)

        morning_up, morning = at(8, 0)
        noon_up, midday = at(13, 0)
        evening_up, evening = at(18, 30)
        self.assertTrue(morning_up and noon_up and evening_up, "the sun is up through the day")
        self.assertLess(morning, midday)
        self.assertLess(midday, evening)
        night_up, _ = at(23, 0)
        self.assertFalse(night_up, "the moon is out at night")

    def test_which_prayer_it_is_now(self):
        from datetime import date, datetime, time as clock
        from salaah.prayer_times import current_prayer, next_prayer
        t = self.times(self.bury, (2026, 9, 13), 1.0)

        def at(hh, mm):
            return datetime.combine(date(2026, 9, 13), clock(hh, mm))

        self.assertEqual("fajr", current_prayer(at(5, 0), t))
        self.assertEqual("dhuhr", current_prayer(at(13, 30), t))
        self.assertEqual("asr", current_prayer(at(17, 40), t))
        self.assertEqual("maghrib", current_prayer(at(20, 0), t))
        self.assertEqual("isha", current_prayer(at(23, 0), t))
        self.assertEqual("isha", current_prayer(at(2, 0), t), "still Isha before Fajr")
        self.assertEqual("fajr", next_prayer(at(2, 0), t))


class AudioToolTest(unittest.TestCase):
    def test_extract_refuses_to_read_and_write_the_same_file(self):
        """Cutting a section out of a file in place would destroy it, as it once did."""
        import sys
        sys.path.insert(0, str(ASSETS.parent / "tools"))
        from build_audio_timings import extract
        with self.assertRaises(SystemExit):
            extract(ASSETS / "audio" / "fatiha.mp3", "fatiha", 1.0, 2.0)
        self.assertGreater((ASSETS / "audio" / "fatiha.mp3").stat().st_size, 300_000,
                           "the recording is untouched")


class SessionTest(unittest.TestCase):
    def test_rakats_for_every_unit(self):
        for unit in CONTENT.units.values():
            s = PrayerSession(unit, CONTENT)
            rakats = [p.rakat for p in s.pages]
            self.assertEqual(list(range(1, unit.rakats + 1)), sorted(set(rakats)), unit.id)
            self.assertEqual(unit.rakats, rakats[-1], unit.id)
            ruku = [p.rakat for p in s.pages if p.step.posture == "ruku"]
            self.assertEqual(list(range(1, unit.rakats + 1)), ruku, unit.id)

    def test_navigation_and_finish(self):
        s = PrayerSession(CONTENT.units["two_rakat"], CONTENT)
        self.assertFalse(s.back())
        while not s.finished:
            s.next()
        self.assertEqual("salam", str(s.current.ref))
        self.assertFalse(s.next())
        self.assertTrue(s.back())  # back from "complete" returns to the last step
        self.assertFalse(s.finished)

    def test_school_overrides(self):
        s = PrayerSession(CONTENT.units["two_rakat"], CONTENT, {"ruku_a": "ruku_b"})
        self.assertFalse(any(p.step.id == "ruku_a" for p in s.pages))

    def test_rakat_rule(self):
        self.assertEqual([1, 1, 1, 1, 2, 2, 2, 2, 2], assign_rakats(
            ["standing", "ruku", "sujood", "sujood", "standing", "sujood", "sujood", "sitting", "salam"]))


class ButtonTest(unittest.TestCase):
    def test_debouncer(self):
        d = Debouncer(0.3)
        self.assertTrue(d.accept(10.0))
        self.assertFalse(d.accept(10.1))
        self.assertTrue(d.accept(10.4))

    def test_clicks_count_and_holds_are_ignored(self):
        f = PressFilter(hold=1.0)
        self.assertIsNone(f.event(115, 1, 0.0))           # Volume Up down
        self.assertEqual(NEXT, f.event(115, 0, 0.12))     # short click: next
        f.event(114, 1, 1.0)
        self.assertEqual(BACK, f.event(114, 0, 1.1))      # Volume Down: back
        f.event(272, 1, 2.0)                               # ring in mouse mode: left button
        self.assertIsNone(f.event(272, 2, 2.5))           # auto-repeat ignored
        self.assertIsNone(f.event(272, 0, 4.0))           # held 2 s (palm on the floor): ignored
        self.assertIsNone(f.event(28, 0, 5.0))            # release without a press: ignored


class PretendDevice:
    """A stand-in for one evdev InputDevice, with only what buttons.py asks of it.

    Written rather than mocked because what is being tested is which devices the scan picks
    up and what it does to them, and a mock that answers every question agrees with whatever
    the code does. This one refuses a grab when told to, so the retry can be tested.

    IT ANSWERS THE WAY evdev ANSWERS, AND IT DID NOT BEFORE. 2.66 shipped a ring fix that did
    nothing on the mat, and this class is why it got through: it returned absolute axes as
    bare numbers, because bare numbers are what I assumed evdev returned. The real
    `capabilities()` defaults to `absinfo=True` and gives EV_ABS as `(code, AbsInfo)` PAIRS.
    So the code asked "is 1 in this list" of a list of pairs, got False on every real device,
    and the test agreed with it because the fake had been built to match the assumption rather
    than the API.

    A stand-in that answers how you think the real thing answers tests nothing but your own
    belief. So this one wraps its axes the way evdev does, honours the absinfo argument, and
    is the reason the axis tests below can fail.
    """

    def __init__(self, name, bustype=0x05, caps=None, grabbable=True, uniq=""):
        from salaah.buttons import EV_KEY
        self.name = name
        self.uniq = uniq
        self.info = SimpleNamespace(bustype=bustype)
        self._caps = caps if caps is not None else {EV_KEY: [114, 115]}
        self.grabbable = grabbable
        self.grabs = 0
        self.ungrabs = 0
        self.closed = False
        self.queue = []
        #: What EVIOCGABS would report per axis, and what was asked for. The real device
        #: answers this even when it has sent no events, which is the whole point of asking
        #: it after a dropped sync -- see Gesture.resynced().
        self.positions = {}
        self.asked = []
        self.fd = next(PretendDevice.FDS)

    FDS = iter(range(900, 999))

    def absinfo(self, axis):
        """evdev's EVIOCGABS. Raises for an axis this device does not have, as the real one
        does, rather than quietly answering zero -- a stand-in that answers every question
        agrees with whatever the code does."""
        from salaah.buttons import EV_ABS
        self.asked.append(axis)
        if axis not in (self._caps.get(EV_ABS) or ()):
            raise OSError(22, "Invalid argument")
        return SimpleNamespace(value=self.positions.get(axis, 0),
                               min=0, max=4096, fuzz=0, flat=0)

    def capabilities(self, verbose=False, absinfo=True):
        """EV_ABS comes back as (code, AbsInfo) pairs unless absinfo is switched off, exactly
        as python-evdev does it. Every other event type is a plain list of codes."""
        from salaah.buttons import EV_ABS
        out = {k: list(v) for k, v in self._caps.items()}
        if absinfo and EV_ABS in out:
            out[EV_ABS] = [(code, SimpleNamespace(min=0, max=4096, fuzz=0, flat=0))
                           for code in out[EV_ABS]]
        return out

    def ungrab(self):
        self.ungrabs += 1

    def grab(self):
        self.grabs += 1
        if not self.grabbable:
            raise OSError(16, "Device or resource busy")

    def close(self):
        self.closed = True

    def read(self):
        out, self.queue = self.queue, []
        return out


class GestureRingDevicesTest(unittest.TestCase):
    """Which devices go down which path, and what happens when a grab fails.

    `[mat]` Two Bluetooth remotes are paired to Harry's mat and the application was grabbing
    both: the D01 Pro ring on event11 and an older XinYi on event12 and event13. Confirmed by
    reading what the process held, not inferred.

    THE ADDRESSES BELOW ARE PLACEHOLDERS, and deliberately. The real ones identify devices in
    a child's bedroom and this file goes into a PUBLIC repository; nothing here asserts on
    the value, it is only a label telling the two remotes apart. The rule under test matches
    on the AXIS a device reports, never on an address, so a made-up one tests it exactly as
    well as the true one would.
    """

    def buttons(self, found):
        """A BluetoothButtons wired to [found] instead of to a real evdev."""
        from salaah import buttons as mod
        actions, devices = [], []
        b = mod.BluetoothButtons(actions.append, devices.append)
        fake = SimpleNamespace(list_devices=lambda: list(found),
                                     InputDevice=lambda p: found[p])
        self.addCleanup(lambda: sys.modules.pop("evdev", None))
        sys.modules["evdev"] = fake
        return b, actions, devices

    def test_the_ring_goes_down_the_gesture_path_and_the_other_remote_does_not(self):
        """THE AXIS AND NOT THE EVENT TYPE. `[mat]` The XinYi carries EV_ABS too -- its one
        axis is ABS_VOLUME -- so a rule reading "has absolute axes" would send a working key
        remote down the gesture path and break it."""
        from salaah.buttons import ABS_Y, EV_ABS, EV_KEY
        ABS_VOLUME = 0x20
        found = {
            "/dev/input/event11": PretendDevice(
                "D01 Pro", caps={EV_KEY: [330, 115], EV_ABS: [0x00, ABS_Y, 0x28]},
                uniq="aa:bb:cc:11:22:33"),
            "/dev/input/event13": PretendDevice(
                "XinYi Consumer Control", caps={EV_KEY: [114, 115], EV_ABS: [ABS_VOLUME]},
                uniq="aa:bb:cc:44:55:66"),
            "/dev/input/event12": PretendDevice("XinYi (AVRCP)", caps={EV_KEY: [2, 3]}),
        }
        b, _, _ = self.buttons(found)
        b._scan()
        self.assertEqual(["/dev/input/event11"], sorted(b._gestures),
                         "the wrong set of devices is being played by gestures")
        # AND NOTHING ELSE IS HELD. Harry, 3 December 2026, after 2.66 listed his speaker
        # under "MySalaah Ring": "i think the mysalaah ring should only accept the D01 and
        # nothing else". Those XinYi nodes are his SPEAKER's own play and volume keys, and
        # holding them means the speaker's buttons stop working while the mat is on.
        self.assertEqual(["/dev/input/event11"], sorted(b._devices),
                         "the speaker's own buttons are still being taken by the mat")
        self.assertEqual(0, found["/dev/input/event13"].grabs,
                         "the speaker was grabbed before being let go again; it should never "
                         "have been taken at all")
        self.assertTrue(found["/dev/input/event12"].closed, "a released device was left open")

    def test_a_ring_arriving_later_makes_the_mat_hand_the_speaker_back(self):
        """The order that actually happens. A Bluetooth speaker reconnects at boot before a
        ring the child has to press to wake, so the speaker IS taken first -- there is no ring
        yet to narrow the field. When the ring turns up, the speaker has to be released, and
        released properly: a grabbed device that is merely closed leaves its keys swallowed
        until something else opens it."""
        from salaah.buttons import ABS_Y, EV_ABS, EV_KEY
        speaker = PretendDevice("XinYi Consumer Control", caps={EV_KEY: [114, 115]})
        found = {"/dev/input/event13": speaker}
        b, _, _ = self.buttons(found)
        b._scan()
        self.assertEqual({"/dev/input/event13"}, b._grabbed, "the speaker was not taken")
        found["/dev/input/event11"] = PretendDevice(
            "D01 Pro Stylus", caps={EV_KEY: [330], EV_ABS: [0, ABS_Y]})
        b._scan()
        self.assertEqual(["/dev/input/event11"], sorted(b._devices),
                         "the speaker was not handed back when the ring arrived")
        self.assertEqual(1, speaker.ungrabs, "the speaker was closed without being ungrabbed")
        self.assertTrue(speaker.closed)

    def test_the_axes_are_read_the_way_evdev_actually_reports_them(self):
        """THE REGRESSION TEST FOR 2.66, which shipped a ring fix that did nothing at all.

        `capabilities()` defaults to absinfo=True and hands back EV_ABS as (code, AbsInfo)
        pairs. 2.66 asked `ABS_Y in caps[EV_ABS]`, comparing a number with a list of pairs,
        which is false on every real device. Both shapes are checked here because the point is
        not that one of them works -- it is that the reading does not depend on which one
        arrives.
        """
        from salaah.buttons import ABS_MT_POSITION_Y, ABS_Y, EV_ABS, axes_of
        ABS_VOLUME = 0x20
        pairs = {EV_ABS: [(0, SimpleNamespace(min=0, max=4096)),
                          (ABS_Y, SimpleNamespace(min=0, max=4096))]}
        self.assertEqual({0, ABS_Y}, axes_of(pairs), "the shape evdev really sends is misread")
        self.assertEqual({0, ABS_Y}, axes_of({EV_ABS: [0, ABS_Y]}),
                         "the shape with absinfo switched off is misread")
        self.assertEqual({ABS_MT_POSITION_Y},
                         axes_of({EV_ABS: [((("ABS_MT_POSITION_Y"), ABS_MT_POSITION_Y),
                                            SimpleNamespace())]}),
                         "the verbose shape is misread")
        self.assertEqual({ABS_VOLUME}, axes_of({EV_ABS: [(ABS_VOLUME, SimpleNamespace())]}))
        self.assertEqual(set(), axes_of({1: [2, 3]}), "a device with no axes reported some")

    def test_the_speaker_stays_the_speakers_even_while_the_ring_sleeps(self):
        """THE HARDWARE WORKSTREAM'S CATCH, 3 December 2026: "the no-ring fallback can still
        take XinYi speaker controls."

        A ring is a battery device that goes to sleep and drops off the bus. Asking "is a ring
        here right now" meant the speaker's own play and volume keys were handed back when the
        ring nodded off and taken again when it woke -- buttons that work sometimes, which is
        worse than buttons that never work, because nobody can tell what is wrong.

        All three states they asked for are below: ring present, ring disconnected, and a mat
        that never had one.
        """
        from salaah.buttons import ABS_Y, EV_ABS, EV_KEY
        ring = PretendDevice("D01 Pro Stylus", caps={EV_KEY: [330], EV_ABS: [0, ABS_Y]})
        speaker = PretendDevice("XinYi Consumer Control", caps={EV_KEY: [114, 115]})
        found = {"/dev/input/event11": ring, "/dev/input/event13": speaker}
        b, _, _ = self.buttons(found)

        b._scan()                                     # ring present
        self.assertEqual(["/dev/input/event11"], sorted(b._devices),
                         "the speaker was taken while the ring was here")

        found.pop("/dev/input/event11")                # the ring goes to sleep
        b._drop("/dev/input/event11")
        b._scan()
        self.assertEqual([], sorted(b._devices),
                         "the speaker's keys were taken back the moment the ring slept")

        found["/dev/input/event11"] = PretendDevice(   # and it wakes again
            "D01 Pro", caps={EV_KEY: [330], EV_ABS: [0, ABS_Y]})
        b._scan()
        self.assertEqual(["/dev/input/event11"], sorted(b._devices),
                         "the ring did not come back")

    def test_the_mat_learns_one_ring_and_then_refuses_every_other(self):
        """Harry, 3 December 2026: "i want to actually bind it, wont accept anything else."

        Until 2.68 nothing here read an address at all -- a device was a ring if it reported
        a position axis -- so a Bluetooth tablet, or a gadget in the next room, could have
        driven his son's prayer mat. He had believed it was already bound, and the gap
        between what he believed and what the code did is what this closes.
        """
        from salaah.buttons import ABS_Y, EV_ABS, EV_KEY
        kept = []
        mine = PretendDevice("D01 Pro Stylus", caps={EV_KEY: [330], EV_ABS: [0, ABS_Y]},
                             uniq="aa:bb:cc:11:22:33")
        found = {"/dev/input/event11": mine}
        b, _, _ = self.buttons(found)
        b.remember = kept.append
        b._scan()
        self.assertEqual("aa:bb:cc:11:22:33", b.ring, "the first ring was not written down")
        self.assertEqual(["aa:bb:cc:11:22:33"], kept, "it was not saved for the next start")
        self.assertEqual(["/dev/input/event11"], sorted(b._gestures))

        # a second, different ring turns up -- a tablet, or somebody else's
        found["/dev/input/event15"] = PretendDevice(
            "Someone Else's Ring", caps={EV_KEY: [330], EV_ABS: [0, ABS_Y]},
            uniq="aa:bb:cc:99:88:77")
        b._scan()
        self.assertEqual(["/dev/input/event11"], sorted(b._gestures),
                         "the mat took a ring it was not bound to")
        self.assertEqual(["aa:bb:cc:11:22:33"], kept, "it rebound itself to the newcomer")

    def test_a_mat_that_already_knows_its_ring_never_learns_another(self):
        """The ordinary start: the address comes out of settings.json and nothing is learnt."""
        from salaah.buttons import ABS_Y, EV_ABS, EV_KEY
        kept = []
        found = {"/dev/input/event15": PretendDevice(
            "Someone Else's Ring", caps={EV_KEY: [330], EV_ABS: [0, ABS_Y]},
            uniq="aa:bb:cc:99:88:77")}
        b, _, _ = self.buttons(found)
        b.ring, b.remember = "aa:bb:cc:11:22:33", kept.append
        b._scan()
        self.assertEqual({}, b._gestures, "a stranger's ring was accepted")
        self.assertEqual([], kept, "the binding was overwritten")
        self.assertEqual({}, b._devices, "the stranger was held open anyway")

    def test_a_ring_it_cannot_capture_is_not_reported_as_a_button_it_has(self):
        """Harry's decision of 3 December 2026, from three options with their costs set out.

        A device the mat holds open but could not take for itself is not a button it has: its
        presses go to whatever is in front on the screen, and for a ring -- a pointing device
        -- they move the pointer. `[mat]` The owner watched that happen on 2 December. Before
        this, the Settings row read "Connected" for a ring whose buttons did nothing, which is
        the most misleading answer available.

        The row now answers the question actually being asked -- can I use my ring? -- and it
        took no new words in ten languages to say it.
        """
        from salaah.buttons import ABS_Y, EV_ABS, EV_KEY
        ring = PretendDevice("D01 Pro", caps={EV_KEY: [330], EV_ABS: [0, ABS_Y]},
                             uniq="aa:bb:cc:11:22:33", grabbable=False)
        b, _, told = self.buttons({"/dev/input/event11": ring})
        b._scan()
        self.assertEqual([[]], told,
                         "a ring the mat could not capture was reported as a working button")

        # the retry on a later scan finally takes it -- and that has to be news, or the row
        # would go on saying the ring is absent with nothing to shake it
        ring.grabbable = True
        b._scan()
        self.assertEqual([[], ["D01 Pro"]], told,
                         "the row was not told when the retry succeeded")

    def test_a_ring_that_goes_away_is_reported_gone(self):
        """The other end of the same signal."""
        from salaah.buttons import ABS_Y, EV_ABS, EV_KEY
        found = {"/dev/input/event11": PretendDevice(
            "D01 Pro", caps={EV_KEY: [330], EV_ABS: [0, ABS_Y]}, uniq="aa:bb:cc:11:22:33")}
        b, _, told = self.buttons(found)
        b._scan()
        self.assertEqual([["D01 Pro"]], told)
        b._drop("/dev/input/event11")
        self.assertEqual([["D01 Pro"], []], told, "the row was not told the ring had gone")

    def test_a_bound_mat_leaves_the_speaker_alone_even_before_the_ring_wakes(self):
        """Asked for by the hardware workstream, 3 December 2026: "Keep XinYi media keys
        available throughout." Throughout turned out to include a case neither of us had
        tried.

        A bound mat that boots with the ring ASLEEP -- a battery ring at six in the morning,
        which is the ordinary case rather than the odd one -- had seen no ring yet, so it fell
        back to taking every Bluetooth key device and swallowed the owner's speaker buttons
        until the ring woke. An address in the settings is already the knowledge that this mat
        has a ring; it does not need to see one to know.
        """
        from salaah.buttons import ABS_Y, EV_ABS, EV_KEY
        speaker = PretendDevice("XinYi Consumer Control", caps={EV_KEY: [114, 115]},
                                uniq="aa:bb:cc:99:88:77")
        found = {"/dev/input/event13": speaker}
        b, _, _ = self.buttons(found)
        b.ring = "aa:bb:cc:11:22:33"
        b._ever_a_ring = bool(b.ring)        # as __init__ does it on a bound mat
        b._scan()
        self.assertEqual([], sorted(b._devices),
                         "the speaker's keys were taken while the bound ring slept")
        self.assertEqual(0, speaker.grabs, "the speaker was grabbed before being let go")

        found["/dev/input/event11"] = PretendDevice(   # the child presses it; it wakes
            "D01 Pro", caps={EV_KEY: [330], EV_ABS: [0, ABS_Y]}, uniq="aa:bb:cc:11:22:33")
        b._scan()
        self.assertEqual(["/dev/input/event11"], sorted(b._gestures),
                         "the bound ring was not picked up when it woke")

    def test_a_mat_with_no_binding_yet_still_falls_back_to_key_remotes(self):
        """The other side: a mat that has never met a gesture ring keeps the only buttons it
        has. The fallback is narrowed by knowing about a ring, not by the new rule itself."""
        from salaah.buttons import EV_KEY
        found = {"/dev/input/event9": PretendDevice("AB Shutter3", caps={EV_KEY: [114, 115]})}
        b, _, _ = self.buttons(found)
        self.assertFalse(b._ever_a_ring, "an unbound mat started as though it had a ring")
        b._scan()
        self.assertEqual(["/dev/input/event9"], sorted(b._devices),
                         "a mat with no ring lost the buttons it had")

    def test_a_bound_mat_refuses_a_ring_that_reports_no_address_at_all(self):
        """Asked for by the hardware workstream: "With a saved binding, accept actions only
        from that address. Reject empty or different identities BEFORE grabbing."

        The behaviour was already right and was not tested, which is the same thing as not
        being guaranteed. Checked before the grab as well as after: a refused device is closed
        on the spot and never reaches the code that takes it for the app alone.
        """
        from salaah.buttons import ABS_Y, EV_ABS, EV_KEY
        for label, uniq in (("no address at all", ""),
                            ("an address of spaces", "   "),
                            ("somebody else's ring", "aa:bb:cc:99:88:77")):
            with self.subTest(label):
                nameless = PretendDevice("Something", caps={EV_KEY: [330], EV_ABS: [0, ABS_Y]},
                                         uniq=uniq)
                b, _, _ = self.buttons({"/dev/input/event11": nameless})
                b.ring = "aa:bb:cc:11:22:33"
                b._ever_a_ring = True
                b._scan()
                self.assertEqual({}, b._gestures, f"a bound mat accepted {label}")
                self.assertEqual(0, nameless.grabs, f"{label} was grabbed before being judged")
                self.assertTrue(nameless.closed, f"{label} was left open")

    def test_a_ring_that_reports_no_address_is_used_but_never_bound_to(self):
        """`uniq` comes back empty on some devices. Writing "" down as the mat's ring would
        bind it to EVERYTHING rather than to one thing -- the exact opposite of what was
        asked for -- so such a ring is used and not remembered."""
        from salaah.buttons import ABS_Y, EV_ABS, EV_KEY
        kept = []
        found = {"/dev/input/event11": PretendDevice(
            "No Name Ring", caps={EV_KEY: [330], EV_ABS: [0, ABS_Y]}, uniq="")}
        b, _, _ = self.buttons(found)
        b.remember = kept.append
        b._scan()
        self.assertEqual(["/dev/input/event11"], sorted(b._gestures), "it refused a usable ring")
        self.assertEqual("", b.ring, "it bound the mat to an empty address")
        self.assertEqual([], kept)

    def test_the_address_is_matched_whatever_case_it_arrives_in(self):
        from salaah.buttons import ABS_Y, EV_ABS, EV_KEY
        found = {"/dev/input/event11": PretendDevice(
            "D01 Pro", caps={EV_KEY: [330], EV_ABS: [0, ABS_Y]},
            uniq="AA:BB:CC:11:22:33")}
        b, _, _ = self.buttons(found)
        b.ring = "aa:bb:cc:11:22:33"
        b._scan()
        self.assertEqual(["/dev/input/event11"], sorted(b._gestures),
                         "the same ring in capitals was treated as a stranger")

    def test_a_mat_whose_only_ring_has_no_axes_keeps_it(self):
        """The other side of "only the D01". A mat whose ring is an AB Shutter3 or a selfie
        ring has nothing with a position axis on it at all, and narrowing the field there
        would leave it with no button. So the field narrows only when there is something to
        narrow it to -- the worst case is the behaviour of every release before this one."""
        from salaah.buttons import EV_KEY
        found = {"/dev/input/event9": PretendDevice("AB Shutter3", caps={EV_KEY: [114, 115]}),
                 "/dev/input/event8": PretendDevice("Selfie Ring", caps={EV_KEY: [28]})}
        b, _, _ = self.buttons(found)
        b._scan()
        self.assertEqual(sorted(found), sorted(b._devices),
                         "a mat with no gesture ring lost the buttons it had")
        self.assertEqual({}, b._gestures)

    def test_a_usb_device_is_left_alone_however_it_reports_itself(self):
        from salaah.buttons import ABS_Y, EV_ABS, EV_KEY
        found = {"/dev/input/event5": PretendDevice(
            "wch.cn TouchScreen", bustype=0x03,
            caps={EV_KEY: [330], EV_ABS: [ABS_Y]})}
        b, _, _ = self.buttons(found)
        b._scan()
        self.assertEqual({}, b._devices, "a USB touchscreen was taken for a ring")
        self.assertEqual({}, b._gestures)

    def test_a_real_gesture_device_is_wired_to_answer_where_the_finger_is(self):
        """The recovery in Gesture.resynced() is worth nothing if the scan never hands it a
        way to ask. A reader that nothing calls is the same quiet half-failure as a position
        that nothing restores, and this area has produced two of those already.

        WHICHEVER AXIS THE DEVICE ACTUALLY HAS, as a COMPATIBILITY case. `[hardware]` Response
        19, 4 December 2026: "The 18:42 capture on 2 December merged both axes under 'Y'. The
        axis used then is unknown... The ring did change its node layout, but this does not
        prove a change of axis." An earlier version of this docstring claimed the ring had been
        seen on both axes. It had not, and the claim is withdrawn.

        Both shapes are still driven, because a reader hard-coded to ABS_Y would silently
        answer nothing on a device that uses the other -- but this is a tested compatibility
        case pending a capture that names the axis, not a fault anybody has observed.
        """
        from salaah.buttons import (ABS_MT_POSITION_Y, ABS_Y, BTN_TOUCH, EV_ABS, EV_KEY,
                                    EV_SYN, NEXT, SYN_DROPPED, SYN_REPORT)
        for axis in (ABS_Y, ABS_MT_POSITION_Y):
            with self.subTest(axis=axis):
                dev = PretendDevice("D01 Pro", bustype=0x05,
                                    caps={EV_KEY: [BTN_TOUCH], EV_ABS: [axis]})
                dev.positions[axis] = 1904          # where the ring is actually sitting
                b, actions, _ = self.buttons({"/dev/input/event11": dev})
                b._scan()
                by_fd = {d.fd: (p, d) for p, d in b._devices.items()}

                # A storm, and then five SILENT middle taps -- no ABS_Y, because Y has not
                # changed. Without the device read every one of these is lost.
                dev.queue = [SimpleNamespace(type=EV_SYN, code=SYN_DROPPED, value=0),
                             SimpleNamespace(type=EV_SYN, code=SYN_REPORT, value=0)]
                for _ in range(5):
                    dev.queue += [SimpleNamespace(type=EV_KEY, code=BTN_TOUCH, value=1),
                                  SimpleNamespace(type=EV_KEY, code=BTN_TOUCH, value=0)]
                b._pump(by_fd, [dev.fd])

                self.assertIn(axis, dev.asked,
                              "the scan never gave the decoder a way to ask the device")
                self.assertEqual([NEXT] * 5, actions,
                                 "silent taps after a dropped sync were lost: the position "
                                 "was never read back from the device")

    def test_a_gesture_device_emits_no_key_actions_of_its_own(self):
        """Without this the key path fires NEXT on every press ON TOP of the gesture, which
        is the fault being fixed rather than a tidiness point."""
        from salaah.buttons import ABS_Y, BTN_TOUCH, EV_ABS, EV_KEY, QUIETER
        dev = PretendDevice("D01 Pro", caps={EV_KEY: [BTN_TOUCH], EV_ABS: [ABS_Y]})
        b, actions, _ = self.buttons({"/dev/input/event11": dev})
        b._scan()
        dev.queue = [SimpleNamespace(type=EV_KEY, code=BTN_TOUCH, value=1)]
        dev.queue += [SimpleNamespace(type=EV_ABS, code=ABS_Y, value=y)
                      for y in (1012, 1100, 1400, 1700, 2000, 2300, 2600, 2900, 3200)]
        dev.queue += [SimpleNamespace(type=EV_KEY, code=BTN_TOUCH, value=0)]
        b._pump({d.fd: (p, d) for p, d in b._devices.items()}, [dev.fd])
        self.assertEqual([QUIETER], actions,
                         "a ring press produced something other than exactly one volume change")

    def test_a_key_only_remote_still_works_exactly_as_it_did(self):
        """The change most likely to break something that currently works for no visible
        reason. `[source]` buttons.py was written for a selfie ring and an AB Shutter3."""
        from salaah.buttons import BACK, EV_KEY, NEXT
        dev = PretendDevice("AB Shutter3", caps={EV_KEY: [114, 115]})
        b, actions, _ = self.buttons({"/dev/input/event9": dev})
        b._scan()
        by_fd = {d.fd: (p, d) for p, d in b._devices.items()}
        for code in (115, 114):
            dev.queue = [SimpleNamespace(type=EV_KEY, code=code, value=1),
                         SimpleNamespace(type=EV_KEY, code=code, value=0)]
            b._pump(by_fd, [dev.fd])
        self.assertEqual([NEXT, BACK], actions, "the old remotes no longer behave as they did")

    def test_a_grab_that_fails_is_tried_again_rather_than_given_up_on(self):
        """`[source]` The grab used to sit in a try whose except was `pass`, and the device
        was added to the list anyway -- so one failure meant ungrabbed for the life of the
        process, with nothing said. An ungrabbed ring is not a ring that does not work; it is
        a pointing device pressing whatever is on the mat, which the owner watched happen.
        """
        dev = PretendDevice("D01 Pro", grabbable=False)
        b, _, _ = self.buttons({"/dev/input/event11": dev})
        b._scan()
        self.assertEqual(1, dev.grabs)
        self.assertEqual(set(), b._grabbed, "a failed grab was recorded as a success")
        b._scan()
        self.assertEqual(2, dev.grabs, "a failed grab was never tried again")
        dev.grabbable = True
        b._scan()
        self.assertEqual({"/dev/input/event11"}, b._grabbed, "the retry never took hold")
        b._scan()
        self.assertEqual(3, dev.grabs, "it is still grabbing a device it already holds")

    def test_a_ring_that_disconnects_takes_its_half_finished_gesture_with_it(self):
        from salaah.buttons import ABS_Y, EV_ABS, EV_KEY
        dev = PretendDevice("D01 Pro", caps={EV_KEY: [330], EV_ABS: [ABS_Y]})
        b, _, _ = self.buttons({"/dev/input/event11": dev})
        b._scan()
        b._gestures["/dev/input/event11"].saw(3200)
        b._drop("/dev/input/event11")
        self.assertEqual({}, b._gestures, "the gesture outlived the device")
        self.assertEqual(set(), b._grabbed)

    def test_3_11_a_refused_device_is_opened_once_until_it_goes_away(self):
        """3.11: a device the scan has looked at and refused is not opened again every two seconds."""
        from salaah.buttons import EV_KEY
        opened = []
        found = {"/dev/input/event0": PretendDevice("keyboard", bustype=0x03, caps={EV_KEY: [30]})}
        b, _, _ = self.buttons(found)
        import sys
        was = sys.modules["evdev"].InputDevice
        self.addCleanup(lambda: setattr(sys.modules["evdev"], "InputDevice", was))
        sys.modules["evdev"].InputDevice = lambda p: (opened.append(p), found[p])[1]
        b._scan()
        b._scan()
        b._scan()
        self.assertEqual(["/dev/input/event0"], opened, "the keyboard was opened on every scan")
        del found["/dev/input/event0"]
        b._scan()
        found["/dev/input/event0"] = PretendDevice("keyboard", bustype=0x03, caps={EV_KEY: [30]})
        b._scan()
        self.assertEqual(2, len(opened), "a device that came back was not looked at again")

class TheVolumeLivesOnTheOutputTest(unittest.TestCase):
    """Harry, 3 December 2026, after finding the radio ignored the slider until it was
    restarted: "when someone is listening to the quran or doing pray steps, in fact all audio
    should respond in real time, not just the radio."

    `[mat]` Tested on the mat with the radio playing: one wpctl set-volume on the default sink
    changed the level while it played.
    """

    def setUp(self):
        from salaah import audio
        self.audio = audio
        self.was, audio.THE_OUTPUT = audio.THE_OUTPUT, None
        self.addCleanup(lambda: setattr(audio, "THE_OUTPUT", self.was))

    def output(self, works=True, here=True):
        """An Output wired to a stand-in wpctl that records what it was asked."""
        said = []

        def run(command, timeout):
            said.append(command)
            return SimpleNamespace(returncode=0 if works else 1)

        out = self.audio.Output(run=run)
        out.here = lambda: here
        return out, said

    def test_the_level_goes_to_the_default_sink_as_a_fraction(self):
        out, said = self.output()
        self.assertTrue(out.set(25))
        self.assertEqual([["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", "0.25"]], said)
        out.set(100)
        self.assertEqual(["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", "1.00"], said[-1])
        out.set(0)
        self.assertEqual(["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", "0.00"], said[-1])

    def test_while_the_output_carries_it_the_players_launch_at_full(self):
        """Or the level would be applied twice and 80 would really be 64."""
        out, _ = self.output()
        out.set(80)
        self.audio.THE_OUTPUT = out
        self.assertEqual(100, self.audio.launch_volume(80))
        self.assertEqual(100, self.audio.launch_volume(25))

    def test_a_mat_with_no_wpctl_keeps_the_behaviour_it_has_always_had(self):
        """The fallback, and the one that matters most: a mat where this does not work must
        go on making a noise. Every release up to 2.67 put the level in the player's own
        arguments, and that is exactly what happens here."""
        out, said = self.output(here=False)
        self.assertFalse(out.set(25))
        self.assertEqual([], said, "it tried to run a tool that is not installed")
        self.audio.THE_OUTPUT = out
        self.assertEqual(25, self.audio.launch_volume(25),
                         "the player was told to play at full with nothing turning it down")

    def test_a_wpctl_that_fails_also_falls_back(self):
        out, _ = self.output(works=False)
        self.assertFalse(out.set(25))
        self.audio.THE_OUTPUT = out
        self.assertEqual(25, self.audio.launch_volume(25))

    def test_a_wpctl_that_throws_falls_back_rather_than_taking_the_mat_down(self):
        def explode(command, timeout):
            raise OSError("no such thing")
        out = self.audio.Output(run=explode)
        out.here = lambda: True
        self.assertFalse(out.set(25))
        self.audio.THE_OUTPUT = out
        self.assertEqual(25, self.audio.launch_volume(25))

    def test_an_output_that_stops_working_mid_session_does_not_blast_the_next_verse(self):
        """THE REASON EVERY LAUNCH RE-CHECKS, and the direction that matters.

        Players run at FULL while the output carries the level. If the output works at
        startup and stops later, a flag set once at startup would still say "carrying" and
        the next verse would play at 100% with nothing turning it down -- in a bedroom, at
        Fajr. Harry was asked whether one extra command per verse was worth avoiding that and
        said it was.
        """
        works = [True]
        said = []

        def run(command, timeout):
            said.append(command)
            return SimpleNamespace(returncode=0 if works[0] else 1)

        out = self.audio.Output(run=run)
        out.here = lambda: True
        self.audio.THE_OUTPUT = out
        out.set(30)
        self.assertEqual(100, self.audio.launch_volume(30), "it is not carrying the level")
        works[0] = False
        self.assertEqual(30, self.audio.launch_volume(30),
                         "the output stopped working and the next verse would have played "
                         "at full volume")

    def test_every_launch_puts_the_level_on_again_so_a_new_speaker_gets_it(self):
        """The second reason, nearly as good as the first. The sink changes under the mat
        whenever a speaker connects, and a new sink arrives with its own volume rather than
        the mat's."""
        said = []

        def run(command, timeout):
            said.append(command)
            return SimpleNamespace(returncode=0)

        out = self.audio.Output(run=run)
        out.here = lambda: True
        self.audio.THE_OUTPUT = out
        out.set(35)
        said.clear()
        self.audio.launch_volume(35)
        self.assertEqual([["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", "0.35"]], said,
                         "the level was not put on again before the launch")

    def test_it_re_asserts_its_own_level_not_whatever_the_player_was_holding(self):
        """One answer to "how loud is this mat". A player's copy of the level can be stale --
        the radio sets its own from the settings when it starts a station -- and pushing a
        stale copy back onto the output would undo a change the owner just made."""
        said = []

        def run(command, timeout):
            said.append(command)
            return SimpleNamespace(returncode=0)

        out = self.audio.Output(run=run)
        out.here = lambda: True
        self.audio.THE_OUTPUT = out
        out.set(20)                       # the owner has just turned it down to 20
        said.clear()
        self.audio.launch_volume(90)      # a player still holding the old 90 launches
        self.assertEqual([["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", "0.20"]], said,
                         "a player's stale level was pushed back onto the output")

    def test_a_level_that_failed_to_take_is_not_remembered_as_the_mats_level(self):
        out, _ = self.output(works=False)
        out.set(10)
        self.assertNotEqual(10, out.level,
                            "a level the output rejected was recorded as the mat's")

    def test_nothing_has_looked_yet_means_the_players_carry_it(self):
        """The state a bare import is in, and the state every test that does not care starts
        in. It must behave like the old releases rather than like full volume."""
        self.assertIsNone(self.audio.THE_OUTPUT)
        self.assertEqual(40, self.audio.launch_volume(40))


class VolumeSequenceTest(unittest.TestCase):
    """2.76. FOUR VOLUME PRESSES IN A ROW, each the opposite of the one before, ask the front
    button's question.

    REPLACES RingHoldTest (2.75, a volume button held three seconds). Harry captured the ring on
    9 December 2026: a volume press is a finished 270 ms swipe that is lifted before it ends, and
    nothing arrives while the button stays down or when it is let go -- so a held button and a
    tapped one are the same event and no hold can be told. His design instead: "lets go with
    option 1 but in 4 steps, someone could put volume up then down naturally and it will trigger
    the popup which we dont want. 4 steps is unambigous."

    The class is pure: it is given each volume press and when it happened.
    """

    def run_of(self, presses, gap=0.4, start=100.0):
        from salaah.buttons import VolumeSequence
        seq, now, got = VolumeSequence(), start, []
        for action in presses:
            got.append(seq.feed(action, now))
            now += gap
        return got

    def test_it_is_four_presses_and_a_second_and_a_half_apart(self):
        from salaah.buttons import SEQUENCE_GAP, SEQUENCE_PRESSES
        self.assertEqual(4, SEQUENCE_PRESSES, "Harry asked for four steps")
        self.assertEqual(1.5, SEQUENCE_GAP)

    def test_up_down_up_down_is_the_fourth_press_of_a_run(self):
        from salaah.buttons import LOUDER, QUIETER
        self.assertEqual([1, 2, 3, 4], self.run_of([LOUDER, QUIETER, LOUDER, QUIETER]))

    def test_it_can_start_either_way(self):
        from salaah.buttons import LOUDER, QUIETER
        self.assertEqual([1, 2, 3, 4], self.run_of([QUIETER, LOUDER, QUIETER, LOUDER]))

    def test_up_then_down_alone_is_not_it(self):
        """The whole reason for four: this is something a thumb does without meaning anything."""
        from salaah.buttons import LOUDER, QUIETER
        self.assertEqual([1, 2], self.run_of([LOUDER, QUIETER]))
        self.assertEqual([1, 2, 3], self.run_of([LOUDER, QUIETER, LOUDER]))

    def test_the_same_button_again_starts_the_run_over_as_itself(self):
        from salaah.buttons import LOUDER, QUIETER
        self.assertEqual([1, 1, 1, 1, 1], self.run_of([LOUDER] * 5))
        self.assertEqual([1, 2, 1, 2, 3, 4], self.run_of([LOUDER, QUIETER, QUIETER, LOUDER, QUIETER, LOUDER]),
                         "a repeat did not restart the run from itself")

    def test_a_gap_over_a_second_and_a_half_starts_it_over(self):
        from salaah.buttons import LOUDER, QUIETER, SEQUENCE_GAP, VolumeSequence
        seq = VolumeSequence()
        self.assertEqual(1, seq.feed(LOUDER, 10.0))
        self.assertEqual(2, seq.feed(QUIETER, 10.0 + SEQUENCE_GAP), "exactly the gap is still in time")
        self.assertEqual(1, seq.feed(LOUDER, 10.0 + SEQUENCE_GAP + SEQUENCE_GAP + 0.01),
                         "a press too late carried the run on")

    def test_the_gap_is_between_presses_not_across_the_whole_run(self):
        from salaah.buttons import LOUDER, QUIETER
        self.assertEqual([1, 2, 3, 4], self.run_of([LOUDER, QUIETER, LOUDER, QUIETER], gap=1.4),
                         "a slow but steady run was refused")

    def test_the_run_is_cleared_when_it_completes(self):
        from salaah.buttons import LOUDER, QUIETER
        self.assertEqual([1, 2, 3, 4, 1, 2], self.run_of([LOUDER, QUIETER, LOUDER, QUIETER, LOUDER, QUIETER]),
                         "a fifth press carried on from a finished run")

    def test_anything_else_in_between_ends_the_run(self):
        from salaah.buttons import LOUDER, QUIETER, VolumeSequence
        seq = VolumeSequence()
        seq.feed(LOUDER, 1.0)
        seq.feed(QUIETER, 1.1)
        seq.feed(LOUDER, 1.2)
        seq.reset()
        self.assertEqual(1, seq.feed(QUIETER, 1.3), "a press between did not break the run")


class RingNoLongerHoldsTest(unittest.TestCase):
    """2.76. The ring reports no hold, so the reader asks for none."""

    def test_nothing_in_the_reader_asks_whether_a_press_became_a_hold(self):
        from salaah import buttons
        for gone in ("HOLD", "HOLD_FOR"):
            self.assertFalse(hasattr(buttons, gone), f"buttons.{gone} is back")
        self.assertFalse(hasattr(buttons.Gesture, "due"))
        self.assertFalse(hasattr(buttons.BluetoothButtons, "_check_holds"))

    def test_a_long_contact_on_a_volume_button_is_still_only_a_volume_press(self):
        from salaah.buttons import ABS_Y, BTN_TOUCH, EV_ABS, EV_KEY, Gesture, LOUDER
        g = Gesture()
        g.event(EV_KEY, BTN_TOUCH, 1, 100.0)
        for y in (3200, 2900, 2600, 2300, 2000, 1700, 1400, 1100, 500):
            g.event(EV_ABS, ABS_Y, y)
        self.assertEqual(LOUDER, g.event(EV_KEY, BTN_TOUCH, 0), "a long press stopped being volume")


class RingFacesTest(GestureRingDevicesTest):
    """2.74. Every face of the BOUND ring is held; KEY_POWER on any of them is the hold.

    THE ADDRESSES ARE PLACEHOLDERS, as in GestureRingDevicesTest. The second face is a
    supposition -- see BluetoothButtons._sibling for what is measured and what is not."""

    RING = "aa:bb:cc:11:22:33"

    def buttons(self, found, ring=""):
        from salaah import buttons as mod
        actions, devices = [], []
        b = mod.BluetoothButtons(actions.append, devices.append, ring=ring)
        fake = SimpleNamespace(list_devices=lambda: list(found),
                               InputDevice=lambda p: found[p])
        self.addCleanup(lambda: sys.modules.pop("evdev", None))
        sys.modules["evdev"] = fake
        return b, actions, devices

    def mat(self, ring=RING):
        from salaah.buttons import ABS_Y, EV_ABS, EV_KEY, KEY_POWER
        found = {
            "/dev/input/event11": PretendDevice(
                "D01 Pro", caps={EV_KEY: [330], EV_ABS: [0, ABS_Y]}, uniq=self.RING),
            "/dev/input/event14": PretendDevice(
                "D01 Pro Keyboard", caps={EV_KEY: [KEY_POWER, 115, 114]}, uniq=self.RING),
            "/dev/input/event13": PretendDevice(
                "XinYi Consumer Control", caps={EV_KEY: [114, 115, KEY_POWER]},
                uniq="aa:bb:cc:44:55:66"),
        }
        b, actions, devices = self.buttons(found, ring=ring)
        b._scan()
        return found, b, actions, devices

    def key(self, code, value):
        from salaah.buttons import EV_KEY
        return SimpleNamespace(type=EV_KEY, code=code, value=value)

    def test_the_rings_other_face_is_held_and_the_speaker_is_not(self):
        found, b, _, devices = self.mat()
        self.assertIn("/dev/input/event14", b._grabbed,
                      "the ring's other face was let go, so its keys reach logind")
        self.assertNotIn("/dev/input/event13", b._devices,
                         "the speaker's keys are being taken again -- the 2.68 rule broke")
        self.assertEqual(["D01 Pro"], devices[-1], "the ring's second face shows as a device")

    def test_key_power_from_the_ring_asks_nothing(self):
        """RECORDED REVERSAL, 2.75. 2.74 read it as the hold. The ring is now known to switch
        itself off on a held middle button, so a power key from it is the ring going away --
        not a child asking to shut the mat down. It is still grabbed, which is what keeps it
        from logind, and that is asserted above."""
        from salaah.buttons import KEY_POWER
        found, b, actions, _ = self.mat()
        face = found["/dev/input/event14"]
        face.queue = [self.key(115, 1), self.key(115, 0), self.key(KEY_POWER, 1),
                      self.key(KEY_POWER, 0)]
        b._pump({face.fd: ("/dev/input/event14", face)}, [face.fd])
        self.assertEqual([], actions, "the ring's power key, or another of its other faces' "
                                      "keys, did something")

    def test_key_power_on_the_gesture_face_asks_nothing_either(self):
        from salaah.buttons import KEY_POWER
        found, b, actions, _ = self.mat()
        face = found["/dev/input/event11"]
        face.queue = [self.key(KEY_POWER, 1)]
        b._pump({face.fd: ("/dev/input/event11", face)}, [face.fd])
        self.assertEqual([], actions)

    def test_a_ring_with_no_address_holds_no_other_faces(self):
        """An unbound mat learns its ring's address in the same scan (see _is_ours), so its
        faces are known from then on. A ring that reports NO address is never learnt from,
        and then there is no way to know which other devices are its faces -- so none are
        held. (This test first asserted the unbound case, which was wrong: binding happens
        before the narrowing, in the same scan.)"""
        from salaah.buttons import ABS_Y, EV_ABS, EV_KEY, KEY_POWER
        found = {
            "/dev/input/event11": PretendDevice(
                "D01 Pro", caps={EV_KEY: [330], EV_ABS: [0, ABS_Y]}, uniq=""),
            "/dev/input/event14": PretendDevice(
                "D01 Pro Keyboard", caps={EV_KEY: [KEY_POWER]}, uniq=""),
        }
        b, _, _ = self.buttons(found, ring="")
        b._scan()
        self.assertNotIn("/dev/input/event14", b._devices)


class GestureRingTest(unittest.TestCase):
    """The D01 Pro's three buttons, which the key rules could not tell apart.

    `[mat]` Every one of them sends BTN_TOUCH down then up, so action_for() -- which reads key
    codes -- made all three NEXT. What separates them is the absolute Y position, which
    nothing in the app was reading.

    THE TRACES BELOW ARE THE CAPTURE, not invented numbers. Taken on the mat on 2 December
    2026 with nothing grabbed and the application stopped: Y stepping +88 then +300 seven
    times for one volume button, a single sample for the middle, and -600 then -300 seven
    times for the other. A replayed trace is worth more than a synthetic one, and these are
    the only three presses anybody has measured.

    THEY ARE NAMED FOR WHAT Y DOES, AND THEY USED TO BE NAMED FOR BUTTONS. `[mat]` Harry, 4
    December 2026: "the volume buttons assigned are the wrong way around, when i held the ring
    i must have had it the wrong way." The capture called the climbing trace "top" because
    that is the button he was pressing as he held it, and the ring can be worn either way
    round, so the name was a guess the numbers never checked -- while the numbers themselves
    were right the whole time.

    A trace named for its shape cannot be mislabelled by how somebody was holding the ring.
    That is the only part of this fault that can be closed in software; see
    test_a_climb_is_quieter_and_a_drop_is_louder for the part that cannot.
    """

    CLIMBS = [1012, 1100, 1400, 1700, 2000, 2300, 2600, 2900, 3200]
    MIDDLE = [1904]
    DROPS = [3200, 2600, 2300, 2000, 1700, 1400, 1100, 800, 500]

    @staticmethod
    def press(ys, axis=None, marker="touch"):
        """One whole contact, start to finish, the way the ring sends it."""
        from salaah.buttons import (ABS_MT_TRACKING_ID, ABS_Y, BTN_TOUCH, EV_ABS, EV_KEY,
                                    Gesture)
        g = Gesture()
        if marker == "touch":
            g.event(EV_KEY, BTN_TOUCH, 1)
        else:
            g.event(EV_ABS, ABS_MT_TRACKING_ID, 7)
        for y in ys:
            g.event(EV_ABS, axis if axis is not None else ABS_Y, y)
        if marker == "touch":
            return g.event(EV_KEY, BTN_TOUCH, 0)
        return g.event(EV_ABS, ABS_MT_TRACKING_ID, -1)

    def test_the_three_buttons_recorded_on_the_mat_do_three_different_things(self):
        from salaah.buttons import LOUDER, NEXT, QUIETER
        self.assertEqual(QUIETER, self.press(self.CLIMBS), "a climbing contact is not volume down")
        self.assertEqual(NEXT, self.press(self.MIDDLE), "the middle button is not select")
        self.assertEqual(LOUDER, self.press(self.DROPS), "a dropping contact is not volume up")

    def test_a_press_let_go_after_one_step_does_nothing(self):
        """The case the specification actually asks for: a contact released after its first
        step is ignored on both buttons. A child's half-press should do nothing at all."""
        for name, ys in (("a climb after one step", self.CLIMBS[:2]),   # +88
                         ("a drop after one step", self.DROPS[:2])):   # -600
            with self.subTest(name):
                self.assertIsNone(self.press(ys), f"{name} did something")

    def test_the_two_buttons_are_not_equally_easy_to_fire_and_that_is_written_down(self):
        """AN ASYMMETRY FOUND BY WRITING THE TEST, and recorded rather than smoothed over.

        I first asserted that two steps was ignored on both buttons, took the number from the
        top button's shape, and the bottom one failed. Then I corrected it to "three and two"
        from the same pattern, and the top failed as well. `[mat]` The steps are not the same
        size and they do not start the same way: the top goes +88 and then +300 each time,
        so its travel runs 88, 388, 688, 988; the bottom opens with -600 and then -300, so
        its travel runs 600, 900, 1200.

        At the 800 threshold that means the bottom button fires after TWO of its steps, about
        60 ms, and the top needs FOUR, about 120 ms. Twice as long a press for volume up as
        for volume down.

        That is not a bug -- both are well short of a full press and both pass the threshold
        honestly -- but nobody chose it, and volume down being twice as easy to trigger by
        accident is the sort of thing a child finds. It is written down here so the next
        person to touch the threshold knows, and so it shows up if the firmware changes its
        steps. Both numbers were measured rather than reasoned from the pattern, twice,
        because reasoning from the pattern is what got them wrong both times.
        """
        from salaah.buttons import LOUDER, QUIETER
        self.assertIsNone(self.press(self.CLIMBS[:4]), "the climb fires after three of its steps")
        self.assertEqual(QUIETER, self.press(self.CLIMBS[:5]),
                         "the climb no longer fires after four of its steps")
        self.assertIsNone(self.press(self.DROPS[:2]), "the drop fires after one step")
        self.assertEqual(LOUDER, self.press(self.DROPS[:3]),
                         "the drop no longer fires after two of its steps")

    def test_the_top_half_press_is_not_a_select_which_is_why_the_rule_reads_the_start(self):
        """THE BUG THE HARDWARE WORKSTREAM FOUND IN MY FIRST RULE, kept as a test because it
        was a wrong action rather than an ignored one -- the worse kind.

        The rule used to be "select when the travel is small". The top button's first step is
        +88, well inside any sensible smallness, so letting go after one step would have
        pressed the middle button. Selecting on where the contact STARTS fixes it: 1012 is
        nowhere near the middle band, whatever the travel.
        """
        from salaah.buttons import Gesture, NEXT
        half = self.CLIMBS[:2]
        travel = half[-1] - half[0]
        self.assertLessEqual(abs(travel), Gesture.STILL,
                             "the climb half-press no longer looks like a tap by travel, so "
                             "this test is no longer showing anything")
        self.assertNotEqual(NEXT, self.press(half),
                            "a half-pressed volume button is being read as the middle one")

    def test_a_climb_is_quieter_and_a_drop_is_louder(self):
        """`[mat]` Harry, 4 December 2026, with 2.70 on the mat: "the volume buttons assigned
        are the wrong way around, when i held the ring i must have had it the wrong way."

        THIS ASSERTS THE PAIRING AWAY FROM THE CAPTURED TRACES ON PURPOSE. The constants above
        were renamed in the same change that flipped the direction, and a rename plus a flip
        can cancel each other out and leave every other test in this class green while the mat
        is still backwards. Synthetic numbers here, deliberately: the point is the sign of the
        travel and nothing else.

        WHAT NO TEST HERE CAN SHOW. The device reports no orientation, and its Y range is
        symmetric about the middle button at 1904, so a ring worn the other way round produces
        a capture identical to this one. Which way is up rests on his report and is confirmed
        on the glass. If a future capture contradicts it, THE TRACES ARE STILL RIGHT -- flip
        these two lines and the one pair in buttons.ended(), and change nothing else.
        """
        from salaah.buttons import LOUDER, QUIETER
        self.assertEqual(QUIETER, self.press([1000, 2000, 3000]),
                         "a contact whose Y climbs is not volume down")
        self.assertEqual(LOUDER, self.press([3000, 2000, 1000]),
                         "a contact whose Y drops is not volume up")

    # ---- A dropped sync. `[hardware]` Response 17 and 18 set these conditions; the first
    # version of this fix met none of them and the suite that covered it still passed.

    @staticmethod
    def tap(g, y=None, marker="touch"):
        """One contact. y=None is THE REAL DEVICE: ABS_Y is sent only when Y CHANGES, so a
        middle button resting at 1904 reports nothing at all on a repeat press."""
        from salaah.buttons import (ABS_MT_TRACKING_ID, ABS_Y, BTN_TOUCH, EV_ABS, EV_KEY)
        if marker == "touch":
            g.event(EV_KEY, BTN_TOUCH, 1)
        else:
            g.event(EV_ABS, ABS_MT_TRACKING_ID, 7)
        if y is not None:
            g.event(EV_ABS, ABS_Y, y)
        if marker == "touch":
            return g.event(EV_KEY, BTN_TOUCH, 0)
        return g.event(EV_ABS, ABS_MT_TRACKING_ID, -1)

    @staticmethod
    def drop(g, at=1904):
        """A lost-event storm, then the flush ending, with the device still sitting at [at]."""
        from salaah.buttons import EV_SYN, SYN_DROPPED, SYN_REPORT
        g.event(EV_SYN, SYN_DROPPED, 0)
        return g.event(EV_SYN, SYN_REPORT, 0)

    def test_five_silent_taps_work_after_a_dropped_sync_without_pressing_volume_first(self):
        """`[hardware]` Response 18: "At rest with Y = 1904, inject a drop, restore Y from the
        device, then issue five separate middle taps with no new ABS_Y event. Expect exactly
        five Select actions without first pressing volume."

        THIS IS THE TEST THAT WOULD HAVE CAUGHT MY OWN FIX, and the one its predecessor was
        written badly enough to miss. The earlier version fed an explicit position on the
        recovery press -- which the real device would never send, because Y had not changed --
        so it asserted that the decoder worked in a situation that cannot occur and stayed
        green while the middle button was dead on the mat.

        Dead until the owner pressed a volume button, which is the 3 December fault word for
        word: "it seems like middle button will only work until a volume button is pressed
        prior". A fix for a lost-event storm that reinstates a reported fault is worse than
        the storm.

        BOTH RELEASE MARKERS, because this ring sends both and that is what 2.70 got wrong.
        """
        from salaah.buttons import Gesture, NEXT
        for marker in ("touch", "tracking"):
            with self.subTest(marker):
                g = Gesture(ask_position=lambda: 1904)     # the device is still at 1904
                self.tap(g, 1904, marker)
                self.drop(g)
                self.assertEqual([NEXT] * 5, [self.tap(g, None, marker) for _ in range(5)],
                                 "silent taps after a dropped sync were lost until Y moved")

    def test_the_recovery_read_reports_nothing_by_itself(self):
        """`[hardware]` Response 18: "The read restores a resting position and must emit zero
        actions." Knowing where the finger is must never be mistaken for a press."""
        from salaah.buttons import Gesture
        asked = []
        g = Gesture(ask_position=lambda: asked.append(1) or 1904)
        self.tap(g, 1904)
        self.assertIsNone(self.drop(g), "recovering from a dropped sync emitted an action")
        self.assertEqual(1, len(asked), "the device was asked something other than once")

    def test_a_drop_mid_press_ignores_the_interrupted_contact_through_its_release(self):
        """`[hardware]` Response 18: "Also inject a drop mid-press. Neither the state read nor
        the old release may trigger Select... Only a fresh complete contact may trigger an
        action."

        The release that arrives after the drop belongs to a contact whose middle was thrown
        away. It is not evidence of anything, and a position read that happens to land in the
        middle band must not rescue it into a Select.
        """
        from salaah.buttons import ABS_Y, BTN_TOUCH, EV_ABS, EV_KEY, Gesture, NEXT
        g = Gesture(ask_position=lambda: 1904)
        g.event(EV_KEY, BTN_TOUCH, 1)
        for y in self.CLIMBS[:5]:
            g.event(EV_ABS, ABS_Y, y)
        self.drop(g)
        self.assertIsNone(g.event(EV_KEY, BTN_TOUCH, 0),
                          "the release of an interrupted press was acted on")
        self.assertEqual(NEXT, self.tap(g), "a fresh contact after the drop did not work")

    def test_a_contact_inside_the_damaged_stream_is_not_read(self):
        """`[hardware]` Response 18: "Ignore events through the next SYN_REPORT, inclusive."

        A TAIL OF BARE POSITIONS WOULD PROVE NOTHING HERE. The dropped contact is already
        closed, so ended() refuses it whether or not this guard exists -- which is exactly
        what the first version of this test did, and it passed with the guard removed. A tail
        that OPENS a contact gets past that and decodes a whole swipe out of rubbish.
        """
        from salaah.buttons import ABS_Y, BTN_TOUCH, EV_ABS, EV_KEY, EV_SYN, Gesture, SYN_DROPPED
        g = Gesture(ask_position=lambda: 1904)
        self.tap(g, 1904)
        g.event(EV_SYN, SYN_DROPPED, 0)
        g.event(EV_KEY, BTN_TOUCH, 1)
        for y in self.DROPS:
            g.event(EV_ABS, ABS_Y, y)
        self.assertIsNone(g.event(EV_KEY, BTN_TOUCH, 0),
                          "a contact inside the tail of a dropped packet was acted on")

    def test_a_failed_position_read_leaves_y_unknown_rather_than_guessed(self):
        """`[hardware]` Response 18: "If the read fails, keep Y unknown and ignore silent taps
        until valid position and a fresh contact are available."

        The fallback, not the plan. A ring that has gone away mid-recovery cannot be asked, and
        a guess there would be a wrong action rather than a missing one.
        """
        from salaah.buttons import Gesture, NEXT
        for name, ask in (("the device answers nothing", lambda: None),
                          ("the read raises", self._raises),
                          ("there is no device to ask", None)):
            with self.subTest(name):
                g = Gesture(ask_position=ask)
                self.tap(g, 1904)
                self.drop(g)
                self.assertIsNone(self.tap(g), "a silent tap invented a position")
                self.assertEqual(NEXT, self.tap(g, 1904),
                                 "a tap that DID report a position was refused as well")

    @staticmethod
    def _raises():
        raise OSError("the ring went away mid-recovery")

    def test_a_recovered_position_outside_the_middle_band_is_not_a_select(self):
        """`[hardware]` Response 18: "A read outside the middle band must not turn a stationary
        tap into Select."

        A finger left at the end of a swipe is at 500. A silent tap there is a tap at 500,
        which is nothing -- and must not become a Select merely because the recovery read
        succeeded. Restoring knowledge is not the same as being told a button was pressed.
        """
        from salaah.buttons import Gesture
        for resting in (500, 3200):
            with self.subTest(resting):
                g = Gesture(ask_position=lambda r=resting: r)
                self.tap(g, 1904)
                self.drop(g)
                self.assertIsNone(self.tap(g),
                                  f"a stationary tap at {resting} was read as a Select")

    def test_a_dropped_sync_throws_away_the_cached_position_before_asking_again(self):
        """The clearing half, kept separate from the asking half so that a decoder with no
        device behind it -- which is every caller that passes no reader -- cannot carry a
        stale position across a storm it knows it missed."""
        from salaah.buttons import Gesture
        g = Gesture()
        self.tap(g, 1904)
        self.assertEqual(1904, g.resting, "the tap left no position to lose")
        self.drop(g)
        self.assertIsNone(g.resting,
                          "a dropped sync kept a position it can no longer vouch for")

    def test_a_swipe_that_comes_back_to_where_it_started_does_nothing(self):
        """Travel alone cannot catch this: out and back is zero. The full range can."""
        self.assertIsNone(self.press([1904, 2100, 1904]), "an out-and-back was acted on")
        self.assertIsNone(self.press([1904, 1500, 1904]), "an out-and-back was acted on")

    def test_a_contact_with_no_position_in_it_does_nothing(self):
        self.assertIsNone(self.press([]), "a contact that reported no position did something")

    def test_the_multi_touch_axis_and_marker_work_too(self):
        """Both position axes are accepted as a compatibility case. ABS_Y is what capability
        reads have identified on this ring; `[hardware]` Response 19 points out that the 2
        December capture merged both axes under "Y", so what it used then is unknown and no
        axis change has been established. The node layout did change between sessions."""
        from salaah.buttons import ABS_MT_POSITION_Y, NEXT, QUIETER
        self.assertEqual(QUIETER, self.press(self.CLIMBS, axis=ABS_MT_POSITION_Y))
        self.assertEqual(NEXT, self.press(self.MIDDLE, marker="tracking"))

    def test_the_middle_button_works_more_than_once_in_a_row(self):
        """`[mat]` Harry, 3 December 2026, twenty minutes after 2.69 reached the mat: the
        middle button paused the radio once and then did nothing -- "it seems like middle
        button will only work until a volume button is pressed prior". Five presses in a row:
        the first worked, the other four did nothing.

        THE SECOND PRESS SENDS NO POSITION AT ALL, and that is the whole fault. EV_ABS is
        emitted only when a value CHANGES. The middle button sits at 1904 and stays there, so
        the press after it is a touch down and a touch up with nothing between them. Every
        test before this one built each contact with its position included, because that is
        what the capture from the mat showed -- a capture of ONE press, which could not show
        what the second one leaves out.

        A volume swing moves Y to 3200 or 500, which re-arms exactly one middle press. That
        is the pattern he described, and it falls out of this test's shape rather than
        needing to be asserted separately.
        """
        from salaah.buttons import (ABS_Y, BTN_TOUCH, EV_ABS, EV_KEY, Gesture, NEXT, QUIETER)
        g = Gesture()

        def middle(reports: bool):
            """One middle press. `reports` is False for the ones the kernel stays quiet on."""
            g.event(EV_KEY, BTN_TOUCH, 1)
            if reports:
                g.event(EV_ABS, ABS_Y, 1904)
            return g.event(EV_KEY, BTN_TOUCH, 0)

        self.assertEqual(NEXT, middle(True), "the first press did not work either")
        for again in range(2, 6):
            self.assertEqual(NEXT, middle(False),
                             f"press {again} of five did nothing: a contact that reports no "
                             "position is being dropped rather than read as unchanged")

        # And the volume still behaves, including that it leaves the finger somewhere new.
        g.event(EV_KEY, BTN_TOUCH, 1)
        for y in self.CLIMBS:
            g.event(EV_ABS, ABS_Y, y)
        self.assertEqual(QUIETER, g.event(EV_KEY, BTN_TOUCH, 0), "the climbing swipe stopped working")
        self.assertEqual(NEXT, middle(True), "the middle button stopped working after a swipe")

    def test_one_press_is_one_action_even_when_the_ring_marks_it_twice(self):
        """`[mat]` Harry, 4 December 2026, with 2.70 on the mat: "in radio the middle button
        stops the radio but then after 1 second it plays automatically", and during Qur'an
        recitation the same press "doesn't do anything".

        ONE PRESS, TWO ACTIONS -- and the two symptoms are the same fault wearing different
        clothes. On the radio you can see a stop and a start. On the Qur'an the pause and the
        resume are close enough together that nothing appears to happen at all.

        Asked for, and he checked it: pressing once on the radio really did stop it and start
        it again on its own, and the recited verse never jumped. That ruled out the reader
        advancing and left only a press firing twice.

        WHY, AND IT IS 2.70's DOING. ended() is reached from two different signals, because
        devices differ in how they mark a contact closing: BTN_TOUCH going to 0, and
        ABS_MT_TRACKING_ID going negative. A ring sending BOTH ends one press twice. Before
        2.70 the phantom ending carried no position and fell out as None; 2.70 taught a
        positionless ending to use the resting value, which was right for a repeated press
        and handed the phantom an action as well.

        So this drives a ring that marks every contact both ways, which is what his does.
        """
        from salaah.buttons import (ABS_MT_TRACKING_ID, ABS_Y, BTN_TOUCH, EV_ABS, EV_KEY,
                                    Gesture, NEXT)
        g = Gesture()

        def press(reports: bool) -> list:
            """One physical press from a ring that marks the contact twice over."""
            said = []
            g.event(EV_KEY, BTN_TOUCH, 1)
            g.event(EV_ABS, ABS_MT_TRACKING_ID, 7)
            if reports:
                g.event(EV_ABS, ABS_Y, 1904)
            said.append(g.event(EV_KEY, BTN_TOUCH, 0))
            said.append(g.event(EV_ABS, ABS_MT_TRACKING_ID, -1))
            return [a for a in said if a is not None]

        self.assertEqual([NEXT], press(True),
                         "the first press gave more than one action, which on the radio is "
                         "a stop followed by a start")
        for again in range(2, 6):
            self.assertEqual([NEXT], press(False),
                             f"press {again} of five did not give exactly one action")

    def test_a_ring_that_marks_contacts_only_one_way_still_works(self):
        """The other half of the rule above. Requiring a contact to be open must not stop a
        device that only ever sends one of the two signals -- which is what every test in this
        class drove before today, and what the capture from the mat showed."""
        from salaah.buttons import ABS_Y, BTN_TOUCH, EV_ABS, EV_KEY, Gesture, NEXT
        g = Gesture()
        g.event(EV_KEY, BTN_TOUCH, 1)
        g.event(EV_ABS, ABS_Y, 1904)
        self.assertEqual(NEXT, g.event(EV_KEY, BTN_TOUCH, 0))
        g.event(EV_KEY, BTN_TOUCH, 1)
        self.assertEqual(NEXT, g.event(EV_KEY, BTN_TOUCH, 0),
                         "a silent repeat stopped working on a single-signal ring")

    def test_an_ending_with_no_contact_open_says_nothing(self):
        """A device that announces a contact closing without ever opening one -- which is what
        the phantom second ending looks like -- gets no action."""
        from salaah.buttons import ABS_MT_TRACKING_ID, EV_ABS, Gesture
        g = Gesture()
        self.assertIsNone(g.event(EV_ABS, ABS_MT_TRACKING_ID, -1))

    def test_a_press_before_any_position_is_known_is_still_ignored(self):
        """The limit of the rule above. Reading a silent contact as "where the last one was"
        needs a last one; with nothing ever reported there is no position to assume, and a
        guess would be an action nobody asked for."""
        from salaah.buttons import BTN_TOUCH, EV_KEY, Gesture
        g = Gesture()
        g.event(EV_KEY, BTN_TOUCH, 1)
        self.assertIsNone(g.event(EV_KEY, BTN_TOUCH, 0),
                          "a contact with no position ever seen invented one")

    def test_a_silent_contact_after_a_swipe_is_not_turned_into_a_select(self):
        """The other limit, and the one that could have made this fix worse than the fault.

        After a swipe the finger rests at 3200 or 500, nowhere near the middle band. A silent
        contact there must stay silent -- turning it into a Select would be a wrong action
        where before there was merely a missing one, which is the bad direction.
        """
        from salaah.buttons import ABS_Y, BTN_TOUCH, EV_ABS, EV_KEY, Gesture
        g = Gesture()
        g.event(EV_KEY, BTN_TOUCH, 1)
        for y in self.CLIMBS:
            g.event(EV_ABS, ABS_Y, y)
        g.event(EV_KEY, BTN_TOUCH, 0)
        g.event(EV_KEY, BTN_TOUCH, 1)
        self.assertIsNone(g.event(EV_KEY, BTN_TOUCH, 0),
                          "a silent contact resting at the end of a swipe fired an action")

    def test_a_ring_that_vanishes_mid_swipe_does_not_spend_it_on_the_next_press(self):
        """Reconnecting is the normal life of a Bluetooth ring. A half-finished swipe left
        lying about would be one wrong action every time it came back."""
        from salaah.buttons import ABS_Y, BTN_TOUCH, EV_ABS, EV_KEY, Gesture, NEXT
        g = Gesture()
        g.event(EV_KEY, BTN_TOUCH, 1)
        for y in self.CLIMBS[:5]:                    # half of a volume swipe
            g.event(EV_ABS, ABS_Y, y)
        g.forget()                                # the device went away
        g.event(EV_KEY, BTN_TOUCH, 1)             # and came back; a middle press follows
        g.event(EV_ABS, ABS_Y, 1904)
        self.assertEqual(NEXT, g.event(EV_KEY, BTN_TOUCH, 0),
                         "the abandoned swipe was spent on the next press")


class _Relay:
    """The service, as far as two mats can tell, with a line that takes [lag] seconds each way."""

    def __init__(self, lag=0.0):
        self.lag, self.now, self.ends, self.queue = lag, 0.0, [], []

    def link(self):
        relay = self

        class Link:
            def __init__(self):
                self.inbox, self.sent, self.closed = [("open",)], [], False

            def send(self, text):
                self.sent.append(json.loads(text))
                for other in relay.ends:
                    if other is not self:
                        relay.queue.append((relay.now + relay.lag, other, ("text", text)))

            def poll(self):
                got, self.inbox = self.inbox, []
                return got

            def close(self):
                self.closed = True

        self.ends.append(Link())
        return self.ends[-1]

    def step(self, dt):
        self.now += dt
        due = [q for q in self.queue if q[0] <= self.now]
        self.queue = [q for q in self.queue if q[0] > self.now]
        for _, end, item in due:
            end.inbox.append(item)


class TheChallengeOf325Test(unittest.TestCase):
    """3.25: two mats play Star Rally. Each shows itself on the left and judges only itself."""

    def two(self, lag=0.0, level=0):
        relay = _Relay(lag)
        a = challenge.Match(relay.link(), "host", level=level, rng=random.Random(1))
        b = challenge.Match(relay.link(), "join", "123456", rng=random.Random(2))
        a.step(0), b.step(0)
        relay.queue.clear()
        a.link.inbox.append(("text", '{"t":"matched","host":true,"how":"friend"}'))
        b.link.inbox.append(("text", '{"t":"matched","host":false,"how":"friend"}'))
        a.step(0), b.step(0)
        return relay, a, b

    def run_for(self, relay, a, b, seconds, keep=(True, True), until=None):
        for _ in range(int(seconds / 0.016)):
            relay.step(0.016)
            for m, up in zip((a, b), keep):
                if not m.over:
                    y = m.rules.y if up else (100 if m.rules.y > 540 else 980)
                    m.rules.move(0, y)
                m.step(0.016)
            if until and until():
                return True
        return False

    def test_the_host_presses_play_and_both_begin_at_its_level(self):
        relay, a, b = self.two(level=2)
        self.assertEqual(("ready", "ready"), (a.state, b.state))
        b.play()
        self.run_for(relay, a, b, 0.1)
        self.assertEqual("ready", b.state)                     # the guest cannot start it
        a.play()
        self.run_for(relay, a, b, 0.1)
        self.assertEqual(("playing", 2, 2), (b.state, b.level, b.rules.level))

    def test_a_rally_goes_back_and_forth_over_a_slow_line(self):
        for lag in (0.0, 0.15, 0.4):
            with self.subTest(lag=lag):
                relay, a, b = self.two(lag)
                a.play()
                self.run_for(relay, a, b, 30)
                self.assertGreaterEqual(a.rules.longest, 6)
                self.assertLessEqual(abs(a.rules.rally - b.rules.rally), 1)
                self.assertEqual(([0, 0], [0, 0]), (a.rules.score, b.rules.score))
                self.assertAlmostEqual(2 * lag, a.rules.rtt, delta=0.08)

    def test_the_two_agree_on_the_score_to_the_end(self):
        for lag, weak in ((0.0, 0), (0.25, 1)):
            with self.subTest(lag=lag, weak=weak):
                relay, a, b = self.two(lag)
                a.play()
                keep = (weak != 0, weak != 1)
                done = self.run_for(relay, a, b, 120, keep,
                                    until=lambda: a.rules.finished and b.rules.finished)
                self.assertTrue(done)
                self.assertEqual(a.rules.score, b.rules.score[::-1])
                self.assertEqual(7, max(a.rules.score))
                self.assertEqual(a.rules.winner, 1 - b.rules.winner)

    def test_the_star_waits_at_their_paddle_and_is_not_scored_by_guesswork(self):
        relay, a, b = self.two()
        a.play()
        self.run_for(relay, a, b, 0.1)
        rules = a.rules
        rules.x, rules.y, rules.vx, rules.vy, rules.speed = 1500, 500, 650.0, 0.0, 650.0
        rules.move(1, 100)                                      # nowhere near it
        for _ in range(200):
            rules.step(0.016)
        self.assertEqual((1808 - 26, [0, 0]), (rules.x, rules.score))
        rules.their_miss()
        self.assertEqual([1, 0], rules.score)

    def test_the_star_stands_still_at_their_paddle(self):
        rules = challenge.OnlineRules()
        rules.restart()
        rules.started = True
        rules.x, rules.y, rules.vx, rules.vy, rules.speed = 1700, 500, 650.0, 300.0, 650.0
        for _ in range(60):
            rules.step(0.016)
        there = (rules.x, rules.y)
        for _ in range(60):
            rules.step(0.016)
        self.assertEqual(there, (rules.x, rules.y))

    def test_a_tap_from_the_side_that_is_not_serving_launches_nothing(self):
        relay, a, b = self.two()
        a.play()
        b.begin(0)
        b.rules.serve()
        self.assertEqual((0, []), (b.rules.vx, b.rules.outbox))
        a.rules.serve()
        self.assertNotEqual(0, a.rules.vx)

    def test_a_star_going_away_is_shown_slower_by_the_time_the_answer_takes(self):
        rules = challenge.OnlineRules()
        rules.vx, rules.rtt = 848.0, 0.5
        self.assertAlmostEqual(2.0 / 2.5, rules.stretch)
        rules.vx = -848.0
        self.assertEqual(1.0, rules.stretch)

    def test_only_the_side_that_missed_serves_the_next(self):
        relay, a, b = self.two()
        a.play()
        self.run_for(relay, a, b, 20, keep=(True, False), until=lambda: a.rules.score[0] == 1)
        sent = [m for m in a.link.sent if m["t"] == "serve"]
        self.run_for(relay, a, b, 2, keep=(True, False), until=lambda: b.rules.vx != 0)
        self.assertEqual(len(sent), len([m for m in a.link.sent if m["t"] == "serve"]))
        self.assertLess(b.rules.vx, 0)                          # towards whoever missed

    def test_nonsense_from_a_stranger_is_ignored(self):
        relay, a, b = self.two()
        a.play()
        self.run_for(relay, a, b, 0.1)
        before = (a.rules.x, a.rules.score[:], a.rules.paddles[1], a.state)
        for bad in ('x', '[]', '7', 'null', '{}', '{"t":"p","y":"up"}', '{"t":"p","y":NaN}',
                    '{"t":"hit","x":1}', '{"t":"serve","x":0,"y":0,"vx":0,"vy":0,"speed":0}',
                    '{"t":"start","level":99}', '{"t":"p","y":true}'):
            a.heard(bad)
        self.assertEqual(before, (a.rules.x, a.rules.score[:], a.rules.paddles[1], a.state))
        a.heard('{"t":"p","y":99999}')
        self.assertLess(a.rules.paddles[1], 1080)

    def test_ten_seconds_of_silence_ends_it(self):
        relay, a, b = self.two()
        a.play()
        self.run_for(relay, a, b, 0.1)
        relay.queue.clear()
        for _ in range(int(9.5 / 0.05)):
            a.step(0.05)
        self.assertEqual("playing", a.state)
        for _ in range(20):
            a.step(0.05)
        self.assertEqual(("over", "lost"), (a.state, a.why))
        self.assertTrue(a.link.closed)

    def test_why_the_friend_went_is_said(self):
        for why, shown in (("pray", "friend_pray"), ("quit", "friend_quit"), ("lost", "friend_lost")):
            relay, a, b = self.two()
            a.link.inbox.append(("text", json.dumps({"t": "gone", "why": why})))
            a.step(0.016)
            self.assertEqual(("over", shown), (a.state, a.why))

    def test_waiting_gives_up_in_its_own_time_and_tells_the_service(self):
        for how, state, seconds, why in (("host", "code", 300, "expired"),
                                         ("find", "finding", 60, "nobody")):
            link = _Relay().link()
            m = challenge.Match(link, how)
            m.step(0)
            if how == "host":
                m.heard('{"t":"code","code":"654321"}')
            m.step(seconds - 1)
            self.assertEqual(state, m.state)
            m.step(2)
            self.assertEqual(("over", why, "bye"), (m.state, m.why, link.sent[-1]["t"]))

    def test_no_network_is_a_message_and_never_a_wait_for_ever(self):
        link = _Relay().link()
        link.inbox = [("closed",)]
        m = challenge.Match(link, "host")
        m.step(0.016)
        self.assertEqual(("over", "unreachable"), (m.state, m.why))

    def test_the_client_talks_to_a_real_socket_and_hangs_up(self):
        import base64, hashlib, socket, threading, time
        from salaah import wsclient
        server = socket.create_server(("127.0.0.1", 0))
        self.addCleanup(server.close)
        heard = []

        def serve():
            c, _ = server.accept()
            request = c.recv(2048).decode()
            key = request.split("Sec-WebSocket-Key: ")[1].split("\r\n")[0]
            accept = base64.b64encode(hashlib.sha1(
                (key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode()).digest()).decode()
            c.sendall(("HTTP/1.1 101 x\r\nUpgrade: websocket\r\nSec-WebSocket-Accept: "
                       + accept + "\r\n\r\n").encode() + b"\x81\x02hi" + b"\x81")
            time.sleep(0.05)
            c.sendall(b"\x03two")                               # a frame that arrives in halves
            data = b""
            while True:
                more = c.recv(1024)
                if not more:
                    break
                data += more
            heard.append(data)
            c.close()

        t = threading.Thread(target=serve, daemon=True)
        t.start()
        client = wsclient.Client("ws://127.0.0.1:%d/play" % server.getsockname()[1])
        got, end = [], time.time() + 5
        while len(got) < 3 and time.time() < end:
            got += client.poll()
            time.sleep(0.01)
        self.assertEqual([("open",), ("text", "hi"), ("text", "two")], got)
        client.send("yo")
        client.close()
        t.join(5)
        data = heard[0]
        self.assertEqual(0x81, data[0])
        self.assertEqual(0x80 | 2, data[1])                     # masked, as a client must
        self.assertEqual(b"yo", bytes(b ^ data[2 + i % 4] for i, b in enumerate(data[6:8])))
        self.assertIn(0x88, data)

    def test_the_services_own_tests_pass(self):
        import shutil, subprocess
        node = shutil.which("node")
        if not node:
            self.skipTest("no node here")
        folder = Path(__file__).parent.parent / "tools" / "challenge-worker"
        done = subprocess.run([node, "--test", "test_rooms.mjs"], cwd=folder,
                              capture_output=True, text=True, timeout=120)
        self.assertEqual(0, done.returncode, done.stdout[-3000:])

    def test_the_service_keeps_nothing(self):
        folder = Path(__file__).parent.parent / "tools" / "challenge-worker"
        for name in ("worker.js", "rooms.js"):
            code = (folder / name).read_text()
            self.assertNotRegex(code, r"\.storage\b|\bKV\b|console\.log")

    def test_the_pin_is_not_kept_as_typed_and_opens_only_itself(self):
        sealed = challenge_ui.seal("4821")
        self.assertNotIn("4821", sealed)
        self.assertTrue(challenge_ui.opens("4821", sealed))
        self.assertFalse(challenge_ui.opens("4822", sealed))
        self.assertFalse(challenge_ui.opens("4821", ""))

    def test_it_is_off_until_somebody_turns_it_on(self):
        s = Settings()
        self.assertEqual((False, False, ""), (s.online_play, s.online_find, s.parent_pin))


class TheEditsOf326Test(unittest.TestCase):
    """3.26: the two Eid tiles with their holding pages, and Light the Letters on one row."""

    LANGS = ("en", "fr", "es", "pt", "ru", "ur", "hi", "bn", "zh")

    def test_the_eid_adha_page_is_still_a_holding_page(self):
        for name in ("eidadha",):     # Eid al-Fitr got its ten pages at 3.31
            data = json.loads((ASSETS / "content" / "topics" / f"{name}.json").read_text(encoding="utf-8"))
            with self.subTest(name):
                self.assertEqual(1, len(data["items"]))
                for part in (data["title"], data["note"], data["items"][0]["head"], data["items"][0]["body"]):
                    self.assertEqual(set(self.LANGS), set(part))
                self.assertEqual("Coming soon", data["items"][0]["head"]["en"])

    def test_the_eid_tiles_are_in_the_menu_and_drawn_in_every_set(self):
        from PIL import Image
        from salaah.topics import ORDER
        from salaah.ui import KNOWLEDGE_TILES
        know = ASSETS / "knowledge-menu"
        meta = json.loads((know / "menu.json").read_text(encoding="utf-8"))
        for name in ("eidfitr", "eidadha"):
            self.assertIn(name, ORDER)
            self.assertIn(name, KNOWLEDGE_TILES)
            self.assertIn(name, meta["tiles"])
            for kind in ("", "-mono", "-mono-white", "-black"):
                with Image.open(know / "tiles" / f"{name}{kind}.webp") as film:
                    self.assertEqual(((284, 275), 36), (film.size, film.n_frames), name + kind)

    def test_each_harder_level_is_one_letter_wider_and_faster(self):
        from salaah.light_letters import LEVELS
        self.assertEqual([("beginner", 6, 70.0), ("medium", 7, 70.0 * 1.5), ("expert", 8, 70.0 * 2)],
                         [tuple(level) for level in LEVELS])

    def test_the_widest_row_still_fits_the_screen_with_room_to_drift(self):
        from salaah.light_letters import Rules, WIDE
        g = Rules(level=2)
        self.assertLess(g.block_width, WIDE - 100)

class TheGameSoundsOf327Test(unittest.TestCase):
    """3.27. Harry: sound effects for Star Rally and Light the Letters."""

    def setUp(self):
        from types import SimpleNamespace
        from salaah import effects
        self.effects_module = effects
        self.settings = SimpleNamespace(game_sounds=True, recitation=True, volume=60)
        self.win = SimpleNamespace(settings=self.settings, call_box=None, asleep=False)
        self.fx = effects.Effects(self.win, ASSETS, player="pw-play")
        self.started = []

        class Process:
            def __init__(inner, command, **_):
                inner.command, inner.done = command, None
                self.started.append(inner)

            def poll(inner):
                return inner.done

            def terminate(inner):
                inner.done = -15

        self.real = effects.subprocess.Popen
        effects.subprocess.Popen = Process
        self.addCleanup(setattr, effects.subprocess, "Popen", self.real)

    def test_every_sound_is_there_and_is_short(self):
        import wave
        for name in self.effects_module.NAMES:
            with self.subTest(name), wave.open(str(ASSETS / "sfx" / f"{name}.wav"), "rb") as w:
                seconds = w.getnframes() / w.getframerate()
                self.assertTrue(0.03 < seconds <= self.effects_module.ENDINGS.get(name, 1.0), seconds)

    def test_it_plays_at_the_mats_volume(self):
        self.assertTrue(self.fx.play("paddle"))
        self.assertEqual("--volume=0.60", self.started[0].command[1])
        self.assertTrue(self.started[0].command[2].endswith("paddle.wav"))

    def test_it_is_not_turned_down_twice_when_the_output_carries_the_level(self):
        from types import SimpleNamespace
        from salaah import audio
        was, audio.THE_OUTPUT = audio.THE_OUTPUT, SimpleNamespace(carrying=True)
        self.addCleanup(setattr, audio, "THE_OUTPUT", was)
        self.fx.play("paddle")
        self.assertEqual("--volume=1.00", self.started[0].command[1])

    def test_everything_that_silences_it(self):
        for name, thing, value in (("switch off", "game_sounds", False), ("bar silent", "recitation", False),
                                   ("volume at nothing", "volume", 0), ("the call is up", "call_box", object()),
                                   ("asleep", "asleep", True)):
            with self.subTest(name):
                holder = self.settings if hasattr(self.settings, thing) else self.win
                was = getattr(holder, thing)
                setattr(holder, thing, value)
                self.assertFalse(self.fx.play("laser"))
                setattr(holder, thing, was)
        self.assertEqual([], self.started)

    def test_there_is_a_limit_but_the_end_is_always_heard(self):
        for _ in range(20):
            self.fx.play("laser")
        self.assertEqual(self.effects_module.AT_ONCE, len(self.started))
        self.assertTrue(self.fx.play("finish"))
        for p in self.started:
            p.done = 0
        self.assertTrue(self.fx.play("laser"))

    def test_stopping_ends_them_and_forgets_the_wait(self):
        self.fx.play("finish")
        self.assertGreater(self.fx.wait_for_finish(), 500)
        self.fx.stop()
        self.assertEqual(-15, self.started[0].done)
        self.assertEqual(0, self.fx.wait_for_finish())

    def test_the_setting_is_on_from_the_start(self):
        from salaah.settings import Settings
        self.assertTrue(Settings().game_sounds)

    def test_every_language_but_arabic_names_the_switch(self):
        for lang in ("en", "fr", "es", "pt", "ru", "ur", "hi", "bn", "zh"):
            pack = json.loads((ASSETS / "content" / "packs" / lang / "pack.json").read_text(encoding="utf-8"))
            self.assertIn('"settings.game_sounds"', json.dumps(pack), lang)

class TheSoundsOf328Test(unittest.TestCase):
    """3.28. Harry: sounds in four more games and Journey to the Mosque, and one jingle."""

    def test_the_jingle_is_three_seconds(self):
        import wave
        from salaah.effects import ENDINGS
        with wave.open(str(ASSETS / "sfx" / "jingle.wav"), "rb") as w:
            self.assertEqual(3.0, w.getnframes() / w.getframerate())
        self.assertEqual(3.0, ENDINGS["jingle"])

    def test_the_jingle_holds_the_praise_back_and_is_never_dropped(self):
        from types import SimpleNamespace
        from salaah import effects
        win = SimpleNamespace(settings=SimpleNamespace(game_sounds=True, recitation=True, volume=60),
                              call_box=None, asleep=False)
        fx = effects.Effects(win, ASSETS, player="pw-play")
        real, effects.subprocess.Popen = effects.subprocess.Popen, lambda *a, **k: SimpleNamespace(poll=lambda: None)
        self.addCleanup(setattr, effects.subprocess, "Popen", real)
        for _ in range(effects.AT_ONCE):
            fx.play("tile")
        self.assertTrue(fx.play("jingle"))
        self.assertGreater(fx.wait_for_finish(), 2500)


class TheEidAlFitrPagesOf331Test(unittest.TestCase):
    """3.31. Harry: "eid ul fitr is ready to be inserted": ten films and their pages."""

    def data(self):
        return json.loads((ASSETS / "content" / "topics" / "eidfitr.json").read_text(encoding="utf-8"))

    def test_ten_pages_with_sources_and_no_arabic_strings(self):
        data = self.data()
        self.assertEqual(10, len(data["items"]))
        for i, item in enumerate(data["items"]):
            with self.subTest(i):
                self.assertTrue(item["ref"])
                for key in ("head", "body"):
                    self.assertEqual(set("en fr es pt ru ur hi bn zh".split()), set(item[key]))
                    self.assertTrue(all(item[key].values()))

    def test_ten_films_the_size_of_the_other_topics(self):
        from PIL import Image
        films = sorted((ASSETS / "content" / "topics" / "eidfitr" / "films").glob("*.webp"))
        self.assertEqual([f"{n:02d}.webp" for n in range(1, 11)], [f.name for f in films])
        for path in films:
            with self.subTest(path.name):
                with Image.open(path) as im:
                    self.assertEqual(((1280, 580), 72), (im.size, im.n_frames))

    def test_what_only_scholars_say_is_not_put_in_the_prophets_mouth(self):
        items = self.data()["items"]
        self.assertIn("Some scholars say", items[6]["body"]["en"])
        self.assertIn("Scholars mention", items[7]["body"]["en"])
        self.assertIn("every people has its festival", items[9]["body"]["en"])
        self.assertNotIn("happiness and play", items[9]["body"]["en"])

    def test_the_sources_page_counts_eid_among_the_explanations(self):
        self.assertIn("Eid al-Fitr", (ASSETS / "content" / "sources.json").read_text(encoding="utf-8"))



if __name__ == "__main__":
    unittest.main()


class TranslationTest(unittest.TestCase):
    """English and French beside the Arabic."""

    def setUp(self):
        from salaah.content import load
        self.content = load(Path(__file__).resolve().parent.parent / "assets")

    def test_every_language_matches_the_arabic_line_for_line(self):
        shipping = [k for k, v in self.content.translations.items() if not v.personal]
        self.assertGreaterEqual(len(shipping), 6, "en, fr, ur, es, zh, hi")
        for lang in shipping:
            tr = self.content.translations[lang]
            for key, arabic in self.content.arabic.items():
                if key in tr.lines:
                    self.assertEqual(len(arabic), len(tr.lines[key]), f"{lang} {key}")
            for step in self.content.steps.values():
                if step.recitation != "intention":
                    self.assertIn(step.recitation, tr.lines, f"{lang} has {step.recitation}")

    def test_every_line_says_where_it_came_from(self):
        for tr in self.content.translations.values():
            self.assertEqual(set(tr.lines), set(tr.sources))
            self.assertTrue(tr.about)

    def test_the_intention_is_in_the_chosen_language(self):
        fr = self.content.translations["fr"]
        self.assertEqual("J'ai l'intention d'accomplir 2 rak'ats sunnah de Fajr",
                         fr.intend(2, "sunnah", "fajr"))
        en = self.content.translations["en"]
        self.assertEqual("I intend to perform 4 Rakats Fardh of Dhuhr", en.intend(4, "farz", "dhuhr"))

    def test_a_translation_out_of_step_is_left_out(self):
        tr = self.content.translations["en"]
        self.assertIsNone(tr.for_key("fatiha", 6))
        self.assertIsNone(tr.for_key("no_such_thing", 1))


class PersonalTranslationTest(unittest.TestCase):
    """A *.personal.json translation is for one private device, never for a device that is sold."""

    def setUp(self):
        from salaah.content import load
        self.root = Path(__file__).resolve().parent.parent / "assets"
        self.content = load(self.root)

    def test_they_are_marked_and_say_so(self):
        personal = [t for t in self.content.translations.values() if t.personal]
        for tr in personal:
            self.assertIn("PERSONAL USE ONLY", tr.about)
            self.assertIn("publisher", tr.about)
        for tr in self.content.translations.values():
            named = tr.lang.replace("-", ".") + ".personal.json"
            self.assertEqual(tr.personal, (self.root / "content" / "translations" / named).is_file()
                             or f"{tr.lang}.personal.json" in
                             [p.name for p in (self.root / "content" / "translations").glob("*.json")])

    def test_the_shipped_ones_are_ours_alone(self):
        for tr in self.content.translations.values():
            if tr.personal:
                continue
            for key, source in tr.sources.items():
                self.assertNotIn("Clear Qur'an", source, f"{tr.lang} {key}")
                self.assertNotIn("Rashid Maash", source, f"{tr.lang} {key}")

    def test_they_match_the_arabic_line_for_line(self):
        for tr in self.content.translations.values():
            if not tr.personal:
                continue
            for key, arabic in self.content.arabic.items():
                if key in tr.lines:
                    self.assertEqual(len(arabic), len(tr.lines[key]), f"{tr.lang} {key}")


class ScreenPickingTest(unittest.TestCase):
    """Which screen the words go on and which gets the posture. Worked out from the shapes of
    the screens, so the two HDMI sockets can be either way round."""

    class Screen:
        def __init__(self, name, width, height):
            self._name, self.box = name, (width, height)

        def name(self):
            return self._name

        def geometry(self):
            from salaah.qt import QtCore
            return QtCore.QRect(0, 0, *self.box)

    class App:
        def __init__(self, *screens):
            self._screens = list(screens)

        def screens(self):
            return self._screens

        def primaryScreen(self):
            return self._screens[0] if self._screens else None

    def setUp(self):
        from salaah import main
        self.main = main
        self.big = self.Screen("HDMI-A-1", 1920, 1200)
        self.small_upright = self.Screen("HDMI-A-2", 600, 1024)
        self.small_flat = self.Screen("HDMI-A-2", 1024, 600)

    def pick(self, *screens, **names):
        return self.main.pick_screens(self.App(*screens), **names)

    def test_the_seven_inch_is_found_by_its_shape_either_way_round(self):
        for small in (self.small_upright, self.small_flat):
            self.assertTrue(self.main.looks_like_the_seven_inch(small))
        self.assertFalse(self.main.looks_like_the_seven_inch(self.big))

    def test_the_sockets_can_be_either_way_round(self):
        for order in ((self.big, self.small_upright), (self.small_upright, self.big)):
            main, side = self.pick(*order)
            self.assertIs(self.big, main, "the words go on the big screen")
            self.assertIs(self.small_upright, side, "the posture goes on the 7 inch")

    def test_the_names_can_swap_over_without_changing_anything(self):
        # the same two panels, reported with each other's names after a reboot
        swapped = (self.Screen("HDMI-A-2", 1920, 1200), self.Screen("HDMI-A-1", 600, 1024))
        main, side = self.pick(*swapped)
        self.assertEqual((1920, 1200), main.box)
        self.assertEqual((600, 1024), side.box)

    def test_one_screen_on_its_own_gets_the_words(self):
        main, side = self.pick(self.big)
        self.assertIs(self.big, main)
        self.assertIsNone(side, "no posture screen to use")

    def test_a_name_overrules_the_shape(self):
        main, side = self.pick(self.big, self.small_upright, main_name="HDMI-A-2")
        self.assertIs(self.small_upright, main, "asked for by name")
        self.assertIs(self.big, side)

    def test_two_ordinary_monitors_still_work_for_trying_it_out(self):
        second = self.Screen("HDMI-A-2", 1280, 720)
        main, side = self.pick(self.big, second)
        self.assertIs(self.big, main)
        self.assertIs(second, side, "the smaller one stands in for the 7 inch")

    def test_no_screens_at_all_does_not_fall_over(self):
        main, side = self.main.pick_screens(self.App())
        self.assertIsNone(main)
        self.assertIsNone(side)


class TheScreensSettleBeforeTheAppChoosesTest(unittest.TestCase):
    """2.78. Harry, 10 December 2026: after Reboot app, an update or a language change, about half
    the time the posture picture came up on the main screen. His log showed the app choosing its
    screens in the instant it was started, while the desktop was still putting them back."""

    MAIN = ("HDMI-A-1", 1080, 0, 1920, 1200)
    SIDE = ("HDMI-A-2", 0, 0, 1080, 1920)
    SIDE_UNTURNED = ("HDMI-A-2", 1920, 0, 1920, 1080)

    def run_the_wait(self, sequence, expected, **kw):
        """Feeds [sequence] of looks, one per tenth of a second, on a clock that only the wait
        moves. Returns (settled, seconds taken, looks used, said)."""
        from salaah import layout
        clock = [0.0]
        looks = [0]
        said = []

        def look():
            at = min(looks[0], len(sequence) - 1)
            looks[0] += 1
            return tuple(sorted(sequence[at]))

        def sleep(seconds):
            clock[0] += seconds

        ok = layout.wait_for_the_screens(look, expected, sleep=sleep, now=lambda: clock[0],
                                         say=said.append, **kw)
        return ok, clock[0], looks[0], said

    def test_a_mat_that_expects_nothing_does_not_wait(self):
        ok, seconds, looks, _ = self.run_the_wait([()], set())
        self.assertTrue(ok)
        self.assertEqual(0, seconds)

    def test_both_screens_present_and_still_settle_after_the_stable_time(self):
        ok, seconds, _, _ = self.run_the_wait([(self.MAIN, self.SIDE)], {"hdmi-a-1", "hdmi-a-2"})
        self.assertTrue(ok)
        self.assertAlmostEqual(2.0, seconds, delta=0.2)

    def test_a_seven_inch_that_arrives_late_is_waited_for(self):
        """The 'posture screen: none' start: the 7in is missing for a few seconds."""
        late = [(self.MAIN,)] * 30 + [(self.MAIN, self.SIDE)]
        ok, seconds, _, said = self.run_the_wait(late, {"hdmi-a-1", "hdmi-a-2"})
        self.assertTrue(ok)
        self.assertGreaterEqual(seconds, 3.0 + 2.0 - 0.3, "it did not wait for the 7in AND for it to stand still")
        self.assertTrue(any("hdmi-a-2" in line for line in said))

    def test_a_seven_inch_that_is_there_but_not_yet_turned_upright_is_waited_for(self):
        """The 'HDMI-A-2 1920x1080 ... (named)' start: there, but still flat."""
        flat_then_turned = [(self.MAIN, self.SIDE_UNTURNED)] * 15 + [(self.MAIN, self.SIDE)]
        ok, seconds, _, _ = self.run_the_wait(flat_then_turned, {"hdmi-a-1", "hdmi-a-2"})
        self.assertTrue(ok)
        self.assertGreaterEqual(seconds, 1.4 + 2.0 - 0.3, "it believed the layout while it was still changing")

    def test_a_screen_that_never_comes_is_given_up_on(self):
        ok, seconds, _, said = self.run_the_wait([(self.MAIN,)], {"hdmi-a-1", "hdmi-a-2"})
        self.assertFalse(ok)
        self.assertAlmostEqual(20.0, seconds, delta=0.3)
        self.assertTrue(any("gave up" in line for line in said))

    def test_the_wait_is_cut_short_by_a_different_give_up_time(self):
        ok, seconds, _, _ = self.run_the_wait([(self.MAIN,)], {"hdmi-a-1", "hdmi-a-2"}, give_up_after=5.0)
        self.assertFalse(ok)
        self.assertAlmostEqual(5.0, seconds, delta=0.3)

    def test_what_a_mat_expects(self):
        from salaah import layout
        both = layout.expected_outputs("HDMI-A-1", "HDMI-A-2", "", "")
        self.assertEqual({"hdmi-a-1", "hdmi-a-2"}, both)
        self.assertEqual({"hdmi-a-1", "hdmi-a-2"}, layout.expected_outputs("", "", "HDMI-A-1", "HDMI-A-2"))
        self.assertEqual({"hdmi-a-1"}, layout.expected_outputs("HDMI-A-1", "HDMI-A-2", "", "", "off"),
                         "a mat told to ignore the 7in waits for it anyway")
        self.assertEqual({"hdmi-a-1"}, layout.expected_outputs("HDMI-A-1", "HDMI-A-2", "", "", "window"))
        self.assertEqual(set(), layout.expected_outputs("", "", "", ""))

    def test_a_change_after_the_choice_means_start_again_but_not_forever(self):
        from salaah import layout
        taken = ((self.MAIN,))
        fresh = (self.MAIN, self.SIDE)
        both = {"hdmi-a-1", "hdmi-a-2"}
        self.assertTrue(layout.should_start_again(taken, fresh, both, restarts=0, since_start=3))
        self.assertFalse(layout.should_start_again(fresh, fresh, both, restarts=0, since_start=3),
                         "nothing changed")
        self.assertFalse(layout.should_start_again(taken, fresh, both, restarts=3, since_start=3),
                         "no end to the restarts")
        self.assertTrue(layout.should_start_again(taken, fresh, both, restarts=2, since_start=3))
        self.assertFalse(layout.should_start_again(taken, fresh, both, restarts=0, since_start=31),
                         "a layout change an hour in is a sleep or a cable, not an early start")

    def test_with_nothing_expected_only_a_screen_arriving_counts(self):
        from salaah import layout
        one, two = (self.MAIN,), (self.MAIN, self.SIDE)
        self.assertTrue(layout.should_start_again(one, two, set(), restarts=0, since_start=3))
        self.assertFalse(layout.should_start_again(two, one, set(), restarts=0, since_start=3),
                         "a cable pulled")

    def test_the_restart_count_is_read_from_the_environment(self):
        from salaah import layout
        self.assertEqual(0, layout.restarts_so_far({}))
        self.assertEqual(2, layout.restarts_so_far({layout.ENVIRONMENT_KEY: "2"}))
        self.assertEqual(0, layout.restarts_so_far({layout.ENVIRONMENT_KEY: "x"}))
        self.assertEqual(0, layout.restarts_so_far({layout.ENVIRONMENT_KEY: "-4"}))

    def test_a_screen_that_has_gone_is_a_screen_that_is_not_there(self):
        from salaah import layout

        class Gone:
            def name(self):
                raise RuntimeError("wrapped C/C++ object has been deleted")

            def geometry(self):
                raise RuntimeError("gone")

        class Here:
            def name(self):
                return "HDMI-A-1"

            def geometry(self):
                class G:
                    x = lambda s: 0
                    y = lambda s: 0
                    width = lambda s: 1920
                    height = lambda s: 1200
                return G()

        self.assertEqual((("HDMI-A-1", 0, 0, 1920, 1200),), layout.snapshot([Gone(), Here()]))

    def test_the_app_waits_before_it_chooses_and_watches_after(self):
        """The order in main(): wait, THEN pick. A source check, because main() cannot be run
        here without a desktop."""
        import inspect
        from salaah import main
        text = inspect.getsource(main.main)
        self.assertLess(text.index("layout.wait_for_the_screens"), text.index("pick_screens(app, main_name"),
                        "the screens are chosen before the app has waited for them")
        self.assertLess(text.index("pick_screens(app, main_name"), text.index("watch_the_layout("))

    def test_a_miss_does_not_make_the_mat_forget_its_seven_inch(self):
        from salaah import main
        from salaah.settings import Settings
        kept = Settings(main_output="HDMI-A-1", side_output="HDMI-A-2")
        kept.save = lambda: None
        big = ScreenPickingTest.Screen("HDMI-A-1", 1920, 1200)
        main.remember(kept, big, None)
        self.assertEqual("HDMI-A-2", kept.side_output)
        small = ScreenPickingTest.Screen("HDMI-A-3", 600, 1024)
        main.remember(kept, big, small)
        self.assertEqual("HDMI-A-3", kept.side_output, "a different screen should still replace it")


class AWindowThatDriftsIsPutBackTest(unittest.TestCase):
    """2.78b. Harry's journal, 11 December 2026: the screens were chosen right every time, and
    about one start in three the posture window ended on the main screen anyway, after being
    "covered by hand" -- which on Wayland leaves an ordinary window on the wrong screen."""

    def run_it(self, where_after, **kw):
        """[where_after]: for each time the window has been asked, whether it ends up right."""
        from salaah import layout
        clock = [0.0]
        asked = [0]
        said = []

        def current():
            if asked[0] == 0:
                return where_after[0]
            return where_after[min(asked[0], len(where_after) - 1)]

        def ask_again():
            asked[0] += 1

        ok = layout.settle_on_screen(current, ask_again, sleep=lambda t: clock.__setitem__(0, clock[0] + t),
                                     now=lambda: clock[0], say=said.append, **kw)
        return ok, asked[0], clock[0], said

    def test_a_window_already_on_its_screen_is_left_alone(self):
        ok, asked, seconds, said = self.run_it([True])
        self.assertTrue(ok)
        self.assertEqual(0, asked)
        self.assertEqual([], said)
        self.assertLess(seconds, 1.0)

    def test_a_window_on_the_wrong_screen_is_asked_again_until_it_is_right(self):
        ok, asked, _, said = self.run_it([False, False, True])
        self.assertTrue(ok)
        self.assertEqual(2, asked)
        self.assertTrue(any("putting it back" in line for line in said))
        self.assertTrue(any("after 3 tries" in line for line in said))

    def test_a_window_that_will_not_stay_is_given_up_on_after_the_tries(self):
        from salaah import layout
        ok, asked, _, _ = self.run_it([False])
        self.assertFalse(ok)
        self.assertEqual(layout.PUT_BACK_TIMES, asked)

    def test_a_window_that_is_right_for_a_moment_and_then_moves_is_not_believed(self):
        """The split second: right at first, then the desktop moves it."""
        from salaah import layout
        clock = [0.0]
        said = []
        asked = [0]
        # right until 0.2 s after each ask, wrong after, except after the third ask, when it stays
        last_ask = [0.0]

        def current():
            if asked[0] >= 3:
                return True
            return clock[0] - last_ask[0] < 0.2

        def ask_again():
            asked[0] += 1
            last_ask[0] = clock[0]

        ok = layout.settle_on_screen(current, ask_again,
                                     sleep=lambda t: clock.__setitem__(0, clock[0] + t),
                                     now=lambda: clock[0], say=said.append)
        self.assertTrue(ok)
        self.assertEqual(3, asked[0], "a window that was right for 0.2 s was believed")

    def test_a_window_that_flickers_away_and_back_must_stay_for_the_full_time_after_coming_back(self):
        from salaah import layout
        clock = [0.0]

        def current():
            t = clock[0]
            return t < 0.3 or t >= 0.6

        ok = layout.settle_on_screen(current, lambda: None,
                                     sleep=lambda t: clock.__setitem__(0, clock[0] + t),
                                     now=lambda: clock[0], say=lambda line: None)
        self.assertTrue(ok)
        self.assertGreaterEqual(clock[0], 0.95, "believed a window that had only just come back")

    def test_the_main_source_does_not_cover_by_hand_on_wayland(self):
        import inspect
        from salaah import main
        text = inspect.getsource(main._fill_screen)
        self.assertIn("put_on_screen(app, widget, screen)", text)
        self.assertIn('app.platformName() != "wayland"', text)
        self.assertIn("put_on_screen(app, widget, screen)", inspect.getsource(main._report_windows))
        self.assertIn("keep_windows_in_place(", inspect.getsource(main.main))


class TheShutdownIntentTest(unittest.TestCase):
    """2.79. Hardware replies to Software Responses 27 and 28, 10 December 2026: a BCM22 pulse
    on Yes, enabled by /etc/mysalaah/carrier.json, otherwise nothing at all."""

    def profile(self, text):
        import os
        import tempfile
        from salaah import power
        handle = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False)
        handle.write(text)
        handle.close()
        self.addCleanup(os.unlink, handle.name)
        return power.load_carrier_profile(handle.name)

    # --- the profile --------------------------------------------------------------------

    def test_a_valid_profile_is_read_as_written(self):
        got = self.profile('{"shutdown_intent_bcm22": true, "watch_pin_3": false}')
        self.assertEqual((True, False, ""), (got.shutdown_intent_bcm22, got.watch_pin_3, got.reason))
        got = self.profile('{"shutdown_intent_bcm22": false, "watch_pin_3": false}')
        self.assertEqual((False, False, ""), (got.shutdown_intent_bcm22, got.watch_pin_3, got.reason))

    def test_anything_wrong_falls_back_as_a_unit_to_the_legacy_defaults(self):
        bad = ['{"shutdown_intent_bcm22": true}',                      # a key missing
               '{"watch_pin_3": false}',
               '{"shutdown_intent_bcm22": "true", "watch_pin_3": false}',   # not a Boolean
               '{"shutdown_intent_bcm22": 1, "watch_pin_3": false}',
               '{"shutdown_intent_bcm22": true, "watch_pin_3": null}',
               '[true, false]', '"x"', '{not json', '',
               '["shutdown_intent_bcm22", "watch_pin_3"]']        # a list that names the keys
        for text in bad:
            with self.subTest(text):
                got = self.profile(text)
                self.assertEqual((False, True), (got.shutdown_intent_bcm22, got.watch_pin_3),
                                 "a valid key beside a bad one was trusted")
                self.assertTrue(got.reason)

    def test_a_missing_file_falls_back(self):
        from salaah import power
        got = power.load_carrier_profile("/nonexistent/carrier.json")
        self.assertEqual((False, True), (got.shutdown_intent_bcm22, got.watch_pin_3))
        self.assertIn("not there", got.reason)

    # --- the line ---------------------------------------------------------------------

    class Pinctrl:
        """Records every pinctrl command, fails on request."""
        def __init__(self, fail_on=()):
            self.calls = []
            self.fail_on = set(fail_on)

        def __call__(self, argv, **kw):
            import subprocess
            self.calls.append(list(argv))
            n = len(self.calls)
            code = 1 if n in self.fail_on else 0
            return subprocess.CompletedProcess(argv, code, "", "refused" if code else "")

    def intent(self, **kw):
        from salaah.power import ShutdownIntent
        fake = self.Pinctrl(**kw)
        return ShutdownIntent(run=fake), fake

    def test_starting_drives_bcm22_low_and_nothing_else(self):
        line, fake = self.intent()
        self.assertTrue(line.start())
        self.assertEqual([["/usr/bin/pinctrl", "set", "22", "op", "dl"]], fake.calls)

    def test_a_pulse_is_low_high_low_in_that_order_with_the_hold_between(self):
        line, fake = self.intent()
        line.start()
        fake.calls.clear()
        times = iter([10.0, 10.2])
        slept = []
        seen = line.pulse(hold=0.15, clock=lambda: next(times), sleep=slept.append)
        self.assertEqual([["/usr/bin/pinctrl", "set", "22", "op", "dh"],
                          ["/usr/bin/pinctrl", "set", "22", "op", "dl"]], fake.calls)
        self.assertEqual([0.15], slept)
        self.assertEqual((10.0, True, 10.2, True), (seen["rise"], seen["rise_ok"], seen["low"], seen["low_ok"]))

    def test_a_failed_rising_edge_still_tries_to_put_the_line_low(self):
        line, fake = self.intent(fail_on={2})            # start() is call 1; the rise is call 2
        line.start()
        fake.calls.clear()
        fake.fail_on = {1}
        seen = line.pulse(hold=0, sleep=lambda t: None)
        self.assertFalse(seen["rise_ok"])
        self.assertTrue(seen["low_ok"])
        self.assertEqual(2, len(fake.calls), "the line was not driven low after a failed rise")
        self.assertTrue(seen["why"])

    def test_a_failed_return_low_is_reported(self):
        line, fake = self.intent()
        line.start()
        fake.calls.clear()
        fake.fail_on = {2}
        seen = line.pulse(hold=0, sleep=lambda t: None)
        self.assertTrue(seen["rise_ok"])
        self.assertFalse(seen["low_ok"])

    # --- the window: where the pulse is and is not sent --------------------------------------

    def source(self, name):
        import inspect
        from salaah import ui
        return inspect.getsource(getattr(ui.MainWindow, name))

    def test_the_pulse_goes_after_the_backlight_settles_and_before_the_halt(self):
        text = self.source("shut_the_mat_down")
        self.assertLess(text.index("self.backlight.settle(5.0)"), text.index("self.send_the_shutdown_intent()"))
        self.assertLess(text.index("self.send_the_shutdown_intent()"), text.index("self.halt.now()"))

    def test_nothing_else_sends_a_pulse(self):
        """Sleep, restart, cancel, expiry and opening the dialog must not reach the line."""
        import inspect
        from salaah import ui
        whole = inspect.getsource(ui)
        self.assertEqual(1, whole.count("self.send_the_shutdown_intent()"),
                         "the pulse is sent from somewhere other than the one Yes handler")
        self.assertEqual(1, whole.count(".pulse("))

    def test_a_mat_with_no_intent_line_does_nothing_in_the_handler(self):
        from salaah import ui
        window = ui.MainWindow.__new__(ui.MainWindow)
        window.intent = None
        window.send_the_shutdown_intent()                # must simply return

    def test_the_handler_pulses_prints_and_never_raises(self):
        import contextlib
        import io
        from salaah import ui
        window = ui.MainWindow.__new__(ui.MainWindow)

        class Boom:
            pin = 22

            def pulse(self):
                raise OSError("no")

        window.intent = Boom()
        out = io.StringIO()
        with contextlib.redirect_stderr(out):
            window.send_the_shutdown_intent()
        self.assertIn("halting anyway", out.getvalue())

        line, fake = self.intent()
        line.start()
        window.intent = line
        out = io.StringIO()
        with contextlib.redirect_stderr(out):
            window.send_the_shutdown_intent()
        self.assertIn("rising edge requested", out.getvalue())
        self.assertIn("halt command next", out.getvalue())

    def test_main_builds_the_line_only_from_the_profile_and_skips_bcm3_when_told(self):
        import inspect
        from salaah import main
        text = inspect.getsource(main.main)
        self.assertIn("if profile.shutdown_intent_bcm22:", text)
        self.assertIn("pins=PINS if profile.watch_pin_3 else (PIN,)", text)
        self.assertLess(text.index("load_carrier_profile()"), text.index("SleepSwitch("))

    def test_a_window_builds_with_no_intent_line_so_the_suite_touches_no_pin(self):
        import inspect
        from salaah import ui
        self.assertIn("self.intent = None", inspect.getsource(ui.MainWindow.__init__))


class TheKalimaTileMovedTest(unittest.TestCase):
    """2.80. The tile is part of the DRAWING, so it has to be right in every film: the du'a
    films must have nothing in the old square, the Knowledge films must have a tile in the
    new one, in every language and the colour theme."""

    ROOT = Path(__file__).resolve().parent.parent / "assets"

    def films(self, folder):
        import json
        meta = json.loads((self.ROOT / folder / "menu.json").read_text(encoding="utf-8"))
        names = sorted(set(meta["films"].values())) + ["menu-colour.gif"]
        return meta, names

    def ink_in(self, path, box, frames=(0, 12, 24)):
        """The fewest 'drawn' pixels found in that box over a few frames: pixels that differ from
        the film's own background."""
        import numpy as np
        from PIL import Image
        least = None
        with Image.open(path) as film:
            for i in frames:
                film.seek(min(i, film.n_frames - 1))
                a = np.asarray(film.convert("RGB")).astype(int)
                ground = a[5, 5]
                x0, y0, x1, y1 = box
                part = a[y0:y1, x0:x1]
                drawn = int((abs(part - ground).sum(axis=2) > 60).sum())
                least = drawn if least is None else min(least, drawn)
        return least

    def test_the_dua_films_have_nothing_left_where_the_kalima_tile_was(self):
        import json
        old = json.loads(json.dumps([1638, 710, 1949, 1013]))
        meta, names = self.films("duas-menu")
        self.assertNotIn("kalima", meta["tiles"])
        for name in names:
            with self.subTest(name):
                most = 0
                import numpy as np
                from PIL import Image
                with Image.open(self.ROOT / "duas-menu" / name) as film:
                    for i in (0, 10, 20, 30):
                        film.seek(min(i, film.n_frames - 1))
                        a = np.asarray(film.convert("RGB")).astype(int)
                        part = a[old[1]:old[3], old[0]:old[2]]
                        most = max(most, int((abs(part - a[5, 5]).sum(axis=2) > 60).sum()))
                self.assertEqual(0, most, f"{name} still draws something where Kalima was")

    def test_the_knowledge_films_draw_a_tile_beside_wudu_in_every_language_and_theme(self):
        meta, names = self.films("knowledge-menu")
        self.assertIn("kalima", meta["tiles"])
        self.assertNotIn("spare1", meta["tiles"])
        self.assertEqual(["wudu", "kalima"], list(meta["tiles"])[:2])
        wudu, kalima = meta["tiles"]["wudu"], meta["tiles"]["kalima"]
        self.assertEqual(wudu[1], kalima[1], "Kalima is not level with Wu'du")
        self.assertGreater(kalima[0], wudu[2], "Kalima is not to the right of Wu'du")
        self.assertLess(kalima[0] - wudu[2], 40, "Kalima is not NEXT to Wu'du")
        for name in names:
            with self.subTest(name):
                inner = (kalima[0] + 30, kalima[1] + 30, kalima[2] - 30, kalima[3] - 30)
                self.assertGreater(self.ink_in(self.ROOT / "knowledge-menu" / name, inner), 800,
                                   f"{name} has no Kalima tile drawn")

    def test_the_other_knowledge_slots_are_still_empty(self):
        """spare2 to spare6 became the five topics in 2.83, spare7 and spare8 Umrah and Hajj in
        2.92, spare9 Friday in 2.94, spare10 Prophet Isa in 3.01 and spare11 and spare12 Nuh and
        Musa in 3.02, spare13 and spare14 Adam and Yusuf in 3.03; the rest of the sheet is still empty, and the next
        topic goes into spare15.

        3.34: Mosque Explorer went into spare13.

        3.35: Umrah Explorer and Hajj Explorer went into spare14 and spare15, so the next is spare16.

        3.26: Eid al-Fitr and Eid al-Adha went into spare11 and spare12."""
        meta, names = self.films("knowledge-menu")
        self.assertNotIn("spare2", meta["tiles"])
        self.assertNotIn("spare7", meta["tiles"])
        self.assertNotIn("spare8", meta["tiles"])
        self.assertNotIn("spare9", meta["tiles"])
        self.assertNotIn("spare10", meta["tiles"])   # 3.23: the angels
        self.assertNotIn("spare11", meta["tiles"])   # 3.26: Eid al-Fitr
        self.assertNotIn("spare12", meta["tiles"])   # 3.26: Eid al-Adha
        self.assertNotIn("spare13", meta["tiles"])   # 3.34: Mosque Explorer
        self.assertNotIn("spare14", meta["tiles"])   # 3.35: Umrah Explorer
        self.assertNotIn("spare15", meta["tiles"])   # 3.35: Hajj Explorer
        self.assertIn("spare16", meta["tiles"])   # 3.06: a freed prophet box
        for name in names:
            with self.subTest(name):
                box = meta["tiles"]["spare16"]
                inner = (box[0] + 30, box[1] + 30, box[2] - 30, box[3] - 30)
                self.assertEqual(0, self.ink_in(self.ROOT / "knowledge-menu" / name, inner))

    def test_the_colour_theme_captions_moved_with_the_tile(self):
        """The colour theme draws each tile's words as a separate white picture over the film.
        Left behind, the du'a menu would still say Kalima over an empty square."""
        import numpy as np
        from PIL import Image
        meta, _ = self.films("knowledge-menu")
        box = meta["tiles"]["kalima"]
        for lang in meta["films"]:
            with self.subTest(lang):
                with Image.open(self.ROOT / "knowledge-menu" / "words" / f"{lang}.png") as w:
                    know = np.asarray(w.convert("RGBA"))[box[1]:box[3], box[0]:box[2], 3]
                self.assertGreater(int((know > 0).sum()), 300, "no Kalima caption in Knowledge")
                with Image.open(self.ROOT / "duas-menu" / "words" / f"{lang}.png") as w:
                    old = np.asarray(w.convert("RGBA"))[710:1013, 1638:1949, 3]
                self.assertEqual(0, int((old > 0).sum()), "the du'a menu still carries the caption")

    def test_the_knowledge_menu_has_a_still_for_both_its_tiles(self):
        for name in ("wudu", "kalima"):
            self.assertTrue((self.ROOT / "knowledge-menu" / f"{name}.png").is_file(), name)


class RememberedScreensTest(unittest.TestCase):
    """The screens that worked are remembered, but a remembered name is dropped once it stops
    making sense: names can come back in a different order after a reboot."""

    def setUp(self):
        from salaah import main
        from salaah.settings import Settings
        self.main = main
        self.Settings = Settings
        self.big = ScreenPickingTest.Screen("HDMI-A-1", 1920, 1200)
        self.small = ScreenPickingTest.Screen("HDMI-A-2", 600, 1024)
        self.app = ScreenPickingTest.App(self.big, self.small)

    def test_a_name_given_this_run_beats_the_remembered_one(self):
        kept = self.Settings(main_output="HDMI-A-1", side_output="HDMI-A-2")
        self.assertEqual(("HDMI-A-2", ""), self.main.remembered(self.app, kept, "HDMI-A-2", ""))

    def test_a_remembered_name_is_used_when_it_still_fits(self):
        kept = self.Settings(main_output="HDMI-A-1", side_output="HDMI-A-2")
        self.assertEqual(("HDMI-A-1", "HDMI-A-2"), self.main.remembered(self.app, kept, "", ""))

    def test_a_remembered_main_screen_that_is_now_the_small_panel_is_dropped(self):
        kept = self.Settings(main_output="HDMI-A-2", side_output="HDMI-A-1")
        self.assertEqual(("", ""), self.main.remembered(self.app, kept, "", ""),
                         "both are stale, so the shapes decide instead")

    def test_a_remembered_screen_that_is_gone_is_dropped(self):
        kept = self.Settings(main_output="DSI-1", side_output="DSI-2")
        self.assertEqual(("", ""), self.main.remembered(self.app, kept, "", ""))

    def kept_settings(self, **fields):
        kept = self.Settings(**fields)
        kept.save = lambda *a, **k: None       # no writing to the real settings file in a test
        return kept

    def test_what_was_used_is_written_down(self):
        kept = self.kept_settings()
        self.main.remember(kept, self.big, self.small)
        self.assertEqual(("HDMI-A-1", "HDMI-A-2"), (kept.main_output, kept.side_output))

    def test_a_stale_pair_is_corrected_by_the_shapes_and_remembered(self):
        kept = self.kept_settings(main_output="HDMI-A-2", side_output="HDMI-A-1")
        names = self.main.remembered(self.app, kept, "", "")
        main, side = self.main.pick_screens(self.app, *names)
        self.main.remember(kept, main, side)
        self.assertEqual(("HDMI-A-1", "HDMI-A-2"), (kept.main_output, kept.side_output))


class DisplayRuleTest(unittest.TestCase):
    """salaah.quran.as_shown: what a verse looks like once the mat has taken the markers out.

    Every case here is written out as a literal expected string rather than worked out by a
    second copy of the rule. A test that recomputes the answer agrees with the code whenever
    both are wrong in the same way, which is the whole reason DuaContentTest.as_displayed
    exists as a deliberate reimplementation and this does not.
    """

    def shown(self, raw, number):
        from salaah.quran import as_shown
        return as_shown(raw, number)

    def test_a_marker_goes_and_takes_its_orphaned_space_with_it(self):
        """Abu Bakr Zakaria's Bengali puts the marker between the word and its punctuation, so
        removing the marker alone left a space floating before the danda in 2,833 of 6,236
        verses. 177 remain, and those are the publisher's own spacing, not a gap the mat made."""
        self.assertEqual("মালিক।", self.shown("মালিক [১]।", 4))
        self.assertEqual("বলুন, ‘তিনি", self.shown("বলুন [১] , ‘তিনি", 1))
        self.assertEqual("In the name of Allāh, the Entirely Merciful.",
                         self.shown("In the name of Allāh,[2] the Entirely Merciful.", 1))

    def test_a_space_inside_the_brackets_is_still_a_marker(self):
        """4:77 of the Bengali is written "[ ৩]". \\[\\d+\\] left that one standing while
        removing the other 6,235, which is the kind of miss that only shows up on one verse."""
        self.assertEqual("সালাত কায়েম কর এবং", self.shown("সালাত কায়েম কর [ ৩] এবং", 77))

    def test_the_translators_own_brackets_are_scripture_and_stay(self):
        """"[All] praise is [due] to Allah" is Saheeh International writing, not an annotation.
        Only a NUMBER in brackets is a marker."""
        self.assertEqual("[All] praise is [due] to Allah.",
                         self.shown("[All] praise is [due] to Allah.", 2))

    def test_french_spacing_is_left_exactly_alone(self):
        """THE CASE THAT STOPS THE OBVIOUS FIX. A plain "no space before punctuation" rule
        would have been shorter and would have quietly rewritten correct French typography --
        a space before ; : ! ? is how French is set -- to tidy up after a marker in another
        language. Nothing here had a marker, so nothing here may change."""
        for line in ("Dieu est-il le plus grand ?",
                     "Louange a Dieu ; Seigneur des mondes !",
                     "Il dit : en verite, je suis serviteur de Dieu."):
            self.assertEqual(line, self.shown(line, 3), "French spacing was altered")

    def test_a_leading_number_goes_only_when_it_is_this_verse(self):
        self.assertEqual("Coman de lo licito", self.shown("88, Coman de lo licito", 88))
        self.assertEqual("7 hombres salieron", self.shown("7 hombres salieron", 3))

    def test_the_rule_reads_unicode_digits(self):
        """Bengali numerals are decimal digits, so \\d matches them with nothing added. Asserted
        because it is the sort of thing that is true until somebody passes re.ASCII."""
        from salaah.quran import NOTE_MARK
        self.assertTrue(NOTE_MARK.search("[১]"), "a Bengali-numeral marker is not recognised")
        self.assertTrue(NOTE_MARK.search("[12]"))
        self.assertFalse(NOTE_MARK.search("[All]"))


class NewLanguagesTest(unittest.TestCase):
    """The languages whose salaah words were written here rather than taken from a publisher.

    It was three -- Spanish, Mandarin, Hindi -- and is now six, with Russian, Portuguese and
    Bengali added in 1.96. Portuguese is the one that is no longer wholly drafted: its five
    Qur'anic passages come from Helmi Nasr, the licensed edition already installed for the
    reading screen, and the same is now true of the Qur'anic passages in Spanish, Hindi and
    Mandarin. Only the du'as, the dhikr and Ayat al-Kursi are still written here.
    """

    WANTED = ("es", "zh", "hi", "ru", "pt", "bn")

    def setUp(self):
        from salaah.content import load
        self.content = load(ASSETS)

    def test_all_three_are_there_and_ship(self):
        for lang in self.WANTED:
            tr = self.content.translations.get(lang)
            self.assertIsNotNone(tr, f"{lang} is missing")
            self.assertFalse(tr.personal, f"{lang} should be a shipping file, not a personal one")
            self.assertTrue(tr.native_name, f"{lang} has no name in its own language")
            self.assertFalse(tr.rtl, f"{lang} runs left to right")

    def test_every_line_is_either_written_here_or_one_the_mat_may_carry(self):
        """THE RULE THIS CHECKS HAS CHANGED, and the old wording of it was already untrue.

        It used to read "nothing from a translation in copyright", and insisted every source
        said "written for this app". That was right when these languages were drafted and
        nothing on the mat was licensed from anybody. It stopped being right in 1.93, when the
        Qur'an translations arrived from QuranEnc's official export under the permission Harry
        was granted -- Saheeh International, García, Al-Omari, Nasr, Makin are all in
        copyright, all shipping in assets/content/quran since that release, and this test never
        noticed because it only ever looked in assets/content/translations.

        So it was not protecting the rule, it was protecting one folder from a rule the rest of
        the mat had already moved past. What actually matters is not whether a translator is in
        copyright but whether this mat is allowed to carry them, and the record of being
        allowed is the SOURCE.json sitting beside the installed Qur'an. A line may therefore
        come from one of two places and nowhere else:

            written for this app        a draft, still unreviewed, marked as such
            a translator named in that language's own quran/<lang>/SOURCE.json
                                        licensed, installed, and already on the mat

        Anything else -- a translation pasted in from somewhere, a name with no SOURCE.json
        behind it -- fails here, which is the thing the old test was really for.
        """
        import json
        for lang in self.WANTED:
            tr = self.content.translations[lang]
            licensed = ""
            beside = ASSETS / "content" / "quran" / lang / "SOURCE.json"
            if beside.is_file():
                licensed = json.loads(beside.read_text(encoding="utf-8")).get("translator", "")
            for key, where in sorted(tr.sources.items()):
                if "written for this app" in where:
                    continue
                self.assertTrue(licensed and licensed in where,
                                f"{lang} {key} came from {where!r}, which is neither written "
                                f"here nor the translation installed for {lang} "
                                f"({licensed or 'none installed'})")
            self.assertIn("DRAFT", tr.about.upper(),
                          f"{lang} does not say it still needs checking")

    def test_the_intention_reads_in_each_language(self):
        """Filled in from that language's own words for the prayer and the kind. Spanish keeps
        the Arabic names as they are normally written in Spanish, so what is checked is that the
        names come from the file rather than that they differ from the English."""
        for lang in self.WANTED:
            tr = self.content.translations[lang]
            said = tr.intend(4, "farz", "dhuhr")
            self.assertIn("4", said, lang)
            self.assertNotIn("{", said, f"{lang} left a gap unfilled: {said}")
            self.assertIn(tr.prayers["dhuhr"], said, f"{lang}: {said}")
            self.assertIn(tr.kinds["farz"], said, f"{lang}: {said}")

    def test_they_cover_every_recitation_the_app_shows(self):
        for lang in self.WANTED:
            tr = self.content.translations[lang]
            for step in self.content.steps.values():
                if step.recitation != "intention":
                    self.assertIn(step.recitation, tr.lines, f"{lang} is missing {step.recitation}")


class WrappingTest(unittest.TestCase):
    """Chinese is written without spaces between words, so the pieces a line may be broken
    between have to be worked out rather than assumed."""

    def pieces(self, text):
        from salaah.render import wrappable
        return wrappable(text)

    def test_a_language_with_spaces_breaks_between_words(self):
        got = self.pieces("En el nombre de Dios")
        self.assertEqual(["En", "el", "nombre", "de", "Dios"], [p for p, _ in got])
        self.assertEqual([False, True, True, True, True], [s for _, s in got])

    def test_chinese_breaks_between_characters_with_no_space_between_them(self):
        got = self.pieces("奉安拉之名")
        self.assertEqual(["奉", "安", "拉", "之", "名"], [p for p, _ in got])
        self.assertFalse(any(s for _, s in got), "no spaces belong between Chinese characters")

    def test_a_chinese_line_is_no_longer_one_unbreakable_lump(self):
        verse = "你所喜悦者的路，不是受谴怒者的路，也不是迷误者的路。"
        self.assertEqual(1, len(verse.split()), "it really does arrive as a single word")
        self.assertGreater(len(self.pieces(verse)), 20, "so it must be broken up to wrap at all")

    def test_arabic_keeps_a_space_between_every_word(self):
        """The fix for Chinese is where a bug in the Arabic spacing came from, so this is
        checked from the placed words rather than from the string."""
        from salaah.render import Fonts, lay_out_words
        Fonts.load(ASSETS)
        line = CONTENT.arabic["fatiha"][0]
        placed, _ = lay_out_words([line], 1600, Fonts.arabic("scheherazade"), 60, 700, True, 0.18)
        self.assertEqual(len(line.split()), len(placed))
        right_to_left = sorted(placed, key=lambda w: -w.x)
        gaps = [right_to_left[i].x - (right_to_left[i + 1].x + right_to_left[i + 1].width)
                for i in range(len(right_to_left) - 1)]
        self.assertTrue(gaps, "not enough words to have a gap")
        for gap in gaps:
            self.assertGreater(gap, 0, f"two Arabic words have run together: gaps {gaps}")

    def test_hindi_breaks_between_its_words(self):
        got = self.pieces("अल्लाह के नाम से")
        self.assertEqual(["अल्लाह", "के", "नाम", "से"], [p for p, _ in got])


class SleepSwitchTest(unittest.TestCase):
    """The switch on GPIO 17, which blanks the screens and brings them back.

    REPLACES PowerButtonTest, whose subject is gone. That class tested reading the Pi 5's power
    button out of /dev/input -- finding the device by name, telling a click from a force-off
    hold, the size of the kernel's input_event struct. None of it applies to a switch on a pin,
    and the mat runs on a Pi 4B now, which has no power button to read.

    gpiozero is not installed here and there is no GPIO on this machine, so a stand-in Button is
    handed in. That is not a weaker test than it looks: what this module does is create a button
    with the right pin and settings, hang a callback on it, and close it again, and a stand-in
    records all of that exactly. What it cannot check is whether GPIO 17 is the pin the switch is
    soldered to, and no test on any machine could.
    """

    class FakeButton:
        """Records what gpiozero was asked for, and lets a test fire a press."""

        def __init__(self, pin, pull_up=None, bounce_time=None, hold_time=None,
                     already_down=False):
            self.pin = pin
            self.pull_up = pull_up
            self.bounce_time = bounce_time
            self.hold_time = hold_time
            self.when_pressed = None
            self.when_held = None
            self.when_released = None
            self.closed = False
            #: gpiozero's own name for "the contact is closed right now". A switch held while
            #: the mat boots is closed before anything starts watching it.
            self.is_pressed = already_down

        def tap(self):
            """Pressed and let go before hold_time. gpiozero fires only the release."""
            if self.when_released is not None:
                self.when_released(self)

        def hold(self):
            """Held past hold_time and then let go, which is both events in that order."""
            if self.when_held is not None:
                self.when_held(self)
            if self.when_released is not None:
                self.when_released(self)

        def close(self):
            self.closed = True

    def made(self, refuse=(), down=()):
        """A switch wired to FakeButtons, with lists that taps and holds append to.

        [refuse] names pins the stand-in will not build, for testing a mat where one of the two
        is taken or missing. [down] names pins whose switch is ALREADY HELD when watching
        starts -- a child leaning on the button while the mat boots.
        """
        from salaah.power import SleepSwitch
        made = []
        presses = []
        holds = []

        def build(pin, pull_up=None, bounce_time=None, hold_time=None):
            if pin in refuse:
                raise OSError(f"GPIO {pin} is busy")
            button = self.FakeButton(pin, pull_up=pull_up, bounce_time=bounce_time,
                                     hold_time=hold_time, already_down=pin in down)
            made.append(button)
            return button

        switch = SleepSwitch(lambda: presses.append(1), lambda: holds.append(1), button=build)
        return switch, made, presses, holds

    def on(self, made, pin):
        """The stand-in built for one particular pin."""
        return next(b for b in made if b.pin == pin)

    def test_a_button_already_held_when_the_mat_starts_does_not_shut_it_down(self):
        """Asked for by the hardware workstream, 3 December 2026: "the app should also wait
        for release if BCM17 is LOW when its watcher starts."

        gpiozero's hold timer does not need a fresh edge -- a contact already closed when the
        Button is built can reach hold_time on its own. So a child leaning on the button while
        the mat boots gets a shutdown two seconds after the app starts, and from outside that
        is indistinguishable from a mat that will not start at all. Neither of us had tested
        it; both of us thought it likely enough to fix.

        The first release is swallowed because it ends a press nobody asked for. It costs one
        press in the rare case where somebody really was pressing as the app came up, which is
        the right way round: a lost press is an annoyance, a boot loop is a dead mat.
        """
        switch, made, presses, holds = self.made(down=(17,))
        switch.start()
        held = self.on(made, 17)
        held.hold()                        # the hold it was already most of the way through
        self.assertEqual([], holds, "a button held through startup asked to shut the mat down")
        self.assertEqual([], presses, "and it should not have counted as a tap either")
        held.tap()                         # and from here it is an ordinary button again
        self.assertEqual([1], presses, "the button never recovered after its first release")
        held.hold()
        self.assertEqual([1], holds, "a real hold after startup was swallowed too")

    def test_a_button_not_held_at_startup_works_from_its_very_first_press(self):
        """The other side, and the one that would catch a guard that swallows too much: the
        ordinary mat, where nobody is touching anything when the app starts."""
        switch, made, presses, holds = self.made()
        switch.start()
        self.on(made, 17).tap()
        self.assertEqual([1], presses, "the first press of an untouched button was swallowed")

    def test_each_pin_is_judged_on_its_own_at_startup(self):
        """Both pins are watched and the switch may be on either. One held does not silence
        the other."""
        switch, made, presses, holds = self.made(down=(3,))
        switch.start()
        self.on(made, 17).tap()
        self.assertEqual([1], presses, "a button held on GPIO 3 swallowed GPIO 17's press")
        self.on(made, 3).tap()
        self.assertEqual([1], presses, "GPIO 3's startup press was not swallowed")
        self.on(made, 3).tap()
        self.assertEqual([1, 1], presses, "GPIO 3 never recovered")

    def test_it_watches_both_pins_pulled_up_and_debounced(self):
        """The things that have to be right for the switch Harry wired: the pins, the pull
        direction, a debounce long enough for a mechanical contact, and a hold long enough that
        it cannot be reached by a brisk press.

        Written out rather than compared against the module's constants. A test that reads the
        constants it is checking agrees with whatever they say, and these numbers are the
        wiring: pulled up because the other leg goes to ground, so a press is a falling edge.

        TWO PINS. 17 is header pin 11, where the switch is now; 3 is header pin 5, the one pin
        the bootloader reads, so the same button can also start the mat from a halt. Both are
        watched so the wire can move without an update having to land in the same minute.
        """
        switch, made, _, _ = self.made()
        self.assertTrue(switch.start())
        self.assertEqual({3, 17}, {b.pin for b in made})
        for b in made:
            with self.subTest(f"GPIO {b.pin}"):
                self.assertIs(True, b.pull_up, "the switch shorts to ground, so it must pull up")
                self.assertEqual(0.08, b.bounce_time)
                self.assertEqual(2.0, b.hold_time)
        self.assertEqual("", switch.why)

    def test_a_tap_on_either_pin_reaches_the_app(self):
        switch, made, presses, _ = self.made()
        switch.start()
        self.on(made, 17).tap()
        self.on(made, 3).tap()
        self.assertEqual(2, len(presses), "a tap on one of the two pins did not arrive")

    def test_a_hold_asks_about_shutting_down_and_is_not_also_a_tap(self):
        """THE WHOLE POINT OF ACTING ON RELEASE. A hold has to reach the app as a hold and
        nothing else -- if it also counted as a press, holding the button would put the mat to
        sleep on its way to the shutdown question, and then ask about shutting down a screen it
        had just blacked out."""
        switch, made, presses, holds = self.made()
        switch.start()
        self.on(made, 3).hold()
        self.assertEqual(1, len(holds), "the hold never reached the app")
        self.assertEqual([], presses, "the hold counted as a press as well")

    def test_a_tap_after_a_hold_is_still_a_tap(self):
        """The held flag has to be cleared on release, or the button would work once and then
        be a hold for ever."""
        switch, made, presses, holds = self.made()
        switch.start()
        self.on(made, 3).hold()
        self.on(made, 3).tap()
        self.assertEqual([1], holds)
        self.assertEqual([1], presses, "the button stopped answering taps after one hold")

    def test_it_acts_on_the_release_and_not_on_the_press(self):
        """A REVERSAL OF A REVERSAL, so both are written down.

        The Pi 5 reader acted on release. 1.98 moved it to the press, because a switch on a
        GPIO pin has no force-off behind it and a button whose only job was to wake the screens
        should wake them the instant it is touched.

        That reason held exactly as long as the button did one thing. It now does two, and
        gpiozero fires when_pressed the moment the contact is made -- so a hold would be a
        press first and a hold afterwards. Telling them apart needs the release, and the cost
        is the time a finger spends on a button, which nobody can perceive.

        Checked as the absence of the old path as well as the presence of the new: nothing is
        hung on when_pressed, so there is no second route a hold could take.
        """
        switch, made, presses, _ = self.made()
        switch.start()
        for b in made:
            with self.subTest(f"GPIO {b.pin}"):
                self.assertIsNone(b.when_pressed, "something still acts on the press")
                self.assertIsNotNone(b.when_released)
                self.assertIsNotNone(b.when_held)

    def test_one_pin_being_taken_does_not_cost_the_other(self):
        """A mat where something else holds GPIO 3 still has its switch on 17, and says so.
        Before this the first failure was the only failure and the button went quiet."""
        switch, made, presses, _ = self.made(refuse=(3,))
        self.assertTrue(switch.start(), "one busy pin stopped the switch altogether")
        self.assertEqual([17], [b.pin for b in made])
        self.assertEqual((17,), switch.watching)
        self.assertIn("GPIO 3", switch.why, "it did not say which pin it could not have")
        self.on(made, 17).tap()
        self.assertEqual(1, len(presses))

    def test_both_pins_being_taken_is_a_failure(self):
        switch, _, _, _ = self.made(refuse=(3, 17))
        self.assertFalse(switch.start())
        self.assertIn("GPIO 3", switch.why)
        self.assertIn("GPIO 17", switch.why)

    def test_stopping_lets_the_pin_go(self):
        """The mat releases the pin when it shuts down, so a restart can take it again. Leaving
        it held is how the next start gets 'GPIO busy' and no switch at all."""
        switch, made, _, _ = self.made()
        switch.start()
        switch.stop()
        self.assertTrue(all(b.closed for b in made), "a pin was left held")
        self.assertEqual([], switch.buttons)
        self.assertEqual((), switch.watching)

    def test_stopping_twice_is_harmless(self):
        switch, _, _, _ = self.made()
        switch.start()
        switch.stop()
        switch.stop()

    def test_a_press_after_stopping_reaches_nothing(self):
        switch, made, presses, holds = self.made()
        switch.start()
        switch.stop()
        self.on(made, 3).tap()
        self.on(made, 17).hold()
        self.assertEqual([], presses, "a closed switch still called into the app")
        self.assertEqual([], holds, "a closed switch still offered to shut the mat down")

    def test_it_says_why_rather_than_failing_silently(self):
        """No GPIO is the normal case on everything except the mat -- this very test run, for
        one -- and the mat must still start and say the switch is quiet rather than refuse."""
        from salaah.power import SleepSwitch

        def refuse(pin, pull_up=None, bounce_time=None, hold_time=None):
            raise OSError("no GPIO on this machine")

        switch = SleepSwitch(lambda: None, button=refuse)
        self.assertFalse(switch.start())
        self.assertIn("17", switch.why)
        self.assertEqual([], switch.buttons)

    def test_a_missing_gpiozero_says_how_to_install_it(self):
        """The one failure a person can actually fix, so it says the command."""
        import builtins
        from salaah.power import SleepSwitch
        real = builtins.__import__

        def no_gpiozero(name, *rest):
            if name == "gpiozero":
                raise ImportError("no module named gpiozero")
            return real(name, *rest)

        with mock.patch.object(builtins, "__import__", no_gpiozero):
            switch = SleepSwitch(lambda: None)
            self.assertFalse(switch.start())
        self.assertIn("gpiozero", switch.why)
        self.assertIn("apt install", switch.why)

    def test_the_pi_five_power_button_reader_is_gone(self):
        """It was removed rather than left in beside the new one. Two ways to sleep the mat is
        two things to keep working, and the old one worked on no board the mat now runs on."""
        import salaah.power as power
        for name in ("PowerButton", "PressWatch", "power_device", "EVIOCGRAB", "KEY_POWER"):
            self.assertFalse(hasattr(power, name), f"salaah.power still carries {name}")


class FanTest(unittest.TestCase):
    """The case fan on GPIO 14: on with the app, off when the mat sleeps, on anyway if hot.

    What is being protected here is not the fan. It is that the fan can no more stop the mat
    than the light can, and that a mat which has gone to sleep partway through some work cannot
    quietly sit there throttling with the air switched off.
    """

    def fan(self, code=0, error="", raises=None, celsius=None):
        """A fan whose pinctrl is a recorder and whose thermometer is a file I can write."""
        from salaah.power import Fan
        calls = []

        def run(command, **kw):
            calls.append(list(command))
            if raises is not None:
                raise raises
            return SimpleNamespace(returncode=code, stdout="", stderr=error)

        where = Path(tempfile.mkdtemp()) / "temp"
        if celsius is not None:
            where.write_text(str(int(celsius * 1000)))
        made = Fan(run=run, thermometer=str(where))
        return made, calls, where

    @staticmethod
    def at(where, celsius):
        where.write_text(str(int(celsius * 1000)))

    @staticmethod
    def last(calls):
        return calls[-1][-1] if calls else None      # "dh" or "dl"

    def test_it_drives_gpio_14_which_is_the_pin_the_wiring_brief_reserved(self):
        from salaah import power
        self.assertEqual(14, power.FAN_PIN)
        self.assertEqual("header pin 8", power.HEADER[power.FAN_PIN])
        self.assertNotEqual(power.FAN_PIN, power.LED_PIN, "the fan and the light share a pin")
        self.assertNotIn(power.FAN_PIN, power.PINS, "the fan is on a pin the switch watches")

    def test_it_lets_go_of_the_pin_exactly_as_the_light_does(self):
        """`pinctrl set` drives and releases. THE WHOLE REASON the fan is not gpiozero and not
        dtoverlay=gpio-fan: either of those HOLDS GPIO 14, and a pin two things own is the
        GPIO 17 story in Harry's brief -- the LED went dark while the service read as healthy.
        """
        made, _, _ = self.fan()
        self.assertEqual(["/usr/bin/pinctrl", "set", "14", "op", "dh"], made.argv(True))
        self.assertEqual(["/usr/bin/pinctrl", "set", "14", "op", "dl"], made.argv(False))

    def test_it_says_fan_and_not_status_light_when_it_cannot_run(self):
        """A fan that reports itself as the light sends somebody to the wrong end of the mat."""
        made, _, _ = self.fan(raises=FileNotFoundError())
        made.set(True)
        self.assertIn("fan", made.why)
        self.assertNotIn("status light", made.why)

    def test_it_follows_the_app_awake_and_asleep(self):
        made, calls, where = self.fan(celsius=40)
        made.set(True)
        self.assertEqual("dh", self.last(calls), "the mat woke and the fan did not start")
        made.set(False)
        self.assertEqual("dl", self.last(calls), "the mat slept and the fan kept running")

    def test_a_sleeping_mat_that_gets_hot_turns_the_fan_back_on(self):
        """The reason the backstop exists. Sleep is on a timer, so the mat can go to sleep
        partway through fetching an update -- the app stops asking for air and the SoC does
        not stop needing it."""
        made, calls, where = self.fan(celsius=40)
        made.set(True)
        made.set(False)
        self.assertEqual("dl", self.last(calls))
        self.at(where, 65)
        made.check()
        self.assertEqual("dh", self.last(calls), "the mat is asleep at 65C with no air")
        self.assertTrue(made.because_it_is_hot)

    def test_the_thermometer_may_not_overrule_a_start(self):
        """It can hold the fan ON past a stop. Nothing is served by it refusing air."""
        made, calls, where = self.fan(celsius=20)
        made.set(True)
        self.assertEqual("dh", self.last(calls))

    def test_it_does_not_chatter_around_one_number(self):
        """ON at 60 and OFF at 55, not both at 60. A single threshold makes a fan hunt across
        it, which is the most irritating noise a fan can make and the hardest wear on it."""
        made, calls, where = self.fan(celsius=40)
        made.set(False)
        self.at(where, 65)
        made.check()
        self.assertEqual("dh", self.last(calls))
        calls.clear()
        self.at(where, 57)                 # between the two thresholds
        made.check()
        self.assertEqual([], calls, "57C made it change its mind; that is not hysteresis")
        self.at(where, 54)
        made.check()
        self.assertEqual("dl", self.last(calls), "it stayed on below the lower threshold")

    def test_it_spends_nothing_saying_what_the_pin_already_says(self):
        """This runs every fifteen seconds for as long as the mat is powered. A subprocess
        every fifteen seconds to repeat itself is a cost with no buyer."""
        made, calls, where = self.fan(celsius=40)
        made.set(False)
        calls.clear()
        for _ in range(20):
            made.check()
        self.assertEqual([], calls, f"{len(calls)} pinctrl calls with nothing changing")

    def test_with_no_thermometer_it_asks_for_air(self):
        """REVERSED AT 2.65, and the argument it reverses was a real one, so both sides are
        written down here rather than one of them quietly disappearing.

        It used to assert the opposite -- an unreadable thermometer meant no opinion, and the
        fan went where the app asked. The reasoning was: a hot Pi protects itself by slowing
        down, so this backstop is about staying out of throttling rather than out of harm, and
        failing the other way would pin a fan on all night in a child's bedroom because a file
        would not read. That cost is real and it has not gone away.

        What changed is the weighing, at the hardware workstream's recommendation and Harry's
        decision on 2 December 2026: a sensor that cannot be read is not evidence that the mat
        is cool. The two wrong answers are not equally bad -- a fan running when it need not
        costs noise, and a fan stopped when it was needed costs throttling -- and an unreadable
        thermal zone on a working Pi is itself a fault, which ought to be noisy rather than
        silent. It now also says so in the log, at most once every ten minutes.
        """
        made, calls, where = self.fan(celsius=40)
        made.set(True)
        where.unlink()
        made.set(False)
        self.assertEqual("dh", self.last(calls),
                         "an unreadable thermometer let the fan stop")
        self.assertTrue(made.blind, "it did not notice the thermometer had gone")

    def test_it_says_the_thermometer_has_gone_without_saying_it_forever(self):
        """The check runs every fifteen seconds for as long as the mat is powered. A broken
        sensor saying so four times a minute would bury everything else in the log, which is
        the same fault as saying nothing in a different costume."""
        made, calls, where = self.fan(celsius=40)
        where.unlink()
        said = []
        made.grumble = lambda what: said.append(what)
        for _ in range(40):
            made.check()
        self.assertEqual(40, len(said), "the complaint is not reaching the rate limiter")

        fresh, _calls, gone = self.fan(celsius=40)
        gone.unlink()
        lines = []
        import builtins
        was = builtins.print
        builtins.print = lambda *a, **k: lines.append(" ".join(str(x) for x in a))
        try:
            for _ in range(40):
                fresh.check()
        finally:
            builtins.print = was
        self.assertEqual(1, len(lines),
                         f"{len(lines)} log lines from 40 checks of a dead thermometer")
        self.assertIn("thermometer", lines[0])
        self.assertTrue(made.because_it_is_hot,
                        "the backstop is not asking for air with no reading")
        self.assertIsNone(made.degrees(),
                          "a missing file should read as no temperature, not as a number")

    def test_a_broken_thermometer_does_not_raise(self):
        """Whatever is in that file, this runs on the path between the button and sleep."""
        made, calls, where = self.fan(celsius=40)
        for rubbish in ("", "   ", "not a number", "\x00\x01"):
            with self.subTest(rubbish):
                where.write_text(rubbish)
                self.assertIsNone(made.degrees())
                made.check()

    def test_nothing_it_does_can_stop_the_mat(self):
        """Every way pinctrl can fail, on every call the sleep path makes."""
        from salaah.power import Fan
        for breakage in (dict(code=1, error="refused"),
                         dict(raises=FileNotFoundError()),
                         dict(raises=OSError("no")),
                         dict(raises=RuntimeError("nobody predicted this"))):
            with self.subTest(breakage):
                made, _, _ = self.fan(celsius=40, **breakage)
                self.assertFalse(made.start())
                made.set(True)
                made.set(False)
                made.check()
                self.assertTrue(made.why, "it failed and said nothing about why")


class StatusLedTest(unittest.TestCase):
    """The light on the front: GPIO 27, driven with pinctrl, never able to stop the mat.

    It exists because a dark mat with a dark light looks exactly like a mat that is switched
    off, which has twice ended in the plug being pulled on Harry's. So the thing being protected
    here is not the light -- it is that the light can never be the reason the mat does not sleep,
    wake or halt.
    """

    def runner(self, code=0, error="", raises=None):
        calls = []

        def run(command, **kw):
            calls.append((list(command), kw.get("timeout")))
            if raises is not None:
                raise raises
            return SimpleNamespace(returncode=code, stdout="", stderr=error)
        return run, calls

    def test_it_drives_gpio_27_and_not_a_pin_something_else_owns(self):
        """GPIO 17 was where Harry put it first, and the sleep switch's Button took the pin as
        an input and put the light out. 3 is the bootloader's wake pin and 14 is the fan's."""
        from salaah import power
        self.assertEqual(27, power.LED_PIN)
        self.assertNotIn(power.LED_PIN, power.PINS, "the light is on a pin the switch watches")
        self.assertNotIn(power.LED_PIN, (3, 17, 14))
        self.assertEqual("header pin 13", power.HEADER[power.LED_PIN])

    def test_the_command_is_exactly_what_the_boot_service_uses(self):
        """Written out rather than built, because the service in /etc/systemd/system drives the
        same pin with the same words and the two must not drift apart."""
        from salaah.power import StatusLed
        led = StatusLed()
        self.assertEqual(["/usr/bin/pinctrl", "set", "27", "op", "dh"], led.argv(True))
        self.assertEqual(["/usr/bin/pinctrl", "set", "27", "op", "dl"], led.argv(False))

    def test_on_and_off_run_that_command(self):
        from salaah.power import StatusLed
        run, calls = self.runner()
        led = StatusLed(run=run)
        self.assertTrue(led.on())
        self.assertTrue(led.off())
        self.assertEqual([["/usr/bin/pinctrl", "set", "27", "op", "dh"],
                          ["/usr/bin/pinctrl", "set", "27", "op", "dl"]],
                         [c for c, _ in calls])

    def test_it_never_waits_long_enough_to_hold_up_a_sleep(self):
        """The call sits between the button and the screens going dark, so the timeout is the
        longest the mat may pause for a light rather than a guess at how long pinctrl takes."""
        from salaah.power import StatusLed
        run, calls = self.runner()
        led = StatusLed(run=run)
        led.on()
        self.assertLessEqual(calls[0][1], 1.0, f"it would wait {calls[0][1]}s for a light")
        self.assertGreater(calls[0][1], 0)

    # Nothing here may ever raise

    def test_a_missing_pinctrl_is_reported_not_raised(self):
        from salaah.power import StatusLed
        run, _ = self.runner(raises=FileNotFoundError("/usr/bin/pinctrl"))
        led = StatusLed(run=run)
        self.assertFalse(led.on())
        self.assertIn("not installed", led.why)

    def test_a_refusal_is_reported_not_raised(self):
        """What a mat where pinctrl needs root looks like."""
        from salaah.power import StatusLed
        run, _ = self.runner(code=1, error="Permission denied")
        led = StatusLed(run=run)
        self.assertFalse(led.off())
        self.assertIn("Permission denied", led.why)

    def test_a_hang_is_reported_not_raised(self):
        from salaah.power import StatusLed
        import subprocess as sp
        run, _ = self.runner(raises=sp.TimeoutExpired("pinctrl", 1.0))
        led = StatusLed(run=run)
        self.assertFalse(led.on())
        self.assertIn("failed", led.why)

    def test_even_a_fault_nobody_thought_of_is_reported_not_raised(self):
        """The broadest clause in power.py, and deliberate. The worst case on one side is a
        light that does not come on; on the other, a mat that will not shut down because of a
        light. This is the test that says which way that trade was made."""
        from salaah.power import StatusLed
        run, _ = self.runner(raises=ValueError("something nobody predicted"))
        led = StatusLed(run=run)
        self.assertFalse(led.on())
        self.assertFalse(led.off())
        self.assertIn("something nobody predicted", led.why)

    # Finding a way to drive the pin at all

    def test_start_falls_back_to_sudo_when_the_plain_command_is_refused(self):
        """`pinctrl set` may need root depending on how a mat is set up. A light that never
        lights with nothing in the log is a morning lost to a wiring fault that is not one."""
        from salaah.power import StatusLed
        calls = []

        def run(command, **kw):
            calls.append(list(command))
            needs_root = command[0] != "sudo"
            return SimpleNamespace(returncode=1 if needs_root else 0,
                                   stdout="", stderr="Permission denied" if needs_root else "")
        led = StatusLed(run=run)
        self.assertTrue(led.start())
        self.assertEqual(["sudo", "-n", "/usr/bin/pinctrl"], list(led.prefix))
        # AND IT REMEMBERS, so the sleep path pays for one command rather than two.
        calls.clear()
        led.off()
        self.assertEqual([["sudo", "-n", "/usr/bin/pinctrl", "set", "27", "op", "dl"]], calls)

    def test_start_uses_the_plain_command_when_that_works(self):
        from salaah.power import StatusLed
        run, calls = self.runner()
        led = StatusLed(run=run)
        self.assertTrue(led.start())
        self.assertEqual(["/usr/bin/pinctrl"], list(led.prefix))
        self.assertEqual(1, len(calls), "it asked sudo as well when it did not need to")

    def test_the_sudo_it_tries_cannot_sit_waiting_for_a_password(self):
        """-n, because a sudo that prompts would hang start-up on a mat with no keyboard."""
        from salaah.power import StatusLed
        run, calls = self.runner(code=1, error="Permission denied")
        led = StatusLed(run=run)
        led.start()
        tried = [c for c, _ in calls if c[0] == "sudo"]
        self.assertTrue(tried, "it never tried sudo at all")
        self.assertIn("-n", tried[0])

    def test_start_failing_both_ways_is_reported_not_raised(self):
        from salaah.power import StatusLed
        run, _ = self.runner(raises=FileNotFoundError("/usr/bin/pinctrl"))
        led = StatusLed(run=run)
        self.assertFalse(led.start())
        self.assertIn("not installed", led.why)


class OutputsTest(unittest.TestCase):
    """Switching the screens off at the panel, not painting them black."""

    def runner(self, code=0, error=""):
        calls = []

        def run(command, **kw):
            calls.append(command)
            return SimpleNamespace(returncode=code, stdout="", stderr=error)
        return run, calls

    def test_off_and_on_reach_every_output(self):
        from salaah.power import Outputs
        run, calls = self.runner()
        outputs = Outputs(run=run)
        self.assertTrue(outputs.set(False))
        self.assertTrue(outputs.set(True))
        self.assertEqual([["wlopm", "--off", "*"], ["wlopm", "--on", "*"]], calls)

    def test_a_missing_wlopm_is_reported_not_raised(self):
        """The mat should still sleep on a machine without it; it just won't save the power."""
        from salaah.power import Outputs

        def run(command, **kw):
            raise FileNotFoundError(command[0])
        outputs = Outputs(run=run)
        self.assertFalse(outputs.set(False))
        self.assertIn("not installed", outputs.why)

    def test_a_refusal_is_reported(self):
        from salaah.power import Outputs
        run, _ = self.runner(code=1, error="no outputs")
        outputs = Outputs(run=run)
        self.assertFalse(outputs.set(False))
        self.assertIn("no outputs", outputs.why)

    # Which outputs wlopm actually has power over

    def saying(self, said, code=0):
        """A wlopm that prints [said] when asked with no arguments."""
        calls = []

        def run(command, **kw):
            calls.append(command)
            return SimpleNamespace(returncode=code, stdout=said, stderr="")
        return run, calls

    def test_the_listing_is_read_into_names_and_states(self):
        from salaah.power import Outputs
        run, calls = self.saying("HDMI-A-1 on\nHDMI-A-2 off\n")
        self.assertEqual({"HDMI-A-1": True, "HDMI-A-2": False}, Outputs(run=run).listing())
        self.assertEqual([["wlopm"]], calls, "the listing asked wlopm something other than itself")

    def test_an_output_wlopm_cannot_see_is_named(self):
        """HARRY'S MAT, EXACTLY. After a sleep the main display came back disabled rather than
        blanked, and from then on wlopm listed HDMI-A-2 alone -- a disabled output drops out of
        its list. The mat went on blanking a screen it had no way of switching back on."""
        from salaah.power import Outputs
        run, _ = self.saying("HDMI-A-2 on\n")
        outputs = Outputs(run=run)
        self.assertEqual(["HDMI-A-1"],
                         outputs.cannot_bring_back(("HDMI-A-1", "HDMI-A-2")))

    def test_a_healthy_mat_reports_nothing_stuck(self):
        """The half that must do nothing: both screens listed, so sleeping is safe and the
        power saving this is all for still happens."""
        from salaah.power import Outputs
        run, _ = self.saying("HDMI-A-1 on\nHDMI-A-2 on\n")
        self.assertEqual([], Outputs(run=run).cannot_bring_back(("HDMI-A-1", "HDMI-A-2")))

    def test_no_wlopm_at_all_reports_nothing_stuck(self):
        """Deliberate, not an oversight. Without wlopm, set() fails by itself and nothing is
        ever blanked -- so there is nothing to warn about, and warning would be a lie."""
        from salaah.power import Outputs

        def run(command, **kw):
            raise FileNotFoundError(command[0])
        self.assertEqual([], Outputs(run=run).cannot_bring_back(("HDMI-A-1",)))


class LayoutTest(unittest.TestCase):
    """Switching a DISABLED output back on, which powering it cannot do.

    2.01's display-setup.sh set a mode on each output and never said --on. On a disabled output
    that reconfigures something that is still off: run against Harry's dark mat it recovered
    nothing, cleared the 7in panel's held image, and the mat had to be power-cycled. So the one
    thing these tests must hold is that --on is in the command.
    """

    def runner(self, code=0, error=""):
        calls = []

        def run(command, **kw):
            calls.append(command)
            return SimpleNamespace(returncode=code, stdout="", stderr=error)
        return run, calls

    def test_each_output_is_switched_on_by_name(self):
        from salaah.power import Layout
        run, calls = self.runner()
        self.assertTrue(Layout(run=run).switch_on(("HDMI-A-1", "HDMI-A-2")))
        self.assertEqual([["wlr-randr", "--output", "HDMI-A-1", "--on",
                           "--output", "HDMI-A-2", "--on"]], calls)

    def test_it_says_on_and_sets_no_mode(self):
        """Both halves of the lesson in one test: --on must be there, and a mode must not --
        the mode, transform and position are one mat's desk and belong in that mat's own
        display-setup.sh, not in an app overruling a layout somebody chose."""
        from salaah.power import Layout
        run, calls = self.runner()
        Layout(run=run).switch_on(("HDMI-A-1",))
        self.assertIn("--on", calls[0])
        for guessed in ("--mode", "--transform", "--pos", "--preferred", "--off"):
            self.assertNotIn(guessed, calls[0], f"the app guessed {guessed} at the layout")

    def test_nothing_to_do_asks_nothing(self):
        from salaah.power import Layout
        run, calls = self.runner()
        self.assertTrue(Layout(run=run).switch_on(()))
        self.assertTrue(Layout(run=run).switch_on(("",)))
        self.assertEqual([], calls, "wlr-randr was run with no outputs to switch on")

    def test_a_missing_wlr_randr_is_reported_not_raised(self):
        from salaah.power import Layout

        def run(command, **kw):
            raise FileNotFoundError(command[0])
        layout = Layout(run=run)
        self.assertFalse(layout.switch_on(("HDMI-A-1",)))
        self.assertIn("not installed", layout.why)

    def test_a_refusal_is_reported(self):
        from salaah.power import Layout
        run, _ = self.runner(code=1, error="unknown output")
        layout = Layout(run=run)
        self.assertFalse(layout.switch_on(("HDMI-A-9",)))
        self.assertIn("unknown output", layout.why)


class PowerDrawTest(unittest.TestCase):
    """The tool that measures what the mat costs to run."""

    SAMPLE = """        3V7_WL_SW_A current(0)=0.01123625A
        3V7_WL_SW_V volt(1)=3.69531250V
        VDD_CORE_A current(16)=2.50000000A
        VDD_CORE_V volt(17)=0.72070312V
        EXT5V_V volt(24)=5.10937500V
        BATT_V volt(25)=0.00000000V
"""

    def tool(self):
        import importlib.util
        path = Path(__file__).resolve().parent.parent / "tools" / "power_draw.py"
        spec = importlib.util.spec_from_file_location("power_draw", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def test_every_rail_is_counted_and_the_input_voltage_is_kept_apart(self):
        tool = self.tool()
        watts, supply = tool.parse(self.SAMPLE)
        rails = 0.01123625 * 3.69531250 + 2.5 * 0.72070312
        self.assertAlmostEqual(rails * tool.SCALE + tool.OFFSET, watts, places=6)
        self.assertAlmostEqual(5.109375, supply, places=6,
                               msg="the supply is what sags on a battery; it is not a rail")

    def test_nothing_to_read_gives_zero_rather_than_a_wrong_number(self):
        tool = self.tool()
        self.assertEqual((0.0, 0.0), tool.parse("vcgencmd: command not found"))


class UpdateSaysWhichStageItIsOnTest(unittest.TestCase):
    """2.54: install() announces each stage BEFORE doing it, not after.

    The caller paints on this thread, so a stage announced once its own work has finished is
    a message nobody is ever shown. Written as its own test because the screen's tests stub
    install() out entirely and therefore cannot see this ordering at all -- which I found by
    reversing the order and watching them stay green.
    """

    def test_each_stage_is_named_before_the_work_it_describes(self):
        import types
        from pathlib import Path
        from salaah import update as updater

        happened = []
        release = SimpleNamespace(version="9.99", url="http://example/x.zip",
                                        sha256="0" * 64, notes="")

        def fetch(url, into=None, most=None, opener=None, missing="", **rest):
            happened.append("fetched")
            return Path(into) if into else Path("x.zip")

        class Pretend:
            # SIGNATURES WIDENED AT 2.63: tick is (done, whole) and stage is
            # (name, release, whole), so the one hourglass can show a true fraction
            # of each part of the job instead of wandering. A stub left on the old
            # shape does not fail loudly -- update.py catches whatever a watcher
            # throws and quietly stops calling it -- so it comes out as zero reports.
            def __init__(self, root, tick=None, stage=None): pass
            def unpack(self, zip_path, release):
                happened.append("unpacked")
                return Path("staged")
            def swap(self, staged, release, running):
                happened.append("swapped")

        was_fetch, was_installer = updater.fetch, updater.Installer
        updater.fetch, updater.Installer = fetch, Pretend
        try:
            updater.install(release, Path("/nowhere"),
                            stage=lambda name, rel, whole=0: happened.append(f"said {name}"))
        finally:
            updater.fetch, updater.Installer = was_fetch, was_installer

        self.assertEqual(happened,
                         ["said downloading", "fetched", "said installing",
                          "unpacked", "swapped"],
                         "the stages are not announced before the work they describe")

    def test_an_update_with_nobody_listening_still_installs(self):
        """stage is optional: the Pi's own scripted update passes no screen to talk to."""
        import types
        from pathlib import Path
        from salaah import update as updater

        done = []
        release = SimpleNamespace(version="9.99", url="http://example/x.zip",
                                        sha256="0" * 64, notes="")

        class Pretend:
            def __init__(self, root, tick=None, stage=None): pass
            def unpack(self, zip_path, release): return Path("staged")
            def swap(self, staged, release, running): done.append("swapped")

        was_fetch, was_installer = updater.fetch, updater.Installer
        updater.fetch = lambda url, into=None, **rest: Path(into) if into else Path("x.zip")
        updater.Installer = Pretend
        try:
            updater.install(release, Path("/nowhere"))
        finally:
            updater.fetch, updater.Installer = was_fetch, was_installer
        self.assertEqual(done, ["swapped"])


class UpdateTest(unittest.TestCase):
    """Updating over the internet: the only part of the app that fetches code and runs it, and
    so the only part that can brick the mat or be turned against it."""

    @staticmethod
    def keypair():
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        from cryptography.hazmat.primitives import serialization
        import base64
        private = Ed25519PrivateKey.generate()
        public = base64.b64encode(private.public_key().public_bytes(
            encoding=serialization.Encoding.Raw,
            format=serialization.PublicFormat.Raw)).decode()
        return private, public

    def manifest(self, private, **changes):
        import base64
        import json
        body = {"version": "9.9", "url": "http://example/x.zip", "sha256": "0" * 64,
                "bytes": 10, "notes": ""}
        body.update(changes)
        payload = json.dumps(body, sort_keys=True, separators=(",", ":")).encode()
        return json.dumps({"release": body,
                           "signature": base64.b64encode(private.sign(payload)).decode()}).encode()

    def test_versions_are_compared_as_numbers_not_as_text(self):
        """The whole reason the version stopped being the string "1"."""
        from salaah.update import newer
        self.assertTrue(newer("1.12", "1.9"), "1.12 must count as newer than 1.9")
        self.assertFalse(newer("1.9", "1.12"))
        self.assertFalse(newer("1.12", "1.12"), "the same version is not an update")
        self.assertTrue(newer("2.0", "1.99"))

    def test_a_properly_signed_manifest_is_accepted(self):
        from salaah.update import read_manifest
        private, public = self.keypair()
        release = read_manifest(self.manifest(private), public)
        self.assertEqual("9.9", release.version)

    def test_a_release_signed_by_anyone_else_is_refused(self):
        """The point of the whole exercise. HTTPS says the file came from the right website; it
        says nothing about whether it is the file its author meant to publish."""
        from salaah.update import read_manifest, Refused
        private, _ = self.keypair()
        _, someone_else = self.keypair()
        with self.assertRaises(Refused):
            read_manifest(self.manifest(private), someone_else)

    def test_changing_the_manifest_after_signing_is_refused(self):
        """Where the download comes from, and which version it claims to be, are both covered
        by the signature -- so neither can be swapped at the host."""
        import json
        from salaah.update import read_manifest, Refused
        private, public = self.keypair()
        for field, value in (("url", "http://evil.example/payload.zip"), ("version", "99.0"),
                             ("sha256", "f" * 64)):
            raw = json.loads(self.manifest(private))
            raw["release"][field] = value
            with self.assertRaises(Refused, msg=f"{field} could be changed after signing"):
                read_manifest(json.dumps(raw).encode(), public)

    def test_rubbish_in_place_of_a_manifest_is_refused(self):
        from salaah.update import read_manifest, Refused
        _, public = self.keypair()
        for rubbish in (b"<html>404 not found</html>", b"", b"{}", b'{"release": {}}'):
            with self.assertRaises(Refused):
                read_manifest(rubbish, public)

    def test_no_release_published_yet_is_said_in_words(self):
        """Before the first release exists the address is simply empty, and that is not a
        malfunction. "HTTP Error 404: Not Found" on a prayer mat tells nobody anything."""
        import urllib.error
        from salaah.update import fetch, Refused

        def missing(url, timeout=None):
            raise urllib.error.HTTPError(url, 404, "Not Found", {}, None)

        with self.assertRaises(Refused) as caught:
            fetch("http://example/latest.json", opener=missing)
        self.assertIn("nothing has been published", str(caught.exception))
        self.assertNotIn("404", str(caught.exception))

    def test_a_release_may_be_larger_than_256_mib_but_a_manifest_may_not_be_larger_than_1(self):
        """2.92. The release is the whole app and it reached 296 MB, which the cap of 256 MiB
        that mats up to 2.91 carry would refuse. The download's cap is the default of fetch(),
        what a mat really runs, so that is what is read; the manifest, which is held in memory,
        has its own."""
        import inspect
        import io
        from salaah import update
        from salaah.update import Refused, check, fetch
        gib = 1024 * 1024
        self.assertGreaterEqual(inspect.signature(fetch).parameters["most"].default, 300 * gib,
                                "a 296 MB release is over the cap")
        self.assertGreaterEqual(update.MOST, 512 * gib)
        self.assertLessEqual(update.MANIFEST_MOST, 2 * gib)
        _, public = self.keypair()
        with self.assertRaises(Refused) as caught:
            check("http://example/latest.json", key=public,
                  opener=lambda url, timeout=None: io.BytesIO(b"x" * (3 * gib)))
        self.assertIn("far larger", str(caught.exception),
                      "the manifest was read at the release's cap")

    def test_a_dropped_connection_is_tried_again_rather_than_shown_to_anyone(self):
        """Home wifi resets connections. That is not a fault worth putting on a prayer mat."""
        import io
        from salaah.update import fetch

        tried = []

        def flaky(url, timeout=None):
            tried.append(url)
            if len(tried) < 3:
                raise ConnectionResetError(104, "Connection reset by peer")
            return io.BytesIO(b"the release")

        with mock.patch("salaah.update.PAUSE", 0):
            self.assertEqual(b"the release", fetch("http://example/x.zip", opener=flaky))
        self.assertEqual(3, len(tried), "a dropped connection should be retried")

    def test_giving_up_reports_the_last_thing_that_went_wrong(self):
        from salaah.update import fetch, Refused

        def dead(url, timeout=None):
            raise ConnectionResetError(104, "Connection reset by peer")

        with mock.patch("salaah.update.PAUSE", 0):
            with self.assertRaises(Refused) as caught:
                fetch("http://example/x.zip", opener=dead)
        self.assertIn("Connection reset", str(caught.exception))

    def test_the_two_kinds_of_missing_are_told_apart(self):
        """A manifest that is not there means nothing has been published. A zip that is not
        there means a release exists and its file is not where it says. Those have different
        fixes, and calling them the same thing sent us looking in the wrong place."""
        import urllib.error
        from salaah.update import Refused, check, install, Release

        def missing(url, timeout=None):
            raise urllib.error.HTTPError(url, 404, "Not Found", {}, None)

        with self.assertRaises(Refused) as no_manifest:
            check("http://example/latest.json", opener=missing)
        self.assertIn("nothing has been published", str(no_manifest.exception))

        import tempfile
        from pathlib import Path as P
        with mock.patch("salaah.update.PAUSE", 0):
            with self.assertRaises(Refused) as no_zip:
                install(Release(version="9.9", url="http://example/x.zip", sha256="0" * 64),
                        P(tempfile.mkdtemp()), opener=missing)
        self.assertIn("its file is not there", str(no_zip.exception))
        self.assertNotEqual(str(no_manifest.exception), str(no_zip.exception),
                            "the two must not read the same")

    def test_a_missing_file_is_not_retried(self):
        """Asking three times for something that is not there wastes a minute of someone's
        evening to arrive at the same answer."""
        import urllib.error
        from salaah.update import fetch, Refused

        tried = []

        def missing(url, timeout=None):
            tried.append(url)
            raise urllib.error.HTTPError(url, 404, "Not Found", {}, None)

        with mock.patch("salaah.update.PAUSE", 0):
            with self.assertRaises(Refused):
                fetch("http://example/x.zip", opener=missing)
        self.assertEqual(1, len(tried), "a 404 will say the same thing every time")

    def test_we_do_not_knock_on_the_door_as_python_urllib(self):
        """Python's default User-Agent is what a good many content networks hang up on, and a
        hung-up connection is exactly the reset we were seeing."""
        from salaah.update import headers
        from salaah import __version__
        said = headers()["User-Agent"]
        self.assertNotIn("Python-urllib", said)
        self.assertIn("Salaah", said)
        self.assertIn(__version__, said)

    def test_other_network_failures_still_say_what_went_wrong(self):
        """A 404 is the ordinary case. Everything else keeps its detail, because a mat that
        says nothing useful is a mat nobody can fix."""
        import urllib.error
        from salaah.update import fetch, Refused

        def broken(url, timeout=None):
            raise urllib.error.HTTPError(url, 500, "Server Error", {}, None)

        with mock.patch("salaah.update.PAUSE", 0):
            with self.assertRaises(Refused) as caught:
                fetch("http://example/latest.json", opener=broken)
        self.assertIn("500", str(caught.exception))

    def fake_pi(self, behaviour: str) -> Path:
        """A throwaway folder holding the real run.sh and a stand-in for python.

        The guard is plain shell precisely so that it still works when the installed version
        does not, which means no amount of Python testing covers it. The only way to know what
        it does is to run it -- with bash, and with an executable bit, neither of which a
        Windows machine has. Every test in this class that reaches the guard comes through
        here, so the skip is said once, here.
        """
        if not ON_LINUX:
            self.skipTest("the guard is plain shell with an executable bit; " + NOT_LINUX)
        import os
        import shutil
        import tempfile
        root = Path(tempfile.mkdtemp(prefix="salaah-guard-"))
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        shutil.copy(Path(__file__).resolve().parent.parent / "run.sh", root / "run.sh")
        stand_in = root / ".venv" / "bin"
        stand_in.mkdir(parents=True)
        # run.sh uses python for two quite different things: reading the state file with -c,
        # which must really work, and starting the app, which is what we are pretending about.
        (stand_in / "python").write_text(
            '#!/bin/bash\n'
            'if [ "$1" = "-c" ]; then exec python3 "$@"; fi\n'
            'echo started >> starts\n'
            + behaviour)
        os.chmod(stand_in / "python", 0o755)
        return root

    @staticmethod
    def guard(root: Path):
        import subprocess
        return subprocess.run(["bash", str(root / "run.sh")], capture_output=True, timeout=60)

    @staticmethod
    def starts(root: Path) -> int:
        note = root / "starts"
        return len(note.read_text().split()) if note.exists() else 0

    def crashing_pi(self, behaviour: str):
        """A fake Pi plus the environment that makes the crash rules testable in seconds.

        SALAAH_CRASH_SETTLED is three seconds here rather than twenty, so "it had been running"
        can be demonstrated without the suite sitting through twenty seconds a run.
        """
        import os
        import subprocess
        root = self.fake_pi(behaviour)

        def run():
            env = dict(os.environ, SALAAH_CRASH_SETTLED="3", SALAAH_CRASH_TRIES="3")
            return subprocess.run(["bash", str(root / "run.sh")], capture_output=True,
                                  timeout=120, env=env)
        return root, run

    def test_a_crash_starts_the_app_again(self):
        """Harry: "if the app crashes during use instead of it crashing and going to desktop,
        can it auto launch?" Before this the loop only started the app again for an update or
        a rollback; an ordinary crash fell out of the bottom and left the mat on the desktop
        until somebody came and started it."""
        root, run = self.crashing_pi(
            'if [ "$(wc -l < starts)" -le 1 ]; then exit 1; fi\nsleep 4\nexit 0\n')
        done = run()
        self.assertEqual(0, done.returncode, done.stderr.decode())
        self.assertEqual(2, self.starts(root), "the guard did not start it again after a crash")
        self.assertIn(b"starting it again", done.stderr)

    def test_an_abort_counts_as_a_crash(self):
        """What PyQt6 does to the process when an exception escapes a slot: it prints the
        traceback and calls abort, which is signal 6 and exit code 134, not 1. Measured, and
        the thing that actually happens on the mat."""
        root, run = self.crashing_pi(
            'if [ "$(wc -l < starts)" -le 1 ]; then exit 134; fi\nsleep 4\nexit 0\n')
        done = run()
        self.assertEqual(2, self.starts(root), "an abort should be restarted like any crash")

    def test_closing_the_app_leaves_it_closed(self):
        """The other half of the claim, and the one that would make the mat unusable if it went
        wrong: Ctrl+Q and the close button exit cleanly, and a clean exit must stay exited."""
        root, run = self.crashing_pi("exit 0\n")
        done = run()
        self.assertEqual(0, done.returncode)
        self.assertEqual(1, self.starts(root), "a clean exit was treated as a crash")

    def test_it_gives_up_on_a_mat_that_cannot_start_at_all(self):
        """A version that dies the moment it starts -- a missing file, broken artwork -- must
        not be restarted for ever. Five times a second tells nobody anything, and the error on
        screen is the only thing anyone can read out over the phone."""
        root, run = self.crashing_pi("exit 1\n")
        done = run()
        self.assertEqual(1, done.returncode)
        self.assertEqual(4, self.starts(root), "one go plus three tries, then it stops")
        self.assertIn(b"crashes in a row", done.stderr)

    def test_a_long_run_before_a_crash_starts_the_count_over(self):
        """A mat that works all day and falls over at midnight gets its restart every time.
        Only crashes that come one after another without the app ever running count towards
        giving up -- otherwise a mat left on for a month would quietly use up its five."""
        # Five runs that each last four seconds and then fall over, and then a good one. With
        # three tries allowed, a guard that did not start the count over would give up after
        # the fourth; one that does reaches the sixth and comes out cleanly.
        root, run = self.crashing_pi(
            'if [ "$(wc -l < starts)" -le 5 ]; then sleep 4; exit 1; fi\nsleep 4\nexit 0\n')
        done = run()
        self.assertEqual(0, done.returncode, done.stderr.decode())
        self.assertEqual(6, self.starts(root),
                         "runs that lasted should not have counted towards the limit")

    def test_the_crash_is_written_down(self):
        """The traceback scrolls away when the app starts again, so without this there is
        nothing at all afterwards to say what happened."""
        root, run = self.crashing_pi("exit 1\n")
        run()
        log = root / "crash-log.txt"
        self.assertTrue(log.is_file(), "no record was kept of the crashes")
        said = log.read_text()
        self.assertIn("exit 1", said)
        self.assertGreaterEqual(len(said.strip().splitlines()), 2)

    def test_the_guard_can_be_switched_off(self):
        """SALAAH_NO_GUARD is how this is debugged on a laptop, and a crash has to stay a
        crash there or there is no way to see one."""
        import os
        import subprocess
        root = self.fake_pi("exit 1\n")
        done = subprocess.run(["bash", str(root / "run.sh")], capture_output=True, timeout=60,
                              env=dict(os.environ, SALAAH_NO_GUARD="1"))
        self.assertEqual(1, done.returncode)
        self.assertEqual(1, self.starts(root), "the guard restarted it with the guard off")

    def test_a_bad_update_is_rolled_back_rather_than_restarted(self):
        """The two now overlap, and the order matters: a version on trial that crashes is a bad
        update and wants the PREVIOUS one back, not the same broken one again and again. The
        rollback has to come first."""
        import os
        import subprocess
        root = self.fake_pi('if [ "$(wc -l < starts)" -le 1 ]; then exit 1; fi\nexit 0\n')
        for name in ("salaah", "assets"):
            (root / name).mkdir()
            (root / f"{name}.prev").mkdir()
            (root / name / "which.txt").write_text("new")
            (root / f"{name}.prev" / "which.txt").write_text("old")
        (root / "update-state.json").write_text('{"trial": "9.99"}')
        done = subprocess.run(["bash", str(root / "run.sh")], capture_output=True, timeout=60,
                              env=dict(os.environ, SALAAH_CRASH_SETTLED="3"))
        self.assertIn(b"putting the previous one back", done.stderr)
        self.assertEqual("old", (root / "salaah" / "which.txt").read_text(),
                         "the broken version was restarted instead of being rolled back")

    def test_the_guard_starts_the_new_version_after_an_update(self):
        """The defect that left the mat sitting on the desktop: the app installed 1.14, stood
        down so the new version could start, and nothing started it."""
        from salaah.update import RESTART
        root = self.fake_pi(f'if [ "$(wc -l < starts)" -le 1 ]; then exit {RESTART}; fi\nexit 0\n')
        done = self.guard(root)
        self.assertEqual(0, done.returncode, done.stderr.decode())
        self.assertEqual(2, self.starts(root),
                         "the guard must start the app again after an update installs")

    def test_an_older_version_that_quits_cleanly_after_updating_is_still_restarted(self):
        """The trap that caught the 1.14 -> 1.15 update. The app that stands down is the OLD
        one, so it stands down the old way -- a plain clean exit. The state file still shows
        what happened: something is on trial that has never been started."""
        # The trial appears DURING the run, because that is when the install happens -- which is
        # exactly why the exit code alone was not enough to tell an update from a shutdown.
        root = self.fake_pi(
            'if [ "$(wc -l < starts)" -le 1 ]; then\n'
            '  echo \'{"trial": "1.15", "attempts": 0}\' > update-state.json\n'
            'fi\n'
            'exit 0\n')

        done = self.guard(root)

        self.assertEqual(0, done.returncode, done.stderr.decode())
        self.assertEqual(2, self.starts(root),
                         "a freshly installed version must be started even by an old app's exit")

    def test_closing_an_app_on_trial_still_closes_it(self):
        """The line the rule above must not cross: once the trialled version has actually been
        started, a clean exit is a person closing the app, and it must close."""
        import json
        root = self.fake_pi("exit 0\n")
        (root / "update-state.json").write_text(json.dumps({"trial": "1.15", "attempts": 0}))

        done = self.guard(root)

        self.assertEqual(1, self.starts(root), "closing the app must close it")

    def test_closing_the_app_really_closes_it(self):
        """The other half of the same coin. If every exit restarted, the mat could never be
        shut down, which is worse than the bug it would be fixing."""
        root = self.fake_pi("exit 0\n")
        done = self.guard(root)
        self.assertEqual(0, done.returncode)
        self.assertEqual(1, self.starts(root), "a clean exit must not start the app again")

    def test_a_version_that_will_not_start_is_put_back_and_the_old_one_run(self):
        """A bad update must not leave a dark mat, and the guard must do it without asking the
        broken version for help."""
        import json
        root = self.fake_pi('if [ "$(wc -l < starts)" -le 1 ]; then exit 1; fi\nexit 0\n')
        for name in ("salaah", "assets"):
            (root / name).mkdir()
            (root / name / "which").write_text("new")
            (root / f"{name}.prev").mkdir()
            (root / f"{name}.prev" / "which").write_text("old")
        (root / "update-state.json").write_text(json.dumps({"trial": "9.9", "attempts": 0}))

        done = self.guard(root)

        self.assertEqual(0, done.returncode, done.stderr.decode())
        self.assertEqual(2, self.starts(root), "the restored version must be started")
        self.assertEqual("old", (root / "salaah" / "which").read_text())
        self.assertEqual("old", (root / "assets" / "which").read_text())
        self.assertNotIn("trial", json.loads((root / "update-state.json").read_text()))

    def zip_of(self, entries, symlink=None):
        import io
        import zipfile
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            for name, data in entries:
                z.writestr(name, data)
            if symlink:
                info = zipfile.ZipInfo(symlink)
                info.external_attr = 0o120777 << 16
                z.writestr(info, "/etc/passwd")
        buf.seek(0)
        return zipfile.ZipFile(buf)

    def test_a_zip_cannot_write_outside_the_folders_it_replaces(self):
        """A zip can name an entry "../../.bashrc" and be unpacked straight over it."""
        from salaah.update import safe_members, Refused
        for entry in ("salaah/../../../.bashrc", "/etc/cron.d/evil", "../outside.py"):
            with self.assertRaises(Refused, msg=f"{entry} was allowed"):
                safe_members(self.zip_of([(entry, "x")]))

    def test_a_zip_cannot_replace_anything_it_was_not_meant_to(self):
        """run.sh above all: it is the guard that undoes a bad update, so a bad update must not
        be able to replace it."""
        from salaah.update import safe_members, Refused
        for entry in ("run.sh", "tools/sign_release.py", "install.sh"):
            with self.assertRaises(Refused, msg=f"{entry} was allowed"):
                safe_members(self.zip_of([(entry, "x")]))

    def test_a_zip_cannot_smuggle_in_a_link(self):
        from salaah.update import safe_members, Refused
        with self.assertRaises(Refused):
            safe_members(self.zip_of([("salaah/ok.py", "x")], symlink="salaah/sneaky"))

    def test_an_honest_zip_goes_through(self):
        from salaah.update import safe_members
        good = self.zip_of([("salaah/ui.py", "x"), ("assets/content/steps.json", "{}")])
        self.assertEqual(2, len(safe_members(good)))

    def test_a_download_that_does_not_match_its_hash_is_refused(self):
        """Catches a damaged download, and a file swapped for one the manifest did not describe."""
        import hashlib
        import tempfile
        import zipfile
        from pathlib import Path
        from salaah.update import Installer, Release, Refused
        with tempfile.TemporaryDirectory() as room:
            room = Path(room)
            zip_path = room / "r.zip"
            with zipfile.ZipFile(zip_path, "w") as z:
                z.writestr("salaah/x.py", "x")
                z.writestr("assets/y.json", "{}")
            right = hashlib.sha256(zip_path.read_bytes()).hexdigest()
            installer = Installer(room)
            with self.assertRaises(Refused):
                installer.unpack(zip_path, Release("9.9", "u", "0" * 64))
            self.assertTrue(installer.unpack(zip_path, Release("9.9", "u", right)).is_dir(),
                            "the honest one should unpack")

    def test_installing_keeps_the_old_version_and_can_put_it_back(self):
        """The mat has no keyboard. A version that will not start has to undo itself."""
        import hashlib
        import tempfile
        import zipfile
        from pathlib import Path
        from salaah.update import Installer, Release
        with tempfile.TemporaryDirectory() as room:
            room = Path(room)
            (room / "salaah").mkdir()
            (room / "assets").mkdir()
            (room / "salaah" / "mark").write_text("old")
            (room / "assets" / "mark").write_text("old")
            zip_path = room / "r.zip"
            with zipfile.ZipFile(zip_path, "w") as z:
                z.writestr("salaah/mark", "new")
                z.writestr("assets/mark", "new")
            release = Release("9.9", "u", hashlib.sha256(zip_path.read_bytes()).hexdigest())
            installer = Installer(room)
            installer.swap(installer.unpack(zip_path, release), release, "1.12")

            self.assertEqual("new", (room / "salaah" / "mark").read_text())
            self.assertEqual("old", (room / "salaah.prev" / "mark").read_text(),
                             "the version it replaced has to be kept")
            self.assertEqual("9.9", installer.state()["trial"], "it should be on trial")

            self.assertTrue(installer.roll_back())
            self.assertEqual("old", (room / "salaah" / "mark").read_text(), "not put back")
            self.assertEqual("old", (room / "assets" / "mark").read_text(),
                             "both folders have to go back, or the two disagree")
            self.assertFalse(installer.state().get("trial"), "the trial should be over")

    def test_a_version_that_settles_is_not_rolled_back(self):
        import tempfile
        from pathlib import Path
        from salaah.update import Installer
        with tempfile.TemporaryDirectory() as room:
            installer = Installer(Path(room))
            installer.write_state(trial="9.9", was="1.12", attempts=0)
            installer.settled()
            self.assertFalse(installer.state().get("trial"))
            self.assertEqual("9.9", installer.state()["installed"])
            self.assertFalse(installer.roll_back(), "nothing on trial, so nothing to undo")

    def test_the_guard_is_not_part_of_what_an_update_replaces(self):
        """run.sh puts the old version back when a new one will not start. If an update could
        replace it, a bad release could take the safety net with it."""
        from salaah.update import REPLACES
        self.assertNotIn("run.sh", REPLACES)
        self.assertNotIn("tools", REPLACES)
        self.assertEqual(("salaah", "assets"), REPLACES)

    def test_the_built_in_key_is_a_real_one(self):
        import base64
        from salaah.update import PUBLIC_KEY
        self.assertEqual(32, len(base64.b64decode(PUBLIC_KEY, validate=True)),
                         "an Ed25519 public key is 32 bytes")


class BacklightTest(unittest.TestCase):
    """Turning the monitor's real backlight down, over the cable that carries the picture."""

    @staticmethod
    def monitor(detect_ok=True, present=True, fails=False, slow=0.0):
        """A stand-in for ddcutil: records what it was asked to do."""
        import subprocess
        import time
        asked = []

        def run(args, **kw):
            asked.append(args)
            if fails:
                raise subprocess.SubprocessError("the monitor said nothing")
            if slow:
                time.sleep(slow)
            out = "Display 1\n" if detect_ok else ""
            return SimpleNamespace(returncode=0 if detect_ok else 1, stdout=out, stderr="")

        return run, (lambda name: "/usr/bin/ddcutil" if present else None), asked

    # Exactly what a mat reports: the monitor answers, the small posture screen does not.
    TWO_SCREENS = """Display 1
   I2C bus:  /dev/i2c-13
   DRM connector:              card1-HDMI-A-1
   EDID synopsis:
      Model:                   RTK FHD HDR
   VCP version:         2.2

Invalid display
   I2C bus:  /dev/i2c-14
   DRM connector:              card1-HDMI-A-2
   EDID synopsis:
      Model:                   MPI7002
   DDC communication failed
"""

    def test_it_says_which_screen_it_means(self):
        """A mat has two screens on one bus. The little posture screen has no brightness and
        reports DDC communication failed; a command that does not say which display it means
        may go nowhere at all."""
        import subprocess
        from salaah.backlight import Backlight
        asked = []

        def run(args, **kw):
            asked.append(args)
            out = self.TWO_SCREENS if "detect" in args else ""
            return SimpleNamespace(returncode=0, stdout=out, stderr="")

        light = Backlight(run=run, finder=lambda name: "/usr/bin/ddcutil")
        self.assertTrue(light.available)
        self.assertEqual("1", light.which, "it should pick the display that answered")
        light.set(45)
        light.settle()
        sent = [a for a in asked if "setvcp" in a][-1]
        self.assertIn("--display", sent, "the command must name a display")
        self.assertEqual("1", sent[sent.index("--display") + 1])

    def test_a_screen_that_cannot_talk_is_not_mistaken_for_one_that_can(self):
        """If the only screen present is the posture screen, there is nothing to turn down."""
        from salaah.backlight import Backlight
        only_the_little_one = "Invalid display\n   DDC communication failed\n"

        def run(args, **kw):
            return SimpleNamespace(returncode=1, stdout=only_the_little_one, stderr="")

        light = Backlight(run=run, finder=lambda name: "/usr/bin/ddcutil")
        self.assertFalse(light.available)

    def test_a_monitor_that_answers_is_used(self):
        from salaah.backlight import Backlight
        run, finder, asked = self.monitor()
        light = Backlight(run=run, finder=finder)
        self.assertTrue(light.available)
        light.set(40)
        light.settle()
        sent = [a for a in asked if "setvcp" in a][-1]
        self.assertEqual(["10", "40"], sent[-2:], f"asked: {sent}")

    def test_without_ddcutil_nothing_is_attempted(self):
        from salaah.backlight import Backlight
        run, finder, asked = self.monitor(present=False)
        light = Backlight(run=run, finder=finder)
        self.assertFalse(light.available)
        light.set(40)
        light.settle()
        self.assertEqual([], asked, "a mat without ddcutil should not be running commands")

    def test_a_monitor_that_does_not_answer_is_left_alone(self):
        from salaah.backlight import Backlight
        run, finder, asked = self.monitor(detect_ok=False)
        light = Backlight(run=run, finder=finder)
        self.assertFalse(light.available)

    def test_the_answer_is_only_worked_out_once(self):
        """Asking is slow, and the answer cannot change without the cable changing."""
        from salaah.backlight import Backlight
        run, finder, asked = self.monitor()
        light = Backlight(run=run, finder=finder)
        for _ in range(5):
            light.available
        self.assertEqual(1, sum(1 for a in asked if "detect" in a))

    def test_dragging_the_slider_does_not_queue_up_a_minute_of_work(self):
        """DDC is slow. Every value a dragged slider produces would still be arriving long
        after the person let go, so the ones overtaken on the way are dropped."""
        from salaah.backlight import Backlight
        run, finder, asked = self.monitor(slow=0.02)
        light = Backlight(run=run, finder=finder)
        self.assertTrue(light.available)
        for value in range(100, 30, -1):        # a finger sweeping down the bar
            light.set(value)
        light.settle()
        sent = [a[-1] for a in asked if a[1] == "setvcp"]
        self.assertLess(len(sent), 20, f"far too many commands sent: {len(sent)}")
        self.assertEqual("31", sent[-1], "the last thing sent must be where the finger stopped")

    def test_it_never_turns_the_backlight_off(self):
        from salaah.backlight import Backlight, LEAST
        run, finder, asked = self.monitor()
        light = Backlight(run=run, finder=finder)
        light.set(0)
        light.settle()
        self.assertEqual(str(LEAST), [a[-1] for a in asked if a[1] == "setvcp"][-1])

    def test_a_monitor_that_stops_answering_is_not_a_crash(self):
        """It is a prayer mat. A monitor having a bad day must not take the app down with it."""
        from salaah.backlight import Backlight
        run, finder, asked = self.monitor()
        light = Backlight(run=run, finder=finder)
        self.assertTrue(light.available)
        broken, _, _ = self.monitor(fails=True)
        light.run = broken
        light.set(50)
        light.settle()                          # no exception reaches here


class ReleaseAddressTest(unittest.TestCase):
    """The signing tool refuses to sign a manifest that points at a file which will not be there.

    This class exists because of one real failure: a release was signed with the address
    .../releases/download/vN/salaah-1.20.zip -- the runbook's placeholder pasted literally into
    the tag, with the file name correct. The old guard compared only the file name, so it passed.
    The manifest verified, the mat trusted it, and then the download 404'd."""

    def tool(self):
        import importlib.util
        from pathlib import Path
        here = Path(__file__).resolve().parent.parent / "tools" / "release_names.py"
        spec = importlib.util.spec_from_file_location("release_names_under_test", here)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def test_both_tools_use_the_same_judgement(self):
        """Two copies of this rule would drift, and the drift would be silent."""
        from pathlib import Path
        tools = Path(__file__).resolve().parent.parent / "tools"
        for name in ("sign_release.py", "check_release.py"):
            self.assertIn("release_names", (tools / name).read_text(),
                          f"{name} should not have its own copy of the rule")

    def test_the_real_address_that_got_through(self):
        tool = self.tool()
        bad = "https://github.com/ProntoHS/Mysalaah/releases/download/vN/salaah-1.20.zip"
        self.assertTrue(tool.url_complaint(bad, "1.20"),
                        "this is the exact address that shipped a broken release")

    def test_a_wrong_tag_is_caught_even_when_the_file_name_is_right(self):
        tool = self.tool()
        for tag in ("vN", "v1.19", "1.20", "V1.20", "latest"):
            bad = f"https://github.com/a/b/releases/download/{tag}/salaah-1.20.zip"
            self.assertTrue(tool.url_complaint(bad, "1.20"), f"tag {tag} was allowed")

    def test_a_wrong_file_name_is_still_caught(self):
        tool = self.tool()
        for name in ("salaah-N.zip", "salaah-1.19.zip", "salaah.zip"):
            bad = f"https://github.com/a/b/releases/download/v1.20/{name}"
            self.assertTrue(tool.url_complaint(bad, "1.20"), f"file {name} was allowed")

    def test_the_right_address_goes_through(self):
        tool = self.tool()
        good = "https://github.com/ProntoHS/Mysalaah/releases/download/v1.20/salaah-1.20.zip"
        self.assertEqual("", tool.url_complaint(good, "1.20"))
        self.assertEqual("", tool.url_complaint(good + "/", "1.20"), "a trailing slash is fine")

    def test_somewhere_that_is_not_github_is_judged_on_the_file_name_alone(self):
        """The tool should stay usable if the zip is ever hosted elsewhere."""
        tool = self.tool()
        self.assertEqual("", tool.url_complaint("https://example.com/files/salaah-1.20.zip", "1.20"))
        self.assertTrue(tool.url_complaint("https://example.com/files/salaah-1.19.zip", "1.20"))

    def test_the_placeholder_is_named_as_a_placeholder(self):
        """Saying "N is the placeholder from the runbook" is the sentence that ends the confusion."""
        tool = self.tool()
        said = tool.url_complaint("https://example.com/x/vN/salaah-1.20.zip", "1.20")
        self.assertIn("placeholder", said.lower())


class MapTouchTest(unittest.TestCase):
    """Pointing the touchscreen at the panel it is printed on.

    The fixture below is the real wlr-randr output from the mat, trimmed: a 1024x600 panel
    rotated 270 next to a 1920x1080 monitor. Touching the small screen acted on the big one
    until this mapping existed."""

    REAL = '''HDMI-A-2 "Mediatrix Peripherals Inc MPI7002 MPI7002 (HDMI-A-2)"
  Make: Mediatrix Peripherals Inc
  Model: MPI7002
  Physical size: 410x260 mm
  Enabled: yes
  Modes:
    1024x600 px, 60.043999 Hz (preferred, current)
    1920x1080 px, 60.000000 Hz
    1280x720 px, 50.000000 Hz
  Position: 1920,0
  Transform: 270
  Scale: 1.000000
HDMI-A-1 "Invalid Vendor Codename - RTK RTK FHD HDR demoset-1 (HDMI-A-1)"
  Make: Invalid Vendor Codename - RTK
  Model: RTK FHD HDR
  Enabled: yes
  Modes:
    1920x1080 px, 60.000000 Hz (preferred, current)
    1280x720 px, 60.000000 Hz
    800x600 px, 60.317001 Hz
  Position: 0,0
  Transform: normal
  Scale: 1.000000
'''

    STUB = '<?xml version="1.0"?>\n<openbox_config xmlns="http://openbox.org/3.4/rc"/>\n'

    def tool(self):
        import importlib.util
        from pathlib import Path
        here = Path(__file__).resolve().parent.parent / "tools" / "map_touch.py"
        spec = importlib.util.spec_from_file_location("map_touch_under_test", here)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def test_it_picks_the_small_panel_out_of_the_real_output(self):
        tool = self.tool()
        found = tool.screens(self.REAL)
        self.assertEqual({"HDMI-A-2": 1024 * 600, "HDMI-A-1": 1920 * 1080}, found)
        self.assertEqual("HDMI-A-2", tool.smallest(found))

    def test_it_reads_the_mode_in_use_not_the_first_one_listed(self):
        """In the real output above, the current mode happens to be the first one listed, so it
        cannot tell these two apart. Here the small panel is running at 1024x600 while listing
        1920x1080 FIRST -- which is what a monitor set to a non-preferred mode looks like.
        Reading the wrong line makes the 7in panel look like the big screen and sends touch to
        the monitor: the original bug, restored."""
        tool = self.tool()
        awkward = """HDMI-A-2 "little panel (HDMI-A-2)"
  Modes:
    1920x1080 px, 60.000000 Hz (preferred)
    1280x720 px, 60.000000 Hz
    1024x600 px, 60.043999 Hz (current)
HDMI-A-1 "big monitor (HDMI-A-1)"
  Modes:
    3840x2160 px, 30.000000 Hz (preferred)
    1920x1080 px, 60.000000 Hz (current)
"""
        found = tool.screens(awkward)
        self.assertEqual({"HDMI-A-2": 1024 * 600, "HDMI-A-1": 1920 * 1080}, found)
        self.assertEqual("HDMI-A-2", tool.smallest(found))

    def test_it_refuses_to_guess_with_one_screen_or_two_the_same(self):
        tool = self.tool()
        self.assertEqual("", tool.smallest({"HDMI-A-1": 1920 * 1080}))
        self.assertEqual("", tool.smallest({}))
        self.assertEqual("", tool.smallest({"HDMI-A-1": 2073600, "HDMI-A-2": 2073600}))

    def test_the_stub_pi_os_ships_is_replaced_with_a_real_file(self):
        """Raspberry Pi OS ships a self-closing empty root: there is nothing to insert into."""
        tool = self.tool()
        out = tool.with_touch(self.STUB, "HDMI-A-2")
        self.assertIn("<mapToOutput>HDMI-A-2</mapToOutput>", out)
        self.assertIn("</openbox_config>", out)
        self.assertNotIn("/>", out.split("<touch>")[0].split("openbox_config")[-1],
                         "the self-closing root must be gone")
        import xml.etree.ElementTree as ET
        ET.fromstring(out)                                  # must be well-formed XML

    def test_an_existing_config_keeps_everything_it_had(self):
        tool = self.tool()
        mine = ('<?xml version="1.0"?>\n<openbox_config xmlns="http://openbox.org/3.4/rc">\n'
                '  <theme><name>Clearlooks</name></theme>\n</openbox_config>\n')
        out = tool.with_touch(mine, "HDMI-A-2")
        self.assertIn("Clearlooks", out, "the rest of the config must survive")
        self.assertIn("<mapToOutput>HDMI-A-2</mapToOutput>", out)
        import xml.etree.ElementTree as ET
        ET.fromstring(out)

    def test_a_config_it_does_not_understand_is_left_alone(self):
        """Better to print the block and let him paste it than to mangle a file."""
        tool = self.tool()
        for odd in ("<something_else>\n</something_else>\n",
                    "</openbox_config></openbox_config>"):
            with self.assertRaises(ValueError, msg=f"{odd!r} should not be edited"):
                tool.with_touch(odd, "HDMI-A-2")

    def test_the_block_says_which_screen(self):
        tool = self.tool()
        self.assertIn("HDMI-A-9", tool.touch_block("HDMI-A-9"))


class DuaContentTest(unittest.TestCase):
    """That every word of every du'a really is the Qur'an's.

    The du'as are slices of verses. This re-derives each one from assets/content/quran without
    going anywhere near the builder that wrote them, so a mistake in the builder cannot hide
    behind the builder's own arithmetic. It is the same discipline as check_quran.py: the thing
    that verifies must not be the thing that produced the value."""

    @staticmethod
    def assets():
        from pathlib import Path
        return Path(__file__).resolve().parent.parent / "assets"

    def duas(self):
        """Only the ones taken from the Qur'an. The du'as that come from hadith are not slices
        of verses and there is nothing here to re-derive them from -- they are checked against
        two corpora when they are built, and their own test says the file records that."""
        import json
        whole = json.loads((self.assets() / "content" / "duas" / "duas.json")
                           .read_text(encoding="utf-8"))
        return [d for d in whole["items"] if d.get("verses")]

    @staticmethod
    def as_displayed(text, number):
        """The display rule, written out again here ON PURPOSE.

        salaah.quran.as_shown does the same job for the app, and importing it would be the
        obvious thing to do -- which is exactly why this does not. These tests exist to catch
        the du'as drifting from the corpus, and a shared helper with a mistake in it would move
        both sides of the comparison together and catch nothing. Two separate implementations
        agree only when both are right.

        Footnote references go, together with the gap they leave in front of punctuation or a
        closing mark; a leading number goes when it IS this verse's number, and a leading LIST
        of numbers goes when this verse is one of them, because Abu Adel's Russian renders
        some verses jointly and writes "32, 33. " at the head of each copy. A space stranded
        in front of a full stop or a comma goes. The translators' own bracketed words stay,
        because they are scripture as published.

        Written with a scan and plain string work rather than the patterns salaah.quran uses,
        so that the two can still only agree by both being right.
        """
        shuts = "»”’\"')]"
        stops = ",.;:!?।؟،"

        # 1. The footnote references, one character at a time.
        out: list[str] = []
        at = 0
        while at < len(text):
            if text[at] == "[":
                shut = text.find("]", at)
                inside = text[at + 1:shut] if shut > at else ""
                if shut > at and inside.strip() and inside.strip().isdigit():
                    after = text[shut + 1] if shut + 1 < len(text) else ""
                    while out and out[-1].isspace():
                        out.pop()
                    if after and after not in shuts and after not in stops:
                        out.append(" ")
                    at = shut + 1
                    continue
            out.append(text[at])
            at += 1
        body = "".join(out)

        # 2. A space stranded in front of a stop or a comma.
        while " ." in body or " ," in body:
            body = body.replace(" .", ".").replace(" ,", ",")

        # 3. The head number, or the list of them.
        head = body.lstrip()
        digits = "0123456789٠١٢٣٤٥٦٧٨٩" \
                 "০১২৩৪৫৬৭৮৯"
        runnable = digits + " ,-–—"
        end = 0
        while end < len(head) and head[end] in runnable:
            end += 1
        run, rest = head[:end].rstrip(), head[end:]
        def numbers_in(piece):
            spaced = "".join(c if c in digits else " " for c in piece)
            return [int(n) for n in spaced.split()]

        if run.endswith(","):           # the Spanish shape: "88, Coman de lo licito..."
            after = head[len(run):]
            if after[:1].isspace() and number in numbers_in(run):
                head = after.lstrip()
        elif rest[:1] in (".", ",") and rest[1:2].isspace():
            if number in numbers_in(run):
                head = rest[1:].lstrip()
        return " ".join(head.split())

    def verse(self, lang, surah, number):
        import json
        rows = json.loads((self.assets() / "content" / "quran" / lang / f"{surah}.json")
                          .read_text(encoding="utf-8"))
        for row in rows:
            if int(row["n"]) == number:
                got = dict(row)
                if lang != "ar":
                    got["text"] = self.as_displayed(got.get("text", ""), number)
                return got
        self.fail(f"{lang} has no {surah}:{number}")

    def test_there_are_ten_of_them_each_with_everything_it_needs(self):
        duas = self.duas()
        self.assertEqual(10, len(duas))
        for d in duas:
            for field in ("key", "title", "ref", "verses", "arabic", "said", "text"):
                self.assertTrue(d.get(field), f"{d.get('ref')} has no {field}")
            self.assertEqual(len(set(x["key"] for x in duas)), len(duas), "keys must be unique")

    def test_every_arabic_word_comes_from_the_verses_it_names(self):
        """Word for word, in order, against the corpus. Catches a slice from the wrong verse,
        a slice that drifted, and any word that was typed rather than copied."""
        for d in self.duas():
            want = d["arabic"].split()
            got = []
            for surah, number in d["verses"]:
                got.extend(self.verse("ar", surah, number)["text"].split())
            # The du'a is the tail of the first verse plus the whole of any that follow, so its
            # words must appear in the corpus words as a contiguous run ending at the end.
            self.assertTrue(len(want) <= len(got), f"{d['ref']} is longer than its verses")
            self.assertEqual(got[len(got) - len(want):], want,
                             f"{d['ref']} does not match the Qur'an on disk")

    def test_the_transliteration_matches_the_same_words(self):
        for d in self.duas():
            want = d["said"].split()
            got = []
            for surah, number in d["verses"]:
                got.extend(self.verse("ar", surah, number)["said"].split())
            self.assertEqual(got[len(got) - len(want):], want, f"{d['ref']} transliteration")

    def test_arabic_and_transliteration_are_the_same_length(self):
        """One word of Arabic, one of transliteration. A mismatch means one was sliced in a
        different place from the other, which is how a du'a ends up saying two different things
        to the two people reading it."""
        for d in self.duas():
            self.assertEqual(len(d["arabic"].split()), len(d["said"].split()), d["ref"])

    def test_no_slice_cuts_into_a_word(self):
        for d in self.duas():
            whole = " ".join(self.verse("ar", s, n)["text"] for s, n in d["verses"])
            self.assertIn(d["arabic"], whole, f"{d['ref']} is not a clean slice")

    def test_every_translation_is_there_and_is_not_empty(self):
        for d in self.duas():
            for lang in ("en", "fr", "ur", "es", "zh"):
                self.assertTrue(d["text"].get(lang, "").strip(),
                                f"{d['ref']} has no {lang}")

    def test_the_untrimmed_translations_are_the_whole_verse(self):
        """Only English is trimmed. The other four keep the verse exactly as the corpus has it,
        because judging where a sentence turns in Urdu or Chinese is not something to guess at."""
        for d in self.duas():
            self.assertEqual(["en"], list(d["trimmed"]), d["ref"])
            for lang in ("fr", "ur", "es", "zh"):
                whole = " ".join(self.verse(lang, s, n).get("text", "") for s, n in d["verses"])
                self.assertEqual(" ".join(whole.split()), d["text"][lang], f"{d['ref']} {lang}")

    def test_the_english_is_a_slice_of_the_english_verse(self):
        """Trimmed, and quote marks dropped -- but every word still the translation's own."""
        for d in self.duas():
            whole = " ".join(self.verse("en", s, n).get("text", "") for s, n in d["verses"])
            for mark in '"“”«»':
                whole = whole.replace(mark, "")
            whole = " ".join(whole.split())
            self.assertIn(d["text"]["en"], whole, f"{d['ref']} English is not a slice")


class KalimaContentTest(unittest.TestCase):
    """The kalima were written from knowledge, not copied from a checked source. These tests
    cannot say the words are right -- only a reader of Arabic can. What they can do is make sure
    the file keeps saying so until somebody has looked."""

    def kalima(self):
        import json
        from pathlib import Path
        root = Path(__file__).resolve().parent.parent / "assets"
        return json.loads((root / "content" / "duas" / "kalima.json").read_text(encoding="utf-8"))

    def test_all_six_are_there_with_arabic_transliteration_and_meaning(self):
        items = self.kalima()["items"]
        self.assertEqual(6, len(items))
        for it in items:
            self.assertTrue(it["arabic"].strip(), it["key"])
            self.assertTrue(it["said"].strip(), it["key"])
            self.assertTrue(it["text"]["en"].strip(), it["key"])
            self.assertTrue(it["title"].strip(), it["key"])

    def test_the_file_records_that_the_arabic_has_been_read_over(self):
        """It used to say the opposite, and the test used to insist on that. Harry has since
        read the Arabic and asked for the pending note to come off the screen, so the file says
        reviewed and this says the same. The flag is the record of who checked it, which is why
        it is set rather than the screen just being quiet about it."""
        self.assertTrue(self.kalima()["reviewed"])

    def test_every_kalima_has_a_recording_and_times_for_all_of_its_words(self):
        """A recording timed against a different wording would light the wrong words, so the
        count has to match the Arabic exactly -- not be at least as long."""
        from pathlib import Path
        root = Path(__file__).resolve().parent.parent / "assets"
        for number, item in enumerate(self.kalima()["items"], 1):
            self.assertEqual(f"kalima/{number}.mp3", item["audio"], item["key"])
            self.assertTrue((root / "audio" / item["audio"]).is_file(), item["audio"])
            self.assertEqual(len(item["arabic"].split()), len(item["times"]), item["key"])

    def test_the_times_run_forwards_and_stay_inside_the_recording(self):
        for item in self.kalima()["items"]:
            last = 0
            for start, end in item["times"]:
                self.assertLess(start, end, f"{item['key']} has a word of no length")
                self.assertGreaterEqual(start, last, f"{item['key']} goes backwards")
                last = start
            finish = item["times"][-1][1] / 1000.0
            self.assertLessEqual(finish, item["seconds"] + 0.01,
                                 f"{item['key']} runs past the end of its recording")

    def test_the_times_are_marked_as_estimated_because_they_are(self):
        """There is no aligner for these recordings and no published timings for them. The
        first and last moments are measured; the joins between words are worked out from how
        many letters each word has. Anything that reads these must be able to tell."""
        for item in self.kalima()["items"]:
            self.assertTrue(item["estimated"], item["key"])

    def test_the_arabic_is_arabic(self):
        """Catches a Latin letter or stray punctuation that wandered into the script -- the
        kind of thing that is invisible in a proportional font and wrong on the mat."""
        import unicodedata
        for it in self.kalima()["items"]:
            for ch in it["arabic"]:
                if ch == " ":
                    continue
                name = unicodedata.name(ch, "")
                self.assertIn("ARABIC", name, f"{it['key']} contains {ch!r} ({name})")


class PassagesTest(unittest.TestCase):
    """Reading either section off the disk, including off a disk that is missing things."""

    def loader(self, section, root=None):
        from pathlib import Path
        from salaah.passages import Passages
        return Passages(root or (Path(__file__).resolve().parent.parent / "assets"), section)

    def test_it_reads_both_sections(self):
        duas = self.loader("duas").items
        self.assertEqual(10, len([d for d in duas if d.ref and ":" in d.ref]),
                         "the ten Qur'anic du'as")
        self.assertGreaterEqual(len(duas), 33, "the du'as from hadith as well")
        self.assertEqual(6, len(self.loader("kalima").items))

    def test_the_kalima_are_checked_and_the_duas_are_not_yet(self):
        """The kalima have been read through. The du'as now carry lines lifted from the hadith
        collections whose English and filing nobody has been over, so the file says so -- and
        saying so is the thing that must not quietly stop being true."""
        self.assertTrue(self.loader("kalima").reviewed)
        self.assertFalse(self.loader("duas").reviewed)

    def test_a_kalima_knows_which_word_is_sounding(self):
        item = self.loader("kalima").at(0)
        self.assertTrue(item.times, "the first kalima should carry word times")
        for i, (start, end) in enumerate(item.times):
            middle = (start + end) / 2000.0
            self.assertEqual(i, item.word_at(middle), f"word {i} was not lit in its own middle")
        self.assertIsNone(item.word_at(item.times[-1][1] / 1000.0 + 5))

    def test_a_duaa_knows_which_word_is_sounding_too(self):
        """This used to assert the opposite -- that a du'a had no recording of its own, because
        the Qur'anic ones were recited by the surah reader and the rest were not recited at all.
        Harry recorded all forty-eight, so the du'as now work exactly as the kalima do and the
        old expectation was simply out of date."""
        item = self.loader("duas").at(0)
        self.assertTrue(item.audio, "the first du'a should have a recording")
        self.assertTrue(item.times, "and word times to go with it")
        for i, (start, end) in enumerate(item.times):
            middle = (start + end) / 2000.0
            self.assertEqual(i, item.word_at(middle), f"word {i} was not lit in its own middle")

    def test_times_are_never_read_past_the_words_they_belong_to(self):
        """A recording timed against a longer wording would otherwise light a word that is not
        on the screen, and the highlight would point at nothing."""
        import json
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as room:
            folder = Path(room) / "content" / "duas"
            folder.mkdir(parents=True)
            (folder / "kalima.json").write_text(json.dumps({"items": [
                {"key": "short", "arabic": "\u0627 \u0628", "said": "a b",
                 "text": {"en": "x"},
                 "times": [[0, 100], [100, 200], [200, 300], [300, 400]]},
            ]}), encoding="utf-8")
            item = self.loader("kalima", Path(room)).at(0)
            self.assertEqual(2, len(item.arabic.split()))
            self.assertEqual(2, len(item.times), "four times for two words should be cut down")

    def test_a_section_only_offers_languages_it_actually_has(self):
        """The kalima are English only. Offering French and then showing English would be
        worse than not offering it."""
        self.assertEqual(("en", "fr", "ur", "es", "zh"), self.loader("duas").languages())
        self.assertEqual(("en",), self.loader("kalima").languages())

    def test_a_missing_meaning_falls_back_to_english_rather_than_to_nothing(self):
        item = self.loader("kalima").at(0)
        self.assertEqual(item.text["en"], item.meaning("fr"))
        self.assertEqual(item.text["en"], item.meaning("zh"))

    def test_a_chosen_language_that_exists_is_used(self):
        item = self.loader("duas").at(0)
        self.assertNotEqual(item.meaning("en"), item.meaning("zh"))
        self.assertTrue(item.meaning("zh"))

    def test_a_missing_file_is_empty_rather_than_a_crash(self):
        """A half-copied mat shows what it has. It does not refuse to start."""
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as room:
            nothing = self.loader("duas", Path(room))
            self.assertFalse(nothing.there)
            self.assertEqual([], nothing.items)
            self.assertEqual((), nothing.languages())
            self.assertIsNone(nothing.at(0))

    def test_rubbish_in_the_file_is_skipped_not_shown(self):
        import json
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as room:
            folder = Path(room) / "content" / "duas"
            folder.mkdir(parents=True)
            (folder / "duas.json").write_text(json.dumps([
                {"key": "fine", "arabic": "الحمد", "said": "alhamd",
                 "text": {"en": "praise"}},
                {"key": "no arabic at all"},
                "not even a row",
            ]), encoding="utf-8")
            got = self.loader("duas", Path(room)).items
            self.assertEqual(1, len(got))
            self.assertEqual("fine", got[0].key)

    def test_a_broken_file_is_empty_rather_than_a_crash(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as room:
            folder = Path(room) / "content" / "duas"
            folder.mkdir(parents=True)
            (folder / "duas.json").write_text("{ this is not json", encoding="utf-8")
            self.assertEqual([], self.loader("duas", Path(room)).items)

    def test_the_list_row_shows_the_opening_words(self):
        item = self.loader("duas").at(0)
        self.assertEqual(item.arabic.split()[:4], item.opening().split())


class VerseStoreTest(unittest.TestCase):
    """Fetching verse recordings, and every way that can go wrong.

    None of these touch the network. The opener is handed in, so a test can be a CDN that is
    slow, truncating, lying about the size, or simply not there."""

    def answer(self, data, length=True, size=None):
        import io

        class Answer(io.BytesIO):
            def __init__(self, blob):
                super().__init__(blob)
                self.headers = {} if not length else {
                    "Content-Length": str(size if size is not None else len(blob))}

            def __enter__(self):
                return self

            def __exit__(self, *_):
                return False
        return Answer(data)

    def store(self, opener=None, **kw):
        import tempfile
        from pathlib import Path
        from salaah.recite import Store
        room = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(room, ignore_errors=True))
        return Store(room=room, opener=opener, **kw)

    def good(self, size=5000):
        def opener(request, timeout=None):
            return self.answer(b"ID3" + b"\0" * size)
        return opener

    def test_the_address_is_the_one_everyayah_uses(self):
        from salaah.recite import url_for
        self.assertEqual("https://everyayah.com/data/Alafasy_128kbps/001001.mp3", url_for(1, 1))
        self.assertEqual("https://everyayah.com/data/Alafasy_128kbps/002286.mp3", url_for(2, 286))
        self.assertEqual("https://everyayah.com/data/Alafasy_128kbps/114006.mp3", url_for(114, 6))

    def test_a_verse_is_fetched_once_and_then_read_off_the_disk(self):
        s = self.store(self.good())
        first = s.fetch(1, 1)
        self.assertIsNotNone(first)
        self.assertTrue(s.have(1, 1))
        self.assertEqual(1, s.tried)
        self.assertEqual(first, s.fetch(1, 1))
        self.assertEqual(1, s.tried, "the second ask must not go back to the network")

    def test_a_half_finished_download_is_never_left_where_it_could_be_played(self):
        """The file is written beside its real name and moved into place only when whole. A
        recitation cut off in the middle would be worse than none."""
        from pathlib import Path

        def breaks(request, timeout=None):
            raise OSError("the wifi went")
        s = self.store(breaks)
        self.assertIsNone(s.fetch(1, 1))
        self.assertFalse(s.have(1, 1))
        self.assertEqual([], list(Path(s.room).rglob("*.part")), "a .part file was left behind")
        self.assertEqual([], list(Path(s.room).rglob("*.mp3")))

    def test_a_download_that_is_far_too_small_is_thrown_away(self):
        """An error page served with a 200 is a few hundred bytes of HTML, not a recitation."""
        s = self.store(lambda request, timeout=None: self.answer(b"<html>nope</html>"))
        self.assertIsNone(s.fetch(1, 1))
        self.assertFalse(s.have(1, 1))

    def test_something_far_too_big_is_refused_before_it_is_downloaded(self):
        from salaah.recite import MOST
        pulled = []

        def huge(request, timeout=None):
            pulled.append(request.full_url)
            return self.answer(b"x" * 10, size=MOST * 4)
        s = self.store(huge)
        self.assertIsNone(s.fetch(1, 1))
        self.assertEqual(1, len(pulled), "it should look, once, and decline")

    def test_a_verse_that_cannot_be_had_is_not_asked_for_forever(self):
        """Otherwise the reader sits there hammering a CDN that has already said no."""
        import urllib.error

        def gone(request, timeout=None):
            raise urllib.error.HTTPError(request.full_url, 404, "nope", {}, None)
        s = self.store(gone)
        self.assertIsNone(s.fetch(1, 1))
        self.assertTrue(s.gave_up_on(1, 1))
        self.assertFalse(s.gave_up_on(1, 2))

    def test_it_says_who_it_is(self):
        """A mat fetching from somebody else's CDN should be identifiable."""
        seen = {}

        def opener(request, timeout=None):
            seen.update(request.headers)
            return self.answer(b"ID3" + b"\0" * 5000)
        self.store(opener).fetch(1, 1)
        agent = next(v for k, v in seen.items() if k.lower() == "user-agent")
        self.assertIn("Salaah/", agent)
        self.assertIn("github.com/ProntoHS", agent)

    def test_the_cache_is_not_inside_the_app_folder(self):
        """An update replaces the app folder wholesale. Keeping a gigabyte of recitation in
        there would throw it away every time the version changed."""
        from pathlib import Path
        from salaah.recite import Store
        from salaah.update import REPLACES
        where = Store().path_for(1, 1)
        self.assertNotIn("assets", where.parts)
        for folder in REPLACES:
            self.assertNotIn(folder, where.parts, f"the cache sits inside {folder}")
        self.assertIn(".salaah", where.parts)
        self.assertTrue(str(where).endswith("001001.mp3"))

    def test_asking_in_the_background_fetches_what_is_missing_and_skips_what_is_not(self):
        got = []

        def opener(request, timeout=None):
            got.append(request.full_url)
            return self.answer(b"ID3" + b"\0" * 5000)
        s = self.store(opener)
        s.fetch(1, 1)
        s.want([(1, 1), (1, 2), (1, 3)])
        s.settle()
        names = sorted(u.rsplit("/", 1)[-1] for u in got)
        self.assertEqual(["001001.mp3", "001002.mp3", "001003.mp3"], names)
        self.assertEqual(1, names.count("001001.mp3"), "the one already here was fetched twice")

    def test_a_broken_cdn_does_not_take_the_background_thread_down(self):
        def explode(request, timeout=None):
            raise ValueError("something nobody expected")
        s = self.store(explode)
        s.want([(1, 1), (1, 2)])
        s.settle()                       # no exception reaches here, and it finished


class ThreeTranslationsFromOneSourceTest(unittest.TestCase):
    """Russian added, French and Urdu moved to the Encyclopedia, and what that exposed.

    Harry asked for one source so there is one licence to keep track of. These check the
    texts arrived whole, that they say where they came from, and -- the part that matters --
    that the two display faults the new texts brought with them are gone from all nine
    languages rather than just from the three that changed.
    """

    LANGS = ("en", "fr", "ur", "es", "zh", "hi", "ru", "pt", "bn")
    #: Zakaria's Bengali types the danda inside the bracket in 2:245 and never closes the
    #: bracket in 14:17. Taking those out mechanically would take the sentence's own danda
    #: with it, so they stay as published and go upstream instead. Listed here so that a
    #: THIRD one appearing is a failure rather than a number nobody is watching.
    THEIRS_TO_FIX = {("bn", 2, 245), ("bn", 14, 17)}

    def setUp(self):
        from pathlib import Path
        from salaah.quran import Quran
        assets = Path(__file__).resolve().parent.parent / "assets"
        self.root = assets / "content" / "quran"
        self.quran = Quran(assets)

    def verses(self, lang):
        """The text as it sits on disk."""
        import json
        for n in range(1, 115):
            for row in json.loads((self.root / lang / f"{n}.json").read_text(encoding="utf-8")):
                yield n, row["n"], row["text"]

    def shown(self, lang):
        """The text as the READER hands it to the screen, which is the only thing that counts.

        This used to call as_shown on the file directly, and a sabotage that de-duplicated
        identical paragraphs inside Quran.verses() went straight past every test in this
        class -- they were not using the reader, so breaking the reader cost nothing.
        """
        for n in range(1, 115):
            for verse in self.quran.verses(n, lang):
                yield n, verse.number, verse.meaning

    def test_the_three_texts_are_all_there(self):
        for lang in ("ru", "fr", "ur"):
            rows = list(self.verses(lang))
            self.assertEqual(6236, len(rows), f"{lang} is not a whole Qur'an")
            self.assertEqual(114, len({s for s, _, _ in rows}), f"{lang} is missing a surah")
            blank = [f"{s}:{v}" for s, v, t in rows if not t.strip()]
            self.assertEqual([], blank, f"{lang} has blank verses")

    def test_all_three_say_the_encyclopedia_is_where_they_came_from(self):
        import json
        for lang in ("ru", "fr", "ur"):
            where = json.loads((self.root / lang / "SOURCE.json").read_text(encoding="utf-8"))
            self.assertIn("quranenc", json.dumps(where).lower(), f"{lang} does not name it")
            self.assertIs(False, where.get("reviewed"),
                          f"{lang} claims to have been reviewed, and nobody has read it")

    def test_no_verse_in_any_language_still_shows_its_own_number(self):
        """The Russian joins verses, and the old rule made a mess of exactly that.

        Abu Adel renders 26:32-33 as one paragraph and the API returns it under both verses,
        each copy opening "32, 33. ". The single-number pattern stripped "32, " from verse 32
        and left "33. " standing, and stripped nothing at all from verse 33.
        """
        import re
        for lang in self.LANGS:
            left = [f"{s}:{v}" for s, v, t in self.shown(lang) if re.match(r"^\d+\s*[.,]\s", t)]
            self.assertEqual([], left, f"{lang} shows a verse number in the text")

    def test_a_number_that_is_not_this_verses_is_left_alone(self):
        """The guard that stops the rule eating a verse opening with a numeral of its own."""
        from salaah.quran import as_shown
        self.assertEqual("3. Un verset", as_shown("3. Un verset", 7))
        self.assertEqual("Un verset", as_shown("3. Un verset", 3))
        self.assertEqual("Un verset", as_shown("3, 4. Un verset", 4))
        self.assertEqual("Un verset", as_shown("3-5. Un verset", 5))
        self.assertEqual("3, 4. Un verset", as_shown("3, 4. Un verset", 9))
        self.assertEqual("40 ans et un jour", as_shown("40 ans et un jour", 3))

    def test_nothing_is_left_hanging_in_front_of_a_stop_or_a_comma(self):
        import re
        for lang in self.LANGS:
            bad = [f"{s}:{v}" for s, v, t in self.shown(lang) if re.search(r"\s[.,]", t)]
            self.assertEqual([], bad, f"{lang} shows a space in front of a stop or a comma")

    def test_french_keeps_the_space_it_is_supposed_to_have(self):
        """French puts a space before ; : ! ? and inside guillemets, and 2,517 verses do.

        This is the one that would catch a tidying rule written too wide. The count is a
        floor rather than the exact number so that a later text revision does not fail it,
        but a rule that swept French punctuation away would take it to nearly zero.
        """
        import re
        kept = [1 for _, _, t in self.shown("fr") if re.search(r"\s[;:!?»]", t)]
        self.assertGreater(len(kept), 2400,
                           "a tidying rule has eaten French typography")

    def test_no_footnote_marker_reaches_the_glass_except_the_two_that_cannot_go(self):
        import re
        for lang in self.LANGS:
            for s, v, t in self.shown(lang):
                if re.search(r"\[\s*\d", t):
                    self.assertIn((lang, s, v), self.THEIRS_TO_FIX,
                                  f"{lang} {s}:{v} shows a footnote marker")

    def test_nothing_is_shown_with_a_doubled_space(self):
        for lang in self.LANGS:
            bad = [f"{s}:{v}" for s, v, t in self.shown(lang) if "  " in t]
            self.assertEqual([], bad, f"{lang} shows a doubled space")

    def test_no_gap_is_left_in_front_of_a_closing_quote_or_bracket(self):
        """The one the Russian uncovered, which had been in the English all along.

        Abu Adel writes 69:1 as «Исполняемое[1]», and taking the marker out left a space in
        front of the guillemet. The same thing was in 175 verses across seven languages --
        Portuguese, Spanish and English worst -- and nobody had looked, because the rule that
        closes these gaps only knew about full stops and commas.
        """
        import re
        from salaah.quran import NOTE_MARK, as_shown
        #: Checked AT THE MARKER SITES and nowhere else, because a space before a closing mark
        #: is not always the mat's fault: Saheeh International writes "(ﷺ) ]" in 80:1 and
        #: 81:22 inside its own interpolation, with no marker in sight. A sweep of the whole
        #: verse called those failures, which was the test being wrong rather than the text.
        site = re.compile(NOTE_MARK.pattern + r"(?=[»”’\"')\]])")
        checked = 0
        for lang in self.LANGS:
            for surah, verse, raw in self.verses(lang):
                shown = as_shown(raw, verse)
                for hit in site.finditer(raw):
                    before = NOTE_MARK.sub("", raw[:hit.start()]).rstrip()
                    if not before:
                        continue
                    joined = before[-1] + raw[hit.end()]
                    self.assertIn(joined, shown,
                                  f"{lang} {surah}:{verse} left a gap where a marker was, "
                                  f"in front of {raw[hit.end()]!r}")
                    checked += 1
        self.assertGreater(checked, 100, "the sweep found almost no marker sites to check")

    def test_a_marker_before_an_opening_quote_keeps_its_space(self):
        """26:27, which a first attempt at the rule above broke.

        Saheeh International writes "[Pharaoh] said,[1047] "Indeed..." -- the space after the
        marker belongs to the quote that follows, not to the marker. Adding closing marks to
        the rule that eats trailing whitespace turned it into 'said,"Indeed'.
        """
        from salaah.quran import as_shown
        shown = {(s, v): t for s, v, t in self.shown("en")}
        self.assertIn('said, "Indeed', shown[(26, 27)])
        self.assertEqual('He said, "Go"', as_shown('He said,[12] "Go"', 5))
        self.assertEqual('He said "Go"', as_shown('He said "Go[12]"', 5))
        self.assertEqual('«Лис»', as_shown('«Лис[1]»', 5))
        self.assertEqual('(a word)', as_shown('(a word [3])', 5))

    def test_the_joined_russian_paragraphs_are_still_a_thing_harry_has_to_decide(self):
        """Not a defect to fix quietly -- a count, so that it cannot be forgotten.

        19 groups of verses are rendered as one paragraph because the translator joined
        them, and their text says so by opening each copy "32, 33. ". The mat now shows each
        copy cleanly, which means the repetition is no longer explained to the reader. Saying
        something on the screen is a change to how the Qur'an is presented and Harry's call,
        not mine, so this counts them and will fail if a later text changes the number.

        It counts by the publisher's own signal rather than by looking for repeated text,
        because repeated text is NOT the same question: 14 further groups repeat because the
        Qur'an repeats, the refrain of surah 55 across 27 verses among them, and those are
        not joins and must not be touched.
        """
        import re
        found = set()
        for surah, verse, text in self.verses("ru"):
            head = re.match(r"^\s*(\d+(?:\s*[,–—-]\s*\d+)*)\s*[.,]\s+", text)
            if head:
                numbers = tuple(sorted(int(x) for x in re.findall(r"\d+", head.group(1))))
                if len(numbers) > 1 and verse in numbers:
                    found.add((surah, numbers))
        self.assertEqual(19, len(found),
                         "the number of joined Russian paragraphs has changed -- the release "
                         "note lists 19 and says Harry has not been asked about them yet")
        self.assertIn((26, (32, 33)), found)
        self.assertIn((80, (28, 29, 30)), found)

    def test_the_russian_refrains_are_left_exactly_as_they_are(self):
        """Surah 55's refrain is one line repeated, and must stay repeated.

        Guards the test above from being 'fixed' by de-duplicating identical paragraphs,
        which would quietly delete scripture.
        """
        shown = {(s, v): t for s, v, t in self.shown("ru")}
        refrain = shown[(55, 16)]
        same = [v for (s, v), t in shown.items() if s == 55 and t == refrain]
        self.assertGreaterEqual(len(same), 27, "surah 55's refrain has lost repetitions")
        self.assertTrue(refrain.strip())

    def test_the_app_and_the_suite_agree_on_every_verse_in_every_language(self):
        """The check that actually found the French damage, kept as a standing guard.

        DuaContentTest carries a second implementation of the display rule, written a
        different way on purpose so that the two can only agree by both being right. It was
        the thing that caught salaah.quran eating the space French puts before a colon in 879
        verses -- it disagreed, and it was right and the app was wrong.

        That disagreement only surfaced because a du'a happened to quote one of the damaged
        verses. Ten du'as out of 6,236 verses is a thin net, so this throws the whole corpus
        at both implementations instead. If the two ever part company again, this says so
        with the first verse they part on.
        """
        from salaah.quran import as_shown
        from tests.test_core import DuaContentTest
        apart = []
        for lang in self.LANGS:
            for surah, verse, raw in self.verses(lang):
                app = as_shown(raw, verse)
                suite = DuaContentTest.as_displayed(raw, verse)
                if app != suite:
                    apart.append(f"{lang} {surah}:{verse}\n  app   {app}\n  suite {suite}")
        self.assertEqual([], apart[:3],
                         f"the two display rules disagree on {len(apart)} verses")

    def test_the_three_upstream_typos_are_the_only_ones_left(self):
        """Theirs to fix, reported upstream, and listed here so a fourth cannot hide.

        Two are Bengali brackets -- a danda typed inside the bracket in 2:245 and a bracket
        never closed in 14:17 -- where removing the marker would take the sentence's own
        punctuation with it. The third is Russian 69:2, where their copy of the joined
        paragraph lost the brackets around the marker and reads "«Исполняемое1»". A rule
        that stripped bare digits next to words would be far more dangerous than the defect.
        """
        import re
        bn = [f"{s}:{v}" for s, v, t in self.shown("bn") if re.search(r"\[\s*\d", t)]
        self.assertEqual(["2:245", "14:17"], bn)
        shown = {(s, v): t for s, v, t in self.shown("ru")}
        self.assertIn("«Исполняемое1»", shown[(69, 2)])
        self.assertNotIn("«Исполняемое1»", shown[(69, 1)],
                         "69:1 should have had its bracketed marker removed cleanly")


class TheMatHasNoNameUntilSomebodySaysYesTest(unittest.TestCase):
    """2.19: the community map's install id, and the promises made about it.

    Harry wants the world screen to show other mats eventually, which needs each mat to call
    itself something when it checks in. These are the rules that make that acceptable on a
    device used by children, and they are tests rather than comments because every one of
    them is a promise that would be easy to break by accident later.
    """

    def setUp(self):
        import tempfile
        from pathlib import Path
        self.room = Path(tempfile.mkdtemp())
        self.path = self.room / "install-id"
        self.addCleanup(lambda: __import__("shutil").rmtree(self.room, ignore_errors=True))

    def test_a_mat_that_never_agreed_has_no_name_at_all(self):
        """Not an unused name sitting in a file: no file."""
        from salaah import onthemap
        self.assertIsNone(onthemap.name_of_this_mat(self.path))
        self.assertFalse(self.path.exists())

    def test_saying_yes_makes_one_and_saying_no_destroys_it(self):
        from salaah import onthemap
        name = onthemap.join(self.path)
        self.assertIsNotNone(name)
        self.assertTrue(self.path.is_file())
        onthemap.leave(self.path)
        self.assertFalse(self.path.exists(), "the name outlived the refusal")
        self.assertIsNone(onthemap.name_of_this_mat(self.path))

    def test_saying_yes_twice_is_still_one_mat(self):
        """Otherwise an upgrade, or a double tap, quietly becomes a second mat in the count."""
        from salaah import onthemap
        first = onthemap.join(self.path)
        self.assertEqual(first, onthemap.join(self.path))
        self.assertEqual(first, onthemap.name_of_this_mat(self.path))

    def test_leaving_and_returning_is_a_different_mat(self):
        """Deliberate: it stops two periods being joined into one household's history."""
        from salaah import onthemap
        first = onthemap.join(self.path)
        onthemap.leave(self.path)
        second = onthemap.join(self.path)
        self.assertNotEqual(first, second)

    def test_the_name_is_random_and_not_the_machine(self):
        """A name derived from hardware cannot be reset by the person it identifies.

        Checked by making many and finding them all different, which a MAC address or a
        serial number or a hash of either could not be.
        """
        from salaah import onthemap
        made = set()
        for n in range(50):
            path = self.room / f"id-{n}"
            made.add(onthemap.join(path))
        self.assertEqual(50, len(made), "the names are not independent of each other")
        for name in made:
            self.assertRegex(name, r"\A[0-9a-f]{32}\Z")

    def test_a_damaged_file_is_treated_as_no_name_rather_than_guessed_at(self):
        from salaah import onthemap
        for rubbish in ("", "   ", "not-a-uuid", "0123", "../../etc/passwd", "x" * 32,
                        "0123456789ABCDEF0123456789ABCDEF"):
            self.path.write_text(rubbish, encoding="utf-8")
            with self.subTest(rubbish[:18]):
                self.assertIsNone(onthemap.name_of_this_mat(self.path))

    def test_it_is_kept_out_of_the_settings_file(self):
        """An identifier is not a preference, and the two must be separately deletable."""
        from salaah import onthemap
        from salaah.settings import Settings
        self.assertNotIn("install", onthemap.PATH.name.replace("install-id", ""))
        self.assertEqual("install-id", onthemap.PATH.name)
        self.assertNotIn("install_id", Settings.__dataclass_fields__)
        self.assertNotIn("id", Settings.__dataclass_fields__)

    def test_the_setting_is_off_until_somebody_turns_it_on(self):
        from salaah.settings import Settings
        self.assertIs(False, Settings().on_the_map)

    def test_the_app_knows_exactly_one_place_to_send_anything(self):
        """THIS TEST DID ITS JOB, so read what it used to say before changing it again.

        It was written in 2.19 as `test_nothing_in_the_app_knows_where_to_send_anything`,
        when the switch existed and nothing was sent. Its whole purpose was to fail the day
        somebody wired a heartbeat up without revisiting the wording under the switch. In
        2.21 somebody did, and it failed, and the wording was revisited: the switch now says
        in every language that an approximate location is sent, which it did not before.

        So the list below gains ONE address, and it is the only one in the app that the mat
        TELLS something to rather than fetches from. Everything else here is a download.
        Adding to this list is still meant to be an uncomfortable thing to do on purpose.
        """
        import re
        from pathlib import Path
        code = Path(__file__).resolve().parent.parent / "salaah"
        #: Every address the mat already knew before the map was thought of, each one a place
        #: it FETCHES from rather than tells anything about itself: the update it downloads,
        #: the recitations it caches verse by verse, and the pages its credits point at. The
        #: list is written out so that adding to it is a decision somebody makes on purpose.
        allowed = {"quranenc.com", "tanzil.net", "raw.githubusercontent.com", "github.com",
                   "api.github.com", "everyayah.com", "openstreetmap.org", "schemas.org",
                   "www.w3.org",
                   #: The only one the mat SPEAKS to. salaah/onthemap.py, and nothing is
                   #: sent to it unless a name exists on disk, which means somebody said yes.
                   "salaah-map.square-union-9586.workers.dev"}
        found = {}
        for py in sorted(code.rglob("*.py")):
            for host in re.findall(r"https?://([A-Za-z0-9.-]+)", py.read_text(encoding="utf-8")):
                if host not in allowed:
                    found.setdefault(py.name, set()).add(host)
        self.assertEqual({}, found,
                         "the app has learnt a new address -- if this is the map's service, "
                         "the note under the switch must stop saying nothing is sent")


class NothingLeavesTheMatUnlessSomebodySaidYesTest(unittest.TestCase):
    """2.21: the mat started talking to a service, and these are the limits on that.

    Every test here is a promise made to a family on a settings page, which is why they are
    tests and not comments. NONE of them touches a real network: the module takes its opener
    as an argument and these pass a fake that records what it was asked to send, so what is
    checked is the actual bytes that would have left the house.
    """

    class Service:
        """A counting service that never existed, and a record of what was said to it."""

        def __init__(self, mats=None, broken=False):
            self.said = []
            self.mats = mats if mats is not None else []
            self.broken = broken

        def __call__(self, request, timeout=None):
            import json as js
            body = js.loads(request.data.decode("utf-8")) if request.data else None
            self.said.append((request.method, request.full_url, body))
            if self.broken:
                import urllib.error
                raise urllib.error.URLError("there is no network today")
            if request.full_url.endswith("/mats"):
                answer = {"count": len(self.mats),
                          "mats": [{"lat": a, "lon": b} for a, b in self.mats]}
            elif request.method == "DELETE":
                answer = {"gone": True}
            else:
                answer = {"counted": True}
            return self.Answer(js.dumps(answer).encode("utf-8"))

        class Answer:
            def __init__(self, raw):
                self.raw = raw

            def read(self):
                return self.raw

            def __enter__(self):
                return self

            def __exit__(self, *_):
                return False

    def setUp(self):
        import tempfile
        from pathlib import Path
        self.room = Path(tempfile.mkdtemp())
        self.name_at = self.room / "install-id"
        self.cache = self.room / "mats.json"
        self.addCleanup(lambda: __import__("shutil").rmtree(self.room, ignore_errors=True))

    def test_a_mat_that_never_agreed_sends_nothing_at_all(self):
        """Not an empty request, not a request that is ignored: NO REQUEST.

        The switch is honoured by the absence of the name file, not by a setting that could
        drift out of step with it. So the check is that the fake service was never called.
        """
        from salaah import onthemap
        service = self.Service()
        got = onthemap.check_in(53.59, -2.29, path=self.name_at, cache=self.cache,
                                service="https://nowhere.invalid", opener=service)
        self.assertIsNone(got)
        self.assertEqual([], service.said, "a mat with no name reached for the network")
        self.assertFalse(self.cache.exists())

    def test_what_leaves_the_house_is_a_whole_degree_and_no_finer(self):
        """The privacy boundary, measured on the bytes rather than trusted."""
        from salaah import onthemap
        onthemap.join(self.name_at)
        service = self.Service()
        onthemap.check_in(53.5933, -2.2966, path=self.name_at, cache=self.cache,
                          service="https://nowhere.invalid", opener=service)
        posts = [body for method, _, body in service.said if method == "POST"]
        self.assertEqual(1, len(posts))
        self.assertEqual(54, posts[0]["lat"])
        self.assertEqual(-2, posts[0]["lon"])
        for value in (posts[0]["lat"], posts[0]["lon"]):
            self.assertIsInstance(value, int, "a fraction of a degree was about to be sent")

    def test_the_name_is_sent_to_the_service_and_written_nowhere_else(self):
        """It has to go to the service -- that is what it is for -- but it must not end up
        in the cache, which is a file with no reason to hold an identifier."""
        from salaah import onthemap
        name = onthemap.join(self.name_at)
        service = self.Service(mats=[(54, -2)])
        onthemap.check_in(53.59, -2.29, path=self.name_at, cache=self.cache,
                          service="https://nowhere.invalid", opener=service)
        self.assertTrue(self.cache.exists())
        self.assertNotIn(name, self.cache.read_text(encoding="utf-8"))

    def test_no_network_is_not_an_error_anybody_hears_about(self):
        """A mat on a dead wifi is a mat. Nothing raises, nothing is left half written."""
        from salaah import onthemap
        onthemap.join(self.name_at)
        broken = self.Service(broken=True)
        self.assertIsNone(onthemap.check_in(53.59, -2.29, path=self.name_at,
                                            cache=self.cache,
                                            service="https://nowhere.invalid",
                                            opener=broken))
        self.assertIsNone(onthemap.fetch(service="https://nowhere.invalid", opener=broken))
        self.assertEqual([], onthemap.remembered(self.cache))

    def test_a_failed_fetch_does_not_empty_a_map_that_was_already_known(self):
        """Losing wifi for an afternoon should not empty the world."""
        from salaah import onthemap
        onthemap.remember([(54, -2), (1, 103)], cache=self.cache)
        self.assertEqual([(54, -2), (1, 103)], onthemap.remembered(self.cache))
        self.assertIsNone(onthemap.remember(None, cache=self.cache))
        self.assertEqual([(54, -2), (1, 103)], onthemap.remembered(self.cache),
                         "a failed fetch wiped the remembered map")

    def test_leaving_deletes_the_row_before_it_destroys_the_name(self):
        """THE ORDER IS THE POINT. The name is the only thing that says which row is this
        mat's, so a name destroyed first strands the row on the service with nobody able to
        name it -- counted for sixty days after the family said stop."""
        from salaah import onthemap
        name = onthemap.join(self.name_at)
        onthemap.remember([(54, -2)], cache=self.cache)
        service = self.Service()
        self.assertTrue(onthemap.stop(path=self.name_at, cache=self.cache,
                                      service="https://nowhere.invalid", opener=service))
        self.assertEqual(1, len(service.said))
        method, _, body = service.said[0]
        self.assertEqual("DELETE", method)
        self.assertEqual(name, body["id"], "the wrong row would have been deleted")
        self.assertIsNone(onthemap.name_of_this_mat(self.name_at))
        self.assertEqual([], onthemap.remembered(self.cache),
                         "a mat that left the map still draws the community")

    def test_leaving_works_even_when_the_service_cannot_be_reached(self):
        """The switch must go off on an aeroplane. The row then waits for the service to
        forget it, which is the honest limit and not a reason to keep the name."""
        from salaah import onthemap
        onthemap.join(self.name_at)
        broken = self.Service(broken=True)
        self.assertFalse(onthemap.stop(path=self.name_at, cache=self.cache,
                                       service="https://nowhere.invalid", opener=broken))
        self.assertIsNone(onthemap.name_of_this_mat(self.name_at),
                          "the name survived somebody turning the switch off")

    def test_a_service_talking_nonsense_cannot_put_a_mat_in_the_sea_or_worse(self):
        """Whatever comes back is checked before it is believed. The service is mine, but a
        reply is still something that arrived over a wire."""
        from salaah import onthemap

        class Nonsense(self.Service):
            def __call__(self, request, timeout=None):
                import json as js
                self.said.append((request.method, request.full_url, None))
                return self.Answer(js.dumps({"mats": [
                    {"lat": 91, "lon": 0}, {"lat": "north", "lon": 2},
                    {"lat": 54}, "not even a row", {"lat": 12, "lon": 77},
                ]}).encode("utf-8"))

        got = onthemap.fetch(service="https://nowhere.invalid", opener=Nonsense())
        self.assertEqual([(12, 77)], got, "nonsense from the service reached the globe")

    def test_the_switch_says_what_it_does_in_every_language(self):
        """Consent is the wording, not the code. 2.19 shipped this switch saying only "show
        this mat on the map", which was true then because nothing was sent. 2.21 sends, so
        every pack that carries this string had to be revisited -- and this fails if one is
        left behind with the old promise.
        """
        import json
        from pathlib import Path
        packs = Path(__file__).resolve().parent.parent / "assets" / "content" / "packs"
        silent = []
        for pack in sorted(packs.glob("*/pack.json")):
            said = json.loads(pack.read_text(encoding="utf-8")).get("ui", {})
            wording = said.get("settings.on_the_map")
            if wording is None:
                continue          # a pack that falls back to English is covered by English
            if "\u2014" not in wording:
                silent.append(pack.parent.name)
        self.assertEqual([], silent,
                         "these languages still describe the switch the way they did when "
                         "the mat sent nothing")


class TheTownsOfTheWorldTest(unittest.TestCase):
    """2.20: the mat can be told it is anywhere, not only in Britain.

    Harry: "a person in sydney, australia wont be able to use it. postcode good for uk but
    not any where else." The postcode table stays -- it is offline, tested, and puts a
    British mat within a mile or two -- and this sits beside it.
    """

    @classmethod
    def setUpClass(cls):
        from pathlib import Path
        from salaah.places import Cities
        cls.assets = Path(__file__).resolve().parent.parent / "assets"
        cls.cities = Cities(cls.assets)
        cls.cities.rows                      # read once; every test below shares it

    def test_the_table_is_whole(self):
        self.assertGreater(len(self.cities.rows), 30000)
        self.assertTrue(self.cities.there)

    def test_every_row_says_the_same_things(self):
        """A short row would be a silent AttributeError on the glass, not here."""
        for row in self.cities.rows:
            self.assertEqual(7, len(row), f"{row[:2]} is the wrong shape")
            name, country, lat, lon, zone, others, region = row
            self.assertTrue(name.strip())
            self.assertEqual(2, len(country))
            self.assertTrue(-90 <= lat <= 90, f"{name} is off the Earth")
            self.assertTrue(-180 <= lon <= 180, f"{name} is off the Earth")
            self.assertTrue(zone.strip(), f"{name} has no timezone")
            self.assertIsInstance(others, list)

    def test_every_timezone_is_one_python_knows(self):
        """The whole point of carrying them is the clock check, which needs them to resolve."""
        missing = no_timezone_database()
        if missing:
            self.skipTest(missing)
        from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
        bad = []
        for zone in sorted({row[4] for row in self.cities.rows}):
            try:
                ZoneInfo(zone)
            except (ZoneInfoNotFoundError, ValueError):
                bad.append(zone)
        self.assertEqual([], bad, "the mat carries timezones it cannot resolve")

    def test_the_places_this_mat_most_needs(self):
        for typed, want, country in (("bury", "Bury", "GB"), ("sydney", "Sydney", "AU"),
                                     ("makkah", "Makkah", "SA"), ("dhaka", "Dhaka", "BD"),
                                     ("lahore", "Lahore", "PK"), ("batley", "Batley", "GB")):
            with self.subTest(typed):
                hits = self.cities.search(typed)
                self.assertTrue(hits, f"{typed} finds nothing")
                self.assertEqual(want, hits[0].outward)
                self.assertEqual(country, hits[0].country)

    def test_a_name_people_type_finds_the_name_the_table_uses(self):
        """The canonical entry is "Makkah". Somebody typing "Mecca" must still get there.

        This is why alternate spellings are carried at all, and the first build got it
        wrong: it kept the six SHORTEST alternates, which gave airport codes and cut "Mecca"
        for being a letter longer than three spellings nobody uses.
        """
        self.assertEqual("Makkah", self.cities.search("mecca")[0].outward)
        self.assertEqual("Madinah", self.cities.search("medina")[0].outward)

    def test_every_spelling_carried_is_one_this_mat_can_actually_type(self):
        """What replaced a test that asked for something the mat cannot do.

        THE TEST THAT WAS HERE asserted that a mat whose interface is Urdu could be searched
        by somebody typing Urdu, and the build carried one name per script to satisfy it:
        42,124 names in Arabic, Bengali, Devanagari, Cyrillic and Han. It passed, and it was
        testing a feature no person could reach.

        `salaah/keys.py` is the only way text gets into that box -- the field is a QLabel, so
        there is no cursor, no physical keyboard and no input method -- and the keyboard
        offers a-z, digits and punctuation. Nobody can type an Urdu letter on this mat. The
        names also had no glyph in the fonts that ship, so the guard against shipping text
        that draws as empty boxes failed the moment those names arrived, which is how this
        was found: the two tests wanted opposite things and the unreachable one lost.

        So the rule is now the reachable one, and it is cheap to keep: every spelling carried
        is ASCII, which is exactly what the keyboard can produce. It also took a third off
        the file.

        IF THE KEYBOARD EVER LEARNS ANOTHER SCRIPT this test is the one to come back to, and
        the fonts have to be checked in the same breath.
        """
        strange = [(row[0], name) for row in self.cities.rows for name in row[5]
                   if not name.isascii()]
        self.assertFalse(strange[:8], "spellings carried that this mat's keyboard cannot type")
        self.assertGreater(sum(len(row[5]) for row in self.cities.rows), 50000,
                           "almost no spellings are carried, so this proved nothing")

    def test_accents_do_not_have_to_be_typed(self):
        """The mat's own keyboard has no easy way to make them."""
        hits = self.cities.search("malaga")
        self.assertEqual("Málaga", hits[0].outward)
        self.assertEqual("ES", hits[0].country, "the small Colombian one came first")

    def test_the_biggest_of_a_shared_name_is_offered_first(self):
        """Thirteen Springfields, and only one of them is likely to be meant.

        This failed once for a reason worth keeping: the build looked each population up by
        NAME, so every town sharing a name collapsed to whichever was written last, and the
        order among exactly the rows that needed ordering was arbitrary.
        """
        hits = self.cities.search("springfield")
        self.assertEqual("MO", hits[0].region, "the largest Springfield is not first")
        self.assertTrue(all(h.outward.startswith("Springfield") for h in hits[:3]))

    def test_a_region_is_shown_only_where_a_name_repeats(self):
        """Otherwise it is noise: the UK's code is ENG, and "Bury, ENG" helps nobody."""
        self.assertEqual("", self.cities.search("bury")[0].region)
        self.assertNotEqual("", self.cities.search("springfield")[0].region)
        shared = {}
        for row in self.cities.rows:
            shared.setdefault((row[0], row[1]), []).append(row[6])
        for (name, country), regions in shared.items():
            if len(regions) == 1:
                self.assertEqual("", regions[0],
                                 f"{name} is alone in {country} and still shows a region")

    def test_one_letter_is_not_a_search(self):
        """"b" would answer with a thousand towns, which is no answer at all."""
        self.assertEqual([], self.cities.search("b"))
        self.assertEqual([], self.cities.search(""))
        self.assertNotEqual([], self.cities.search("bu"))

    def test_it_offers_a_few_and_not_a_thousand(self):
        for typed in ("san", "new", "al", "bu"):
            with self.subTest(typed):
                self.assertLessEqual(len(self.cities.search(typed)), 8)

    def test_everything_offered_begins_with_what_was_typed(self):
        """Matching the MIDDLE of a name is the failure this stops.

        A sabotage that changed the search from "begins with" to "contains anywhere" went
        straight past every other test in this class, because the only thing they checked
        about an unfamiliar query was that no more than eight answers came back -- and eight
        irrelevant answers is still eight. Typing "or" would have offered Gloucester and
        York and Cordoba, which is a list nobody can use.

        A match may be on the town's own name or on one of its spellings, so both are
        allowed; what is not allowed is a match that starts somewhere in the middle of both.
        """
        from salaah.places import fold
        for typed in ("or", "ley", "ster", "ury", "ans"):
            with self.subTest(typed):
                want = fold(typed)
                for found in self.cities.search(typed):
                    row = next(r for r in self.cities.rows
                               if r[0] == found.outward and r[1] == found.country)
                    names = [fold(row[0])] + [fold(n) for n in row[5]]
                    self.assertTrue(
                        any(name.startswith(want) for name in names),
                        f"{found.outward} was offered for {typed!r} and begins with none "
                        f"of {names}")

    def test_a_postcode_is_still_a_postcode(self):
        """The whole design is one box that works out which kind of thing was typed."""
        from salaah.places import OUTWARD, Places, tidy
        places = Places(self.assets)
        self.assertIsNotNone(places.look_up("BL9"))
        self.assertIsNotNone(places.look_up("bl9 0ab"))
        # and no town can be mistaken for one: an outward code always has a digit in it
        for row in self.cities.rows[:4000]:
            self.assertIsNone(OUTWARD.match(tidy(row[0])),
                              f"the town {row[0]} would be read as a postcode")

    def test_a_town_knows_its_timezone_and_a_postcode_does_not_need_one(self):
        from salaah.places import Places
        self.assertTrue(self.cities.search("sydney")[0].is_a_town)
        self.assertEqual("Australia/Sydney", self.cities.search("sydney")[0].timezone)
        self.assertFalse(Places(self.assets).look_up("BL9").is_a_town)

    def test_the_clock_check_notices_a_mat_in_the_wrong_timezone(self):
        """The failure this exists to catch: a timetable eleven hours wrong, every day,
        with nothing on the screen looking broken."""
        missing = no_timezone_database()
        if missing:
            # Without the zone files clock_disagrees cannot resolve ANY zone, and an
            # unresolvable zone is deliberately not a complaint -- so this test would be
            # asserting that something it has disabled still works.
            self.skipTest(missing)
        from salaah.places import clock_disagrees
        import datetime
        here = datetime.datetime.now().astimezone().tzname()
        self.assertFalse(clock_disagrees(""), "no zone must never be a complaint")
        self.assertFalse(clock_disagrees("Nowhere/Invented"),
                         "an unknown zone is this mat's fault, not the family's")
        far = ["Pacific/Kiritimati", "Pacific/Niue", "Asia/Kathmandu"]
        self.assertTrue(any(clock_disagrees(zone) for zone in far),
                        f"no far-off zone disagreed with this machine's clock ({here})")

    def test_geonames_is_credited_with_its_licence(self):
        """CC BY 4.0 asks for the credit AND for the licence to be indicated."""
        from salaah import sources
        from salaah.quran import Quran
        rows = [c for c in sources.everything(self.assets, Quran(self.assets))
                if c.publisher == "GeoNames"]
        self.assertEqual(1, len(rows), "GeoNames is not credited on the Sources page")
        said = rows[0].line()
        self.assertIn("GeoNames", said)
        self.assertIn("CC BY 4.0", said)
        self.assertIn("creativecommons.org", said)

    def test_the_table_is_not_fetched_from_anywhere(self):
        """It is a snapshot. A mat with no network must still be able to find its town."""
        from pathlib import Path
        code = Path(__file__).resolve().parent.parent / "salaah"
        for py in code.rglob("*.py"):
            text = py.read_text(encoding="utf-8")
            self.assertNotIn("geonamescache", text,
                             f"{py.name} imports the build-time dataset at run time")
            self.assertNotIn("geonames.org/export", text)


class TheSourcesPageSaysWhoAndNotWhyTest(unittest.TestCase):
    """2.18: the credits line carries attribution, not the working out.

    Harry, reading the page on the mat: "there's a lot of information that is not relevant
    for user to see especially reasoning and internal thoughts. keep it simple, where it
    comes from, date, version number."

    He was reading my notes. A SOURCE.json `note` is a record for whoever next imports that
    text -- why it came through the API rather than an export, what was tried, what an
    earlier note got wrong -- and the French one had grown to nine lines that quoted an email
    and corrected itself in capitals. It belongs in the file and not on the glass.
    """

    def credit(self, **fields):
        from salaah.sources import Credit
        base = dict(what="French translation", translator="Muhammad Hamidullah",
                    publisher="Noble Qur'an Encyclopedia",
                    where="https://quranenc.com/en/browse/french_hameedullah")
        return Credit(**{**base, **fields})

    def test_it_says_who_the_version_the_date_and_the_address(self):
        said = self.credit(version="1.1.3", updated="2025-08-13").line()
        self.assertIn("Muhammad Hamidullah", said)
        self.assertIn("Noble Qur'an Encyclopedia", said)
        self.assertIn("version 1.1.3", said)
        self.assertIn("2025-08-13", said)
        self.assertIn("quranenc.com/en/browse/french_hameedullah", said)

    def test_the_working_out_never_reaches_the_line(self):
        """`via` and `note` are both records for the next importer, not for the reader."""
        said = self.credit(
            via="quranenc.com official API v1, captured 2026-11-07",
            note="Captured through their API v1 because QuranEnc publishes no export of this "
                 "edition. THE EARLIER NOTE REASONED FROM THE WRONG THING.").line()
        for leak in ("captured", "API v1", "EARLIER NOTE", "export", "official"):
            self.assertNotIn(leak, said, f"the credits line is explaining itself: {said!r}")

    def test_a_text_with_no_version_simply_does_not_claim_one(self):
        said = self.credit().line()
        self.assertNotIn("version", said)
        self.assertIn("Muhammad Hamidullah", said)
        self.assertIn("quranenc.com", said)

    def test_the_notes_are_still_in_the_files_where_they_belong(self):
        """Taking them off the page must not mean deleting them."""
        import json
        from pathlib import Path
        root = Path(__file__).resolve().parent.parent / "assets" / "content" / "quran"
        fr = json.loads((root / "fr" / "SOURCE.json").read_text(encoding="utf-8"))
        self.assertTrue(fr.get("note", "").strip(),
                        "the French provenance note has been deleted rather than hidden")
        self.assertIn("empty page", fr["note"],
                      "the note no longer records what was actually tried")

    def test_every_installed_text_still_names_somebody(self):
        """The attribution is the licence's requirement, so it cannot quietly go missing."""
        from pathlib import Path
        from salaah import sources
        from salaah.quran import Quran
        assets = Path(__file__).resolve().parent.parent / "assets"
        for credit in sources.everything(assets, Quran(assets)):
            with self.subTest(credit.what):
                said = credit.line()
                self.assertTrue(said.strip())
                self.assertNotEqual("source not recorded", said,
                                    f"{credit.what} names nobody")


class TheStepScreenAndTheReadingScreenAgreeTest(unittest.TestCase):
    """What a child prays and what a child reads are the same words, in all nine languages.

    They were not, for a long time, and for a reason: French and Urdu read Hamidullah and
    Maududi from quran-json, both translators dead well inside copyright, while their step
    screens used Kazimirski (1840) and Jalandhry (d. 1929), certainly out of it. Switching
    would have traded free text for probably-not-free. In 2.15 the reading screens moved onto
    quranenc.com under the permission Harry holds, the trade changed, and Harry asked for the
    two screens to be matched.

    The passage layout is written out here rather than imported from tools/retext_salaah_quran
    .py, because tools/ does not ship -- the mat has to be right without it.

    Ayat al-Kursi is not in this list on purpose. It is one verse the mat splits into nine
    lines, and cutting a translator's prose at nine places in a language nobody here reads is
    not quoting them. It stays a draft until somebody who reads the language does it.
    """

    LANGS = ("en", "fr", "ur", "es", "zh", "hi", "ru", "pt", "bn")
    BASMALA = (1, 1)
    PASSAGES = {
        "fatiha":  [(1, n) for n in range(1, 8)],
        "kawthar": [BASMALA] + [(108, n) for n in range(1, 4)],
        "ikhlas":  [BASMALA] + [(112, n) for n in range(1, 5)],
        "falaq":   [BASMALA] + [(113, n) for n in range(1, 6)],
        "nas":     [BASMALA] + [(114, n) for n in range(1, 7)],
    }

    def setUp(self):
        from pathlib import Path
        self.assets = Path(__file__).resolve().parent.parent / "assets"

    def reading(self, lang, surah):
        import json
        from salaah.quran import as_shown
        rows = json.loads((self.assets / "content" / "quran" / lang / f"{surah}.json")
                          .read_text(encoding="utf-8"))
        return {r["n"]: as_shown(r["text"], r["n"]) for r in rows}

    def steps(self, lang):
        import json
        return json.loads((self.assets / "content" / "translations" / f"{lang}.json")
                          .read_text(encoding="utf-8"))

    def test_every_quranic_passage_matches_the_reading_screen_word_for_word(self):
        for lang in self.LANGS:
            doc = self.steps(lang)
            for name, refs in self.PASSAGES.items():
                with self.subTest(f"{lang}.{name}"):
                    want = [self.reading(lang, surah)[verse] for surah, verse in refs]
                    self.assertEqual(want, doc["lines"].get(name),
                                     f"{lang} {name} does not say what the reading screen says")

    def test_each_passage_still_pairs_line_for_line_with_the_arabic(self):
        """The thing that breaks first if a translation is rebuilt carelessly.

        The step screen draws one line of translation against one line of Arabic. A passage
        that gains or loses a line does not look wrong in the file, it looks wrong on the
        glass, with a child reading the wrong line against the posture they are in.
        """
        import json
        arabic = json.loads((self.assets / "content" / "core" / "arabic.json")
                            .read_text(encoding="utf-8"))["text"]
        for lang in self.LANGS:
            doc = self.steps(lang)
            for name in self.PASSAGES:
                with self.subTest(f"{lang}.{name}"):
                    self.assertEqual(len(arabic[name]), len(doc["lines"][name]),
                                     f"{lang} {name} no longer pairs with the Arabic")

    def test_the_passage_says_which_translator_it_came_from(self):
        for lang in self.LANGS:
            for name in self.PASSAGES:
                with self.subTest(f"{lang}.{name}"):
                    said = self.steps(lang).get("sources", {}).get(name, "")
                    self.assertIn("quranenc.com", said,
                                  f"{lang} {name} does not name where it came from")
                    self.assertNotIn("draft", said.lower(),
                                     f"{lang} {name} is still described as a draft")

    def test_ayat_al_kursi_is_still_a_draft_and_still_says_so(self):
        """The one passage deliberately left, and the test that stops it being tidied away."""
        for lang in self.LANGS:
            with self.subTest(lang):
                said = self.steps(lang).get("sources", {}).get("ayat_kursi", "")
                self.assertNotIn("quranenc.com", said,
                                 f"{lang} ayat_kursi has been cut from a published "
                                 f"translation at this mat's nine line breaks")


class WordTimesTest(unittest.TestCase):
    """Which word is sounding, and the twelve verses where we must not guess."""

    # Worked out in this conversation by comparing quran-align's word counts with our own
    # Arabic, verse by verse. If this list changes, the text or the timings changed under us.
    WHOLE = [(2, 72), (2, 181), (8, 6), (10, 1), (13, 1), (13, 37),
             (15, 7), (27, 20), (36, 22), (37, 164), (41, 47), (50, 34)]

    def times(self):
        from pathlib import Path
        from salaah.recite import WordTimes
        return WordTimes(Path(__file__).resolve().parent.parent / "assets")

    def test_the_timings_are_on_the_mat(self):
        self.assertTrue(self.times().there)

    def test_every_surah_has_timings(self):
        t = self.times()
        for surah in range(1, 115):
            self.assertTrue(t.known(surah), f"surah {surah} has no timings")

    def test_the_right_word_is_lit_at_the_right_moment(self):
        t = self.times()
        words = t.words(1, 1)
        self.assertTrue(words, "al-Fatihah's first verse should have word timings")
        for start_word, _end, start_ms, end_ms in words:
            middle = (start_ms + end_ms) / 2000.0
            self.assertEqual(start_word, t.word_at(1, 1, middle),
                             f"the word starting at {start_ms}ms was not lit in its own middle")

    def test_nothing_is_lit_before_the_first_word_or_after_the_last(self):
        t = self.times()
        words = t.words(1, 1)
        self.assertIsNone(t.word_at(1, 1, (words[0][2] - 20) / 1000.0))
        self.assertIsNone(t.word_at(1, 1, words[-1][3] / 1000.0 + 5))

    def test_the_twelve_verses_we_cannot_be_sure_of_are_marked(self):
        """quran-align counts words by splitting Tanzil's text; our Arabic is quranenc's. In
        twelve verses the two split a word differently, and lighting a word there would light
        the wrong one -- so no word is lit in those twelve."""
        t = self.times()
        for surah, verse in self.WHOLE:
            self.assertTrue(t.whole_only(surah, verse), f"{surah}:{verse} should be marked")
            self.assertEqual([], t.words(surah, verse),
                             f"{surah}:{verse} must carry no word timings at all")

    def test_nothing_else_is_marked(self):
        import json
        from pathlib import Path
        root = Path(__file__).resolve().parent.parent / "assets" / "content" / "quran" / "timings"
        marked = []
        for surah in range(1, 115):
            spot = json.loads((root / f"{surah}.json").read_text(encoding="utf-8"))
            marked.extend((surah, v) for v in spot.get("whole", []))
        self.assertEqual(sorted(self.WHOLE), sorted(marked))

    def test_every_verse_with_timings_has_one_per_word_of_our_own_arabic(self):
        """The check that makes the highlight safe, run against what actually ships: for every
        verse we will light word by word, the timings must account for exactly as many words as
        we are going to draw. This is the same comparison the builder makes, done again on the
        built files, so a builder bug cannot hide behind itself."""
        import json
        from pathlib import Path
        root = Path(__file__).resolve().parent.parent / "assets" / "content" / "quran"
        wrong, checked = [], 0
        for surah in range(1, 115):
            arabic = {int(v["n"]): len(v["text"].split())
                      for v in json.loads((root / "ar" / f"{surah}.json")
                                          .read_text(encoding="utf-8"))}
            spot = json.loads((root / "timings" / f"{surah}.json").read_text(encoding="utf-8"))
            for verse, words in spot.get("words", {}).items():
                checked += 1
                if max(w[1] for w in words) != arabic[int(verse)]:
                    wrong.append(f"{surah}:{verse}")
        self.assertEqual([], wrong)
        self.assertEqual(6224, checked, "6224 verses should be safe for word-by-word")

    def test_timings_never_run_backwards(self):
        import json
        from pathlib import Path
        root = Path(__file__).resolve().parent.parent / "assets" / "content" / "quran" / "timings"
        for surah in range(1, 115):
            spot = json.loads((root / f"{surah}.json").read_text(encoding="utf-8"))
            for verse, words in spot.get("words", {}).items():
                last = -1
                for _ws, _we, start, end in words:
                    self.assertLess(start, end, f"{surah}:{verse} has a word of no length")
                    self.assertGreaterEqual(start, last, f"{surah}:{verse} goes backwards")
                    last = start

    def test_a_mat_with_no_timings_asks_for_nothing_and_crashes_nowhere(self):
        import tempfile
        from pathlib import Path
        from salaah.recite import WordTimes
        with tempfile.TemporaryDirectory() as room:
            t = WordTimes(Path(room))
            self.assertFalse(t.there)
            self.assertFalse(t.known(1))
            self.assertEqual([], t.words(1, 1))
            self.assertIsNone(t.word_at(1, 1, 0.5))
            self.assertFalse(t.whole_only(1, 1))


class DuaCategoriesTest(unittest.TestCase):
    """The seventeen kinds of du'a: the drawing, the filing and the words for them."""

    def setUp(self):
        from salaah.duamenu import CATEGORIES
        self.cats = CATEGORIES
        # Seventeen since 2.80: the eighteenth square, the six kalima, was not a kind of du'a and
        # has moved to the Knowledge menu. Every tile left is a kind, so every test about what
        # is behind a kind applies to all of them.
        self.kinds = tuple(CATEGORIES)
        self.assets = Path(__file__).resolve().parent.parent / "assets"

    def duas(self):
        import json
        return json.loads((self.assets / "content" / "duas" / "duas.json")
                          .read_text(encoding="utf-8"))["items"]

    def test_every_category_has_a_tile_drawn_for_it(self):
        for cat in self.cats:
            picture = self.assets / "duas-menu" / f"{cat}.png"
            self.assertTrue(picture.is_file(), f"nothing drawn for {cat}")

    def test_no_tile_is_drawn_that_the_menu_has_no_place_for(self):
        """A picture left over from an older cut would never be shown and would quietly rot."""
        drawn = {p.stem for p in (self.assets / "duas-menu").glob("*.png")}
        self.assertEqual(set(self.cats), drawn)

    def test_every_dua_is_filed_under_a_category_that_exists(self):
        for d in self.duas():
            self.assertTrue(d.get("cats"), f"{d['key']} is filed nowhere")
            for cat in d["cats"]:
                self.assertIn(cat, self.cats, f"{d['key']} is filed under {cat!r}")

    def test_every_kind_has_at_least_three_duas_behind_it(self):
        """Three, not two. Two are shown at a time, so a kind holding exactly two shows the
        same pair on every visit and the shuffling has nothing to work with."""
        import collections
        how_many = collections.Counter(c for d in self.duas() for c in d["cats"])
        thin = {c: how_many[c] for c in self.kinds if how_many[c] < 3}
        self.assertEqual({}, thin, f"these kinds have fewer than three: {thin}")

    def test_the_hadith_duas_carry_their_source_and_are_marked_unchecked(self):
        """The Arabic was lifted from two corpora and nothing was typed from memory, but no
        reviewer has been through the English or the filing. The file must say so."""
        import json
        whole = json.loads((self.assets / "content" / "duas" / "duas.json")
                           .read_text(encoding="utf-8"))
        self.assertFalse(whole["reviewed"], "the du'as are marked as checked, and they are not")
        from_hadith = [d for d in self.duas() if d.get("from") == "hadith"]
        self.assertGreaterEqual(len(from_hadith), 20)
        for d in from_hadith:
            self.assertTrue(d.get("ref", "").strip(), f"{d['key']} does not say where it is from")
            self.assertTrue(d.get("arabic", "").strip(), f"{d['key']} has no Arabic")

    def test_every_pack_can_name_every_category(self):
        """A category with no word for it would head its screen with a blank."""
        packs = available_packs(self.assets)
        self.assertGreaterEqual(len(packs), 6, "the packs did not load")
        for lang, pack in full_packs(packs).items():
            for cat in self.kinds:
                said = pack.ui.get(f"dua.{cat}", "")
                self.assertTrue(said.strip(), f"{lang} cannot name {cat}")

    def test_the_names_are_that_language_and_not_a_copy_of_the_english(self):
        """A pack filled in by copying the English would pass the test above and tell a Urdu
        reader nothing. The five other packs must differ from English somewhere."""
        packs = available_packs(self.assets)
        english = packs["en"]
        for lang, pack in full_packs(packs).items():
            if lang == "en":
                continue
            same = [c for c in self.cats
                    if pack.ui.get(f"dua.{c}") == english.ui.get(f"dua.{c}")]
            self.assertLess(len(same), len(self.cats) // 2,
                            f"{lang} is mostly the English words: {same}")


class RecutArtworkTest(unittest.TestCase):
    """Every mosque on the mat, cut to the shape of the screen it fills.

    A drawing of the wrong shape is not clipped or stretched -- MosqueScreen scales it to fit --
    so it goes wrong quietly, as a bar of bare paper down one side. On these drawings that
    reads as the white ground stopping short of the edges with the palm trees standing on the
    end of it, which is how it was noticed when Harry's new ones came in at 1227 by 733.

    IT USED TO ASK FOR ONE SHAPE, 1920/1008, and that number went stale under it. The mat has
    two screens and they leave different room: 1008 tall at 1080p, where the strip is 72, and
    1080 on Harry's own 1920x1200, where banner_height takes the extra 120 precisely so that a
    16:9 drawing fills what is left exactly. No drawing can be both shapes, so demanding one of
    them was demanding that the artwork fit the bench rather than the mat -- which is the same
    fault as the prayer strip that was forty pixels short at 2.40, and it would have failed the
    2.41 mosque for being the RIGHT shape for the screen it is going on.

    So this asks the thing that actually goes wrong instead. A gutter appears on whichever pair
    of sides the drawing is short of; it is bare paper; and it is invisible where the drawing's
    own edge there is sky, because the sky is bare paper too. What must not happen is a gutter
    beside an edge the building reaches.
    """

    def setUp(self):
        self.assets = Path(__file__).resolve().parent.parent / "assets"

    # The screens the mat has, as the picture area each leaves under its own strip. Checked
    # against the real banner_height by test_ui's ScreensTheMatHasTest, so these two pairs are
    # measured rather than remembered.
    SCREENS = ((1920, 1008), (1920, 1080))

    @property
    def folders(self):
        # "welcome" was on this list until 1.76. The front door is one picture now rather than
        # a mosque with a sky behind it, and it has no mosque.json to be the shape of anything.
        return ["mosque", "kalima"] + [f"prayers/{p}" for p in PRAYERS]

    def described(self, folder):
        import json
        return json.loads((self.assets / folder / "mosque.json").read_text(encoding="utf-8"))

    def test_no_gutter_falls_beside_an_edge_the_building_reaches(self):
        import numpy as np
        from PIL import Image
        for folder in self.folders:
            wide, tall = self.described(folder)["size"]
            alpha = np.asarray(Image.open(self.assets / folder / "mosque.png")
                               .convert("RGBA"))[:, :, 3]
            edges = {"left": alpha[:, 0], "right": alpha[:, -1],
                     "top": alpha[0], "bottom": alpha[-1]}
            for room_w, room_h in self.SCREENS:
                # KeepAspectRatio: the drawing is scaled until one side fits, and the gutter is
                # what is left over on the other.
                scale = min(room_w / wide, room_h / tall)
                spare = {"left": room_w - wide * scale, "right": room_w - wide * scale,
                         "top": room_h - tall * scale, "bottom": room_h - tall * scale}
                for side, gap in spare.items():
                    if gap < 4:                      # under two pixels a side: nothing to see
                        continue
                    opaque = float((edges[side] > 40).mean())
                    with self.subTest(folder=folder, screen=f"{room_w}x{room_h}", side=side):
                        self.assertLess(opaque, 0.01,
                                        f"{folder} on a {room_w}x{room_h} screen leaves "
                                        f"{gap/2:.0f}px of bare paper at the {side}, and "
                                        f"{opaque:.0%} of that edge is building")

    def test_what_the_file_says_is_the_size_of_the_picture(self):
        from salaah.qt import QtGui
        for folder in self.folders:
            said = self.described(folder)["size"]
            image = QtGui.QImage(str(self.assets / folder / "mosque.png"))
            self.assertEqual(said, [image.width(), image.height()],
                             f"{folder}: the file and the picture disagree")

    def test_no_dead_sky_is_left_above_the_drawing(self):
        from salaah.qt import QtGui
        for folder in ("mosque", "kalima"):
            image = QtGui.QImage(str(self.assets / folder / "mosque.png"))
            top = next((y for y in range(image.height())
                        if any(image.pixelColor(x, y).alpha() > 40
                               for x in range(0, image.width(), 5))), None)
            self.assertIsNotNone(top, f"{folder} is empty")
            # CHANGED IN 1.63 for the same reason the front door's did in 1.62: the gap above
            # the building is not dead any more. It is the sky the app paints the sun, the
            # moon, the stars and the birds into, so what matters is that it is SEE-THROUGH
            # all the way across rather than that there is none of it.
            for y in range(0, top, max(1, top // 8) if top else 1):
                clear = all(image.pixelColor(x, y).alpha() == 0
                            for x in range(0, image.width(), 5))
                self.assertTrue(clear, f"{folder}: row {y} above the building is not sky")
            self.assertLess(top, image.height() * 0.30,
                            f"{folder}: {top}px above the drawing is more sky than building")

    def test_every_box_still_sits_inside_the_picture(self):
        """The boxes were measured on the taller canvas. Crop and forget to move them and an
        arch lights up somewhere the drawing no longer is."""
        for folder in ("mosque", "kalima"):
            said = self.described(folder)
            wide, tall = said["size"]
            boxes = [a["box"] for a in said["arches"].values()]
            boxes.append(said["clock"]["box"])
            boxes.extend(said["minarets"].values())
            for box in boxes:
                x0, y0, x1, y1 = box
                self.assertTrue(0 <= y0 < y1 <= tall and 0 <= x0 < x1 <= wide,
                                f"{folder}: {box} is off a {wide}x{tall} picture")

    def test_each_arch_box_is_over_the_arch_it_names(self):
        """The real check: not that the boxes are inside the picture, but that what is under
        one is the arch it belongs to.

        CHANGED IN 1.63: it used to ask for a LIGHT panel. The six-kalima drawing is an outline
        with white insides and still is; Harry's new main page draws its arches as solid dark
        shapes with the words knocked out of them, so asking for light there would be asking
        it to be the old picture. What both have in common is that the box is over something
        the building encloses -- drawing, not sky -- and that is what is asked for now.
        """
        from salaah.qt import QtGui
        for folder in ("mosque", "kalima"):
            image = QtGui.QImage(str(self.assets / folder / "mosque.png"))
            for name, arch in self.described(folder)["arches"].items():
                x0, y0, x1, y1 = arch["box"]
                solid = total = 0
                for y in range(y0, y1, 4):
                    for x in range(x0, x1, 4):
                        total += 1
                        solid += image.pixelColor(x, y).alpha() > 40
                self.assertGreater(solid / total, 0.80,
                                   f"{folder}/{name}: the box is mostly sky, not an arch")


class HighLatitudeTest(unittest.TestCase):
    """Fajr and Isha in the weeks when it never gets dark enough for them to have a moment.

    At Bury the sun only reaches about 13 degrees below the horizon at midsummer, and Fajr is
    defined at 18. The sums are right to return nothing; a mat blank for eleven weeks a year is
    still no use. Aqrab al-Ayyam holds the times from the nearest date that did have them.
    """

    BURY = None

    def setUp(self):
        from salaah.prayer_times import Place
        self.BURY = Place(53.5933, -2.2966, "Bury")
        self.MAKKAH = Place(21.42, 39.83, "Makkah")

    def days(self, year=2026):
        from datetime import date, timedelta
        d, out = date(year, 1, 1), []
        while d <= date(year, 12, 31):
            out.append(d)
            d += timedelta(days=1)
        return out

    def test_without_the_rule_bury_really_does_go_blank(self):
        """The problem this exists for. If this ever stops being true the rule is moot and the
        rest of these tests would be passing over nothing."""
        from salaah.prayer_times import times_for
        blank = [d for d in self.days()
                 if times_for(d, self.BURY, high_latitude="none")["fajr"] is None]
        self.assertGreater(len(blank), 30, "Bury should lose Fajr for weeks in summer")
        self.assertTrue(all(d.month in (5, 6, 7) for d in blank),
                        "the blank days should all be in the summer")

    def test_with_the_rule_no_day_of_the_year_is_blank(self):
        from salaah.prayer_times import times_for
        for d in self.days():
            got = times_for(d, self.BURY)
            for which in ("fajr", "isha"):
                self.assertIsNotNone(got[which], f"{d} has no {which}")

    def test_the_borrowed_time_is_the_nearest_days_and_not_invented(self):
        """Not just 'a time appeared'. The time shown on a blank day must be exactly the time
        the nearest dated day really has -- checked by working that day out separately."""
        from datetime import date
        from salaah.prayer_times import times_for, nearest_day_with, local_utc_offset
        for d in (date(2026, 6, 1), date(2026, 6, 21), date(2026, 7, 20)):
            offset = local_utc_offset(d)
            shown = times_for(d, self.BURY)
            for which in ("fajr", "isha"):
                found = nearest_day_with(d, self.BURY, "hanafi", offset, which)
                self.assertIsNotNone(found, f"nothing found for {which} on {d}")
                _value, borrowed = found
                real = times_for(borrowed, self.BURY, utc_offset_hours=offset,
                                 high_latitude="none")[which]
                self.assertIsNotNone(real, f"{borrowed} was borrowed from but has no {which}")
                self.assertEqual(real, shown[which],
                                 f"{d} shows {shown[which]} for {which}, but {borrowed} "
                                 f"really has {real}")

    def test_it_borrows_from_the_nearest_side_not_always_backwards(self):
        """Late July is closer to the far edge of the gap than the near one. Always searching
        backwards would hold May's times into August, which is a different method."""
        from datetime import date
        from salaah.prayer_times import nearest_day_with, local_utc_offset
        early, late = date(2026, 5, 20), date(2026, 7, 24)
        got_early = nearest_day_with(early, self.BURY, "hanafi", local_utc_offset(early), "fajr")
        got_late = nearest_day_with(late, self.BURY, "hanafi", local_utc_offset(late), "fajr")
        self.assertLess(got_early[1], early, "the May day should borrow from before it")
        self.assertGreater(got_late[1], late, "the July day should borrow from after it")

    def test_the_rule_changes_nothing_where_it_is_not_needed(self):
        """Makkah never loses a prayer, and Bury outside the summer does not either. The rule
        must not touch a day that has its own time -- a rule that quietly rewrote every day
        would pass every test above."""
        from salaah.prayer_times import times_for
        for place in (self.MAKKAH, self.BURY):
            same = 0
            for d in self.days():
                plain = times_for(d, place, high_latitude="none")
                ruled = times_for(d, place)
                for which, value in plain.items():
                    if value is not None:
                        self.assertEqual(value, ruled[which],
                                         f"{place.name} {d}: the rule moved {which}")
                        same += 1
            self.assertGreater(same, 2000, "hardly anything was compared")

    def test_none_leaves_it_exactly_as_it_was(self):
        from salaah.prayer_times import times_for
        blank = [d for d in self.days()
                 if times_for(d, self.BURY, high_latitude="none")["isha"] is None]
        self.assertTrue(blank, "the setting is not doing anything to test")

    def test_the_setting_is_what_decides_it(self):
        """The mat must read the setting rather than the rule being welded on."""
        from datetime import date
        from salaah.prayer_times import times_for, HIGH_LATITUDE
        midsummer = date(2026, 6, 21)
        self.assertEqual(("none", "nearest_day"), HIGH_LATITUDE)
        self.assertIsNone(times_for(midsummer, self.BURY, high_latitude="none")["fajr"])
        self.assertIsNotNone(times_for(midsummer, self.BURY, high_latitude="nearest_day")["fajr"])

    def test_it_gives_up_rather_than_searching_for_ever(self):
        """Inside the Arctic circle there may be no such night at all. It must stop and say
        nothing rather than spin, and nothing is the honest answer there."""
        from datetime import date
        from salaah.prayer_times import times_for, Place
        pole = Place(89.0, 0.0, "the pole")
        got = times_for(date(2026, 6, 21), pole)
        self.assertIsNone(got["fajr"], "it invented a Fajr at the north pole")


class WifiTest(unittest.TestCase):
    """Joining a network, tested against recorded nmcli output on a machine with no wifi.

    Everything goes through a runner that can be swapped, so the real nmcli is never needed.
    The recordings below are what Harry's mat actually printed, including its own network
    appearing five times.
    """

    # straight from the mat: one network, five access points, one of them weak
    REAL_SCAN = ("NOVA_26DU_A2:95:WPA2\n"
                 "NOVA_26DU_A2:95:WPA2\n"
                 "NOVA_26DU_A2:89:WPA2\n"
                 "NOVA_26DU_A2:77:WPA2\n"
                 "NOVA_26DU_A2:64:WPA2\n")
    REAL_CONNECTIONS = ("NOVA_26DU_A2:802-11-wireless\n"
                        "lo:loopback\n"
                        "Wired connection 1:802-3-ethernet\n")

    def wifi(self, replies, online=True):
        """A Wifi whose nmcli is a lookup table, and a note of what was asked."""
        from salaah.network import Wifi
        asked = []

        def runner(args, timeout=None):
            asked.append(list(args))
            for match, answer in replies:
                if all(m in args for m in match):
                    return answer
            return 1, "", "unexpected"

        w = Wifi(runner=runner, resolver=lambda name=None: online)
        w.asked = asked
        return w

    def test_the_same_network_seen_five_times_is_listed_once(self):
        w = self.wifi([(["wifi", "list"], (0, self.REAL_SCAN, "")),
                       (["connection", "show"], (0, self.REAL_CONNECTIONS, ""))])
        found = w.scan()
        self.assertEqual(1, len(found), f"listed {[n.name for n in found]}")
        self.assertEqual("NOVA_26DU_A2", found[0].name)
        self.assertEqual(95, found[0].strength, "the strongest of the five should be kept")

    def test_a_saved_network_is_marked_as_known(self):
        w = self.wifi([(["wifi", "list"], (0, self.REAL_SCAN, "")),
                       (["connection", "show"], (0, self.REAL_CONNECTIONS, ""))])
        self.assertTrue(w.scan()[0].known, "the mat has joined this one before")

    def test_a_network_it_has_never_seen_is_not_marked_known(self):
        w = self.wifi([(["wifi", "list"], (0, "SomeCafe:70:WPA2\n", "")),
                       (["connection", "show"], (0, self.REAL_CONNECTIONS, ""))])
        self.assertFalse(w.scan()[0].known)

    def test_networks_come_back_strongest_first(self):
        scan = "Weak:20:WPA2\nStrong:90:WPA2\nMiddling:55:WPA2\n"
        w = self.wifi([(["wifi", "list"], (0, scan, "")),
                       (["connection", "show"], (0, "", ""))])
        self.assertEqual(["Strong", "Middling", "Weak"], [n.name for n in w.scan()])

    def test_an_open_network_is_not_marked_secured(self):
        scan = "Free Wifi:60:\nLocked:60:WPA2\n"
        w = self.wifi([(["wifi", "list"], (0, scan, "")),
                       (["connection", "show"], (0, "", ""))])
        got = {n.name: n.secured for n in w.scan()}
        self.assertFalse(got["Free Wifi"])
        self.assertTrue(got["Locked"])

    def test_a_nameless_hidden_network_is_left_out(self):
        """It has nothing to show on a row and nothing to tap."""
        scan = ":80:WPA2\nReal:60:WPA2\n"
        w = self.wifi([(["wifi", "list"], (0, scan, "")),
                       (["connection", "show"], (0, "", ""))])
        self.assertEqual(["Real"], [n.name for n in w.scan()])

    def test_a_name_with_a_colon_in_it_survives(self):
        r"""nmcli -t escapes them as \:. Splitting on every colon turns one network into two
        pieces of nonsense."""
        w = self.wifi([(["wifi", "list"], (0, "Joe\\: Wifi:70:WPA2\n", "")),
                       (["connection", "show"], (0, "", ""))])
        found = w.scan()
        self.assertEqual(1, len(found))
        self.assertEqual("Joe: Wifi", found[0].name)
        self.assertEqual(70, found[0].strength)

    def test_bars_run_from_nought_to_four(self):
        from salaah.network import Network
        got = [Network("x", s, True).bars for s in (0, 10, 40, 60, 95)]
        self.assertEqual([0, 1, 2, 3, 4], got)

    def test_joining_says_yes_only_when_a_name_really_resolves(self):
        """The evening this was written for: nmcli happy, mat still unable to reach anything."""
        w = self.wifi([(["connect"], (0, "successfully activated", "")),
                       (["--active"], (0, "", ""))], online=False)
        joined, why = w.join("NOVA_26DU_A2", "hunter2")
        self.assertFalse(joined, "it called a network with no internet a success")
        self.assertEqual("no_internet", why)

    def test_joining_says_yes_when_it_does_resolve(self):
        w = self.wifi([(["connect"], (0, "successfully activated", "")),
                       (["--active"], (0, "", ""))], online=True)
        joined, why = w.join("NOVA_26DU_A2", "hunter2")
        self.assertTrue(joined, why)
        self.assertEqual("", why)

    def test_a_wrong_password_is_told_apart_from_being_out_of_range(self):
        bad = self.wifi([(["connect"], (4, "", "Error: Secrets were required, but not provided")),
                         (["--active"], (0, "", ""))])
        self.assertEqual("password", bad.join("Net", "wrong")[1])
        far = self.wifi([(["connect"], (10, "", "Error: No network with SSID 'Net' found.")),
                         (["--active"], (0, "", ""))])
        self.assertEqual("range", far.join("Net", "x")[1])

    def test_a_failed_attempt_puts_the_old_network_back(self):
        """A typo in the kitchen must not cost somebody the network they were already on."""
        w = self.wifi([(["--active"], (0, "NOVA_26DU_A2:802-11-wireless:wlan0\n", "")),
                       (["connect"], (4, "", "Error: Secrets were required, but not provided")),
                       (["connection", "up"], (0, "", ""))])
        joined, why = w.join("SomeCafe", "wrong")
        self.assertFalse(joined)
        self.assertEqual("password", why)
        put_back = [a for a in w.asked if a[:2] == ["connection", "up"]]
        self.assertEqual([["connection", "up", "NOVA_26DU_A2"]], put_back,
                         "the network that was in use was not restored")

    def test_it_does_not_bother_restoring_the_one_it_was_already_on(self):
        w = self.wifi([(["--active"], (0, "NOVA_26DU_A2:802-11-wireless:wlan0\n", "")),
                       (["connect"], (4, "", "Error: Secrets were required")),
                       (["connection", "up"], (0, "", ""))])
        w.join("NOVA_26DU_A2", "wrong")
        self.assertEqual([], [a for a in w.asked if a[:2] == ["connection", "up"]])

    def test_the_password_is_never_put_in_the_failure_message(self):
        w = self.wifi([(["connect"], (4, "", "Error: Secrets were required for 'hunter2'")),
                       (["--active"], (0, "", ""))])
        _joined, why = w.join("Net", "hunter2")
        self.assertNotIn("hunter2", why, "the password leaked into what gets shown")

    def test_a_mat_with_no_wifi_card_is_not_offered_the_screen(self):
        none = self.wifi([(["device", "status"], (0, "ethernet\nloopback\n", ""))])
        self.assertFalse(none.there())
        some = self.wifi([(["device", "status"], (0, "wifi\nethernet\nloopback\n", ""))])
        self.assertTrue(some.there())

    def test_nmcli_missing_altogether_is_a_refusal_not_a_crash(self):
        w = self.wifi([([], (127, "", "nmcli is not installed"))])
        self.assertEqual([], w.scan())
        self.assertFalse(w.there())
        self.assertEqual("missing", w.join("Net", "x")[1])


class BluetoothTest(unittest.TestCase):
    """Pairing a speaker, tested against recorded bluetoothctl output on a machine with no
    Bluetooth adapter, no BlueZ and no sound card.

    The recordings below are what Harry's mat actually printed on 14 October 2026, including
    the ring it already knows about and the speaker he connected by hand. Everything goes
    through a runner that can be swapped, so real bluetoothctl is never needed.
    """

    # Straight from the mat, trimmed to the lines that are read -- with the ADDRESSES
    # REPLACED BY PLACEHOLDERS, which is not tidiness. This repository is public, and a
    # Bluetooth address ties it to a particular piece of hardware in a particular child's
    # bedroom. It is not a secret -- anything in radio range can see it -- but publishing it
    # is a choice, and there is nothing here that a real one does better than a fake one.
    # The shape is what these tests parse; the digits are decoration.
    #
    # Harry agreed to this on 3 December 2026, after the release screen flagged the two that
    # had been sitting here since 2.4x. Paste a fresh capture in and
    # NoRealAddressesInThePublicRepoTest will catch it.
    REAL_SHOW = ("Controller AA:BB:CC:00:00:01 (public)\n"
                 "\tName: mysalaah\n"
                 "\tAlias: mysalaah\n"
                 "\tPowered: yes\n"
                 "\tPowerState: on\n"
                 "\tDiscoverable: no\n"
                 "\tPairable: yes\n"
                 "\tUUID: Audio Sink                (0000110b-0000-1000-8000-00805f9b34fb)\n"
                 "\tUUID: Audio Source              (0000110a-0000-1000-8000-00805f9b34fb)\n"
                 "\tRoles: central\n"
                 "\tRoles: peripheral\n")

    # the ring: the one device the mat knew about before any of this
    RING = ("Device AA:BB:CC:00:00:02 (public)\n"
            "\tName: ATG-SJL\n"
            "\tAlias: ATG-SJL\n"
            "\tClass: 0x00000540\n"
            "\tIcon: input-keyboard\n"
            "\tPaired: yes\n"
            "\tBonded: yes\n"
            "\tTrusted: yes\n"
            "\tConnected: yes\n"
            "\tUUID: Human Interface Device    (00001124-0000-1000-8000-00805f9b34fb)\n")

    SPEAKER = ("Device 11:22:33:44:55:66 (public)\n"
               "\tName: XinYi\n"
               "\tAlias: XinYi\n"
               "\tClass: 0x00240414\n"
               "\tIcon: audio-card\n"
               "\tPaired: yes\n"
               "\tBonded: yes\n"
               "\tTrusted: yes\n"
               "\tConnected: yes\n"
               "\tUUID: Audio Sink                (0000110b-0000-1000-8000-00805f9b34fb)\n"
               "\tUUID: A/V Remote Control        (0000110e-0000-1000-8000-00805f9b34fb)\n")

    # what wpctl printed with the speaker connected -- the star had moved to it on its own,
    # which is the measurement that settled whether the app has to route audio. It does not.
    REAL_WPCTL = (
        "Audio\n"
        " ├─ Devices:\n"
        " │      48. Built-in Audio                      [alsa]\n"
        " │  \n"
        " ├─ Sinks:\n"
        " │      35. Built-in Audio Digital Stereo (HDMI) [vol: 1.00]\n"
        " │      56. Built-in Audio Digital Stereo (HDMI) [vol: 0.95]\n"
        " │  *   79. XinYi                               [vol: 0.40]\n"
        " │  \n"
        " ├─ Sources:\n"
        " │  \n"
        "Video\n"
        " ├─ Sinks:\n"
        " │  *   12. A Camera Somewhere                  [vol: 1.00]\n")

    SCAN = ("Discovery started\n"
            "[CHG] Controller AA:BB:CC:00:00:01 Discovering: yes\n"
            "[NEW] Device 11:22:33:44:55:66 XinYi\n"
            "[CHG] Device 11:22:33:44:55:66 RSSI: -47\n"
            "[CHG] Device 11:22:33:44:55:66 Class: 0x00240414\n"
            "[CHG] Device 11:22:33:44:55:66 Icon: audio-card\n"
            "[NEW] Device AA:BB:CC:DD:EE:FF AA-BB-CC-DD-EE-FF\n"
            "[CHG] Device AA:BB:CC:DD:EE:FF RSSI: -88\n"
            "[NEW] Device AA:BB:CC:77:88:99 Harry's Phone\n"
            "[CHG] Device AA:BB:CC:77:88:99 Class: 0x005a020c\n"
            "[CHG] Device AA:BB:CC:77:88:99 RSSI: -55\n")

    def sound(self, replies, wpctl=""):
        """A Sound whose bluetoothctl is a lookup table, and a note of what was asked."""
        from salaah.bluetooth import Sound
        asked = []

        def runner(args, timeout=None):
            asked.append(list(args))
            for match, answer in replies:
                if all(m in args for m in match):
                    return answer
            return 1, "", "unexpected"

        s = Sound(runner=runner, outputs=lambda a, timeout=None: (0, wpctl, ""))
        s.asked = asked
        return s

    def both(self):
        """The mat as it stood with the speaker connected: the ring and the speaker."""
        return self.sound([
            (["show"], (0, self.REAL_SHOW, "")),
            (["devices", "Connected"],
             (0, "Device AA:BB:CC:00:00:02 ATG-SJL\nDevice 11:22:33:44:55:66 XinYi\n", "")),
            (["devices"],
             (0, "Device AA:BB:CC:00:00:02 ATG-SJL\nDevice 11:22:33:44:55:66 XinYi\n", "")),
            (["info", "AA:BB:CC:00:00:02"], (0, self.RING, "")),
            (["info", "11:22:33:44:55:66"], (0, self.SPEAKER, "")),
        ], wpctl=self.REAL_WPCTL)

    # -- what the circle in Settings reads ---------------------------------------------------

    def test_the_ring_on_its_own_does_not_count_as_a_speaker(self):
        """The whole point of asking what each thing IS. The ring is Bluetooth, it is connected
        nearly always, and a circle that counted links would sit green on a mat with no speaker
        in the building."""
        only_ring = self.sound([
            (["show"], (0, self.REAL_SHOW, "")),
            (["devices", "Connected"], (0, "Device AA:BB:CC:00:00:02 ATG-SJL\n", "")),
            (["devices"], (0, "Device AA:BB:CC:00:00:02 ATG-SJL\n", "")),
            (["info", "AA:BB:CC:00:00:02"], (0, self.RING, "")),
        ])
        self.assertIsNone(only_ring.speaking(), "the ring turned the circle green")

    def test_a_speaker_beside_the_ring_is_the_one_that_is_found(self):
        found = self.both().speaking()
        self.assertIsNotNone(found, "the speaker was not noticed")
        self.assertEqual("XinYi", found.name)

    def test_the_ring_reads_as_not_audio_and_the_speaker_reads_as_audio(self):
        from salaah.bluetooth import read_info
        self.assertIs(False, read_info("AA:BB:CC:00:00:02", self.RING).audio)
        self.assertIs(True, read_info("11:22:33:44:55:66", self.SPEAKER).audio)

    def test_nothing_connected_is_a_different_answer_from_no_adapter(self):
        quiet = self.sound([(["show"], (0, self.REAL_SHOW, "")),
                            (["devices"], (0, "", ""))])
        self.assertTrue(quiet.there(), "the controller is there and powered")
        self.assertIsNone(quiet.speaking())
        gone = self.sound([(["show"], (0, "No default controller available\n", ""))])
        self.assertFalse(gone.there())

    def test_an_adapter_that_is_switched_off_is_not_offered(self):
        """Powered: no can find nothing, and saying so is better than an empty list."""
        off = self.sound([(["show"], (0, self.REAL_SHOW.replace("Powered: yes",
                                                                "Powered: no"), ""))])
        self.assertFalse(off.there())

    # -- the capital that cost an evening ----------------------------------------------------

    def test_the_connected_filter_is_asked_for_with_the_capital(self):
        """`bluetoothctl devices connected` came back "Invalid argument connected" on the mat.
        It is a filter name, matched case-sensitively, not a flag."""
        s = self.both()
        s.connected()
        asked = [a for a in s.asked if a[:1] == ["devices"] and len(a) > 1]
        self.assertTrue(asked, "the connected list was never asked for")
        self.assertEqual(["devices", "Connected"], asked[0],
                         "spelt the way the mat rejected")

    # -- looking round -----------------------------------------------------------------------

    def test_a_scan_reads_names_classes_and_signal_out_of_one_transcript(self):
        """One command rather than twenty: asking `info` about every device found would be
        several seconds on a screen somebody is standing at."""
        from salaah.bluetooth import read_scan
        seen = read_scan(self.SCAN)
        self.assertEqual("XinYi", seen["11:22:33:44:55:66"].name)
        self.assertEqual(-47, seen["11:22:33:44:55:66"].strength)
        self.assertIs(True, seen["11:22:33:44:55:66"].audio)

    def test_a_phone_is_not_a_speaker(self):
        """Class 0x005a020c is a phone. It can be in the list; it must not be marked as the
        thing that makes a noise, or the row sorting puts it above the speaker."""
        from salaah.bluetooth import read_scan
        self.assertIs(False, read_scan(self.SCAN)["AA:BB:CC:77:88:99"].audio)

    def test_a_thing_with_no_name_but_its_own_address_is_marked_nameless(self):
        from salaah.bluetooth import read_scan
        seen = read_scan(self.SCAN)
        self.assertTrue(seen["AA:BB:CC:DD:EE:FF"].nameless)
        self.assertFalse(seen["11:22:33:44:55:66"].nameless)

    def test_a_paired_speaker_that_says_nothing_still_appears(self):
        """The one somebody is usually looking for. A scan that heard nothing from it would
        otherwise leave it out of its own list."""
        quiet_scan = self.sound([
            (["scan"], (0, "Discovery started\n", "")),
            (["show"], (0, self.REAL_SHOW, "")),
            (["devices", "Connected"], (0, "", "")),
            (["devices"], (0, "Device 11:22:33:44:55:66 XinYi\n", "")),
            (["info", "11:22:33:44:55:66"], (0, self.SPEAKER, "")),
        ])
        names = [d.name for d in quiet_scan.look(seconds=1)]
        self.assertEqual(["XinYi"], names)

    def test_what_bluez_knows_beats_what_was_overheard_but_the_signal_is_kept(self):
        """`info` is BlueZ's own record; RSSI only ever comes from the scan. Taking one or the
        other wholesale loses something either way."""
        s = self.sound([
            (["scan"], (0, self.SCAN, "")),
            (["show"], (0, self.REAL_SHOW, "")),
            (["devices", "Connected"], (0, "", "")),
            (["devices"], (0, "Device 11:22:33:44:55:66 XinYi\n", "")),
            (["info", "11:22:33:44:55:66"], (0, self.SPEAKER, "")),
        ])
        speaker = next(d for d in s.look(seconds=1) if d.mac == "11:22:33:44:55:66")
        self.assertTrue(speaker.paired, "the paired flag only `info` has was dropped")
        self.assertEqual(-47, speaker.strength, "the signal only the scan has was dropped")

    def test_the_connected_one_is_offered_first(self):
        s = self.both()
        order = [d.name for d in s.look(seconds=1)]
        self.assertEqual("XinYi", order[0], f"listed {order}")

    # -- connecting --------------------------------------------------------------------------

    def test_connecting_pairs_trusts_and_connects_in_that_order(self):
        """Trusted on purpose: an untrusted speaker has to be connected by hand after every
        restart, and this mat is switched off at the wall."""
        s = self.sound([
            (["info"], (0, self.SPEAKER.replace("Paired: yes", "Paired: no")
                         .replace("Bonded: yes", "Bonded: no"), "")),
            (["pair"], (0, "Pairing successful\n", "")),
            (["trust"], (0, "Changing 11:22:33:44:55:66 trust succeeded\n", "")),
            (["connect"], (0, "Connection successful\n", "")),
        ])
        ok, why = s.connect("11:22:33:44:55:66")
        self.assertTrue(ok, why)
        verbs = [a[0] for a in s.asked if a[0] in ("pair", "trust", "connect")]
        self.assertEqual(["pair", "trust", "connect"], verbs)

    def test_a_speaker_already_paired_is_not_paired_again(self):
        s = self.sound([
            (["info"], (0, self.SPEAKER, "")),
            (["trust"], (0, "succeeded\n", "")),
            (["connect"], (0, "Connection successful\n", "")),
        ])
        self.assertTrue(s.connect("11:22:33:44:55:66")[0])
        self.assertNotIn("pair", [a[0] for a in s.asked])

    def test_already_paired_coming_back_as_an_error_does_not_stop_the_connect(self):
        """BlueZ says AlreadyExists for a device it is already bonded to. That is not a failure
        worth showing anybody -- the right thing is to carry on to the connect."""
        s = self.sound([
            (["info"], (0, self.SPEAKER.replace("Paired: yes", "Paired: no")
                         .replace("Bonded: yes", "Bonded: no"), "")),
            (["pair"], (1, "", "Failed to pair: org.bluez.Error.AlreadyExists")),
            (["trust"], (0, "succeeded\n", "")),
            (["connect"], (0, "Connection successful\n", "")),
        ])
        ok, why = s.connect("11:22:33:44:55:66")
        self.assertTrue(ok, f"gave up on AlreadyExists: {why}")

    def test_a_speaker_that_is_switched_off_says_so_rather_than_unknown(self):
        s = self.sound([
            (["info"], (0, self.SPEAKER.replace("Paired: yes", "Paired: no")
                         .replace("Bonded: yes", "Bonded: no"), "")),
            (["pair"], (1, "", "Failed to pair: org.bluez.Error.ConnectionAttemptFailed "
                              "br-connection-page-timeout")),
        ])
        ok, why = s.connect("11:22:33:44:55:66")
        self.assertFalse(ok)
        self.assertEqual("off", why)

    def test_a_device_that_wants_a_pin_comes_back_refused_rather_than_hanging(self):
        """This screen does not type a number and does not pretend to. A speaker pairs without
        one; a device that insists gets a plain answer instead of a frozen mat."""
        s = self.sound([
            (["info"], (0, self.SPEAKER.replace("Paired: yes", "Paired: no")
                         .replace("Bonded: yes", "Bonded: no"), "")),
            (["pair"], (1, "", "Failed to pair: org.bluez.Error.AuthenticationFailed")),
        ])
        self.assertEqual("refused", s.connect("11:22:33:44:55:66")[1])

    def test_bluetoothctl_missing_altogether_is_a_refusal_not_a_crash(self):
        s = self.sound([([], (127, "", "bluetoothctl is not installed"))])
        self.assertFalse(s.there())
        self.assertEqual([], s.look(seconds=1))
        self.assertEqual("missing", s.connect("11:22:33:44:55:66")[1])

    def test_a_connect_that_times_out_is_told_apart_from_one_that_failed(self):
        s = self.sound([
            (["info"], (0, self.SPEAKER, "")),
            (["trust"], (0, "", "")),
            (["connect"], (124, "", "bluetoothctl did not answer")),
        ])
        self.assertEqual("slow", s.connect("11:22:33:44:55:66")[1])

    def test_a_success_bluez_reports_with_a_non_zero_exit_is_believed(self):
        """It has been known to say the thing worked and still exit badly. Where it says so in
        words, the words win -- otherwise a connected speaker reads as a failure."""
        s = self.sound([
            (["info"], (0, self.SPEAKER, "")),
            (["trust"], (0, "", "")),
            (["connect"], (1, "Connection successful\n", "")),
        ])
        self.assertTrue(s.connect("11:22:33:44:55:66")[0])

    def test_nothing_here_ever_disconnects_the_ring(self):
        """The ring is on the same adapter. Connecting a speaker must not cost somebody the
        button they pray with."""
        s = self.sound([
            (["info"], (0, self.SPEAKER, "")),
            (["trust"], (0, "", "")),
            (["connect"], (0, "Connection successful\n", "")),
        ])
        s.connect("11:22:33:44:55:66")
        meddling = [a for a in s.asked
                    if a[0] in ("disconnect", "remove", "untrust", "power", "block")]
        self.assertEqual([], meddling, f"it touched something it should not: {meddling}")
        self.assertFalse(any("AA:BB:CC:00:00:02" in a for a in s.asked),
                         "it named the ring")

    # -- where the sound goes ----------------------------------------------------------------

    def test_the_starred_sink_is_read_out_of_what_the_mat_printed(self):
        self.assertEqual("XinYi", self.both().sound_goes_to())

    def test_the_video_block_has_a_star_of_its_own_and_is_not_mistaken_for_sound(self):
        """wpctl prints the same headings for video. Taking the last starred line would name a
        camera as the thing the recitation is coming out of."""
        from salaah.bluetooth import default_sink
        no_default = self.REAL_WPCTL.replace(" │  *   79.", " │      79.")
        self.assertEqual("", default_sink(no_default))

    def test_the_hdmi_default_reads_as_the_screen_not_the_speaker(self):
        """The speaker is listed FIRST here and the star is on the HDMI below it.

        The mat's own output has the two HDMI sinks under identical names, so starring one of
        them and reading the other gives the same answer either way -- with the star ignored
        altogether this test still passed. Putting the speaker above the starred line is what
        makes the star the only thing that can produce the right answer.
        """
        from salaah.bluetooth import default_sink
        on_hdmi = ("Audio\n ├─ Sinks:\n"
                   " │      79. XinYi                               [vol: 0.40]\n"
                   " │  *   56. Built-in Audio Digital Stereo (HDMI) [vol: 0.95]\n"
                   " │  \n ├─ Sources:\n")
        self.assertEqual("Built-in Audio Digital Stereo (HDMI)", default_sink(on_hdmi))

    def test_wpctl_missing_or_broken_costs_nothing(self):
        """Decoration, and deliberately so: the mat moves its own default. Every failure here
        is an empty string, never an exception on the way to the screen.

        The third case is the one that makes the exit code worth checking at all. A wpctl that
        is simply absent prints nothing a sink could be read out of, so reading its output
        anyway would still give "" -- that case cannot tell whether the code is looked at. One
        that FAILS HALFWAY has printed a listing and then given up, and trusting it would put a
        stale name on the screen under a line that says the sound is going there.
        """
        from salaah.bluetooth import Sound, default_sink
        gone = Sound(runner=lambda a, timeout=None: (0, "", ""),
                     outputs=lambda a, timeout=None: (127, "", "wpctl is not installed"))
        self.assertEqual("", gone.sound_goes_to())
        self.assertEqual("", default_sink(""))
        self.assertEqual("", default_sink("nothing like wpctl output at all"))

        half = Sound(runner=lambda a, timeout=None: (0, "", ""),
                     outputs=lambda a, timeout=None: (1, self.REAL_WPCTL,
                                                      "error: connection lost"))
        self.assertEqual("", half.sound_goes_to(),
                         "a wpctl that failed was believed anyway")

    def test_colour_codes_in_the_middle_of_a_name_are_taken_out(self):
        """bluetoothctl paints its output when it thinks it has a terminal, and the escapes
        land inside the names.

        The escapes are put AROUND THE NAME here, not just on the [NEW] tag at the start of the
        line. A fixture that only painted the tag passed with the stripping taken out
        altogether -- the reading starts at the word "Device", so anything before it never
        mattered, and the test was proving nothing.
        """
        from salaah.bluetooth import pairs_in, tidy
        painted = ("\x1b[0;92m[\x1b[0;92mNEW\x1b[0;92m]\x1b[0m Device "
                   "11:22:33:44:55:66 \x1b[0;93mXinYi\x1b[0m\n")
        self.assertEqual([("11:22:33:44:55:66", "XinYi")], pairs_in(tidy(painted)))


class EscapeHatchTest(unittest.TestCase):
    """The way onto a network when the wifi screen itself is what is broken.

    This is the one thing on the mat that cannot be fixed by shipping a new version, so it is
    tested harder than the screen it exists to rescue.
    """

    def setUp(self):
        import tempfile
        from pathlib import Path
        self.folder = Path(tempfile.mkdtemp())
        self.card = self.folder / "salaah-wifi.txt"
        self.addCleanup(lambda: __import__("shutil").rmtree(self.folder, ignore_errors=True))

    def wifi(self, joined=True, why="", online=False):
        from salaah.network import Wifi
        calls = []

        class Fake(Wifi):
            def __init__(self):
                super().__init__(runner=lambda *a, **k: (0, "", ""), resolver=lambda n=None: online)

            def join(self, name, password=""):
                calls.append((name, password))
                return joined, why

            def online(self):
                return online

        w = Fake()
        w.calls = calls
        return w

    def test_it_reads_the_network_and_password(self):
        from salaah.network import read_hatch
        self.card.write_text("network: TheirWifi\npassword: hunter2\n", encoding="utf-8")
        self.assertEqual(("TheirWifi", "hunter2"), read_hatch(self.card))

    def test_a_password_with_a_colon_in_it_survives(self):
        """Wifi passwords are allowed colons, and the file is 'key: value'. Splitting on every
        colon would hand the router half a password and blame the user."""
        from salaah.network import read_hatch
        self.card.write_text("network: Cafe\npassword: a:b:c\n", encoding="utf-8")
        self.assertEqual(("Cafe", "a:b:c"), read_hatch(self.card))

    def test_spacing_and_case_and_comments_are_forgiven(self):
        """Somebody types this on a laptop, probably in Notepad, probably in a hurry."""
        from salaah.network import read_hatch
        self.card.write_text("# my wifi\n\n  NETWORK :  Their Wifi  \n  Password:hunter2\n",
                             encoding="utf-8")
        self.assertEqual(("Their Wifi", "hunter2"), read_hatch(self.card))

    def test_no_file_at_all_is_simply_nothing(self):
        from salaah.network import read_hatch, join_from_the_card
        self.assertEqual(("", ""), read_hatch(self.card))
        self.assertEqual("", join_from_the_card(self.wifi(), self.card))

    def test_it_joins_what_the_card_says(self):
        from salaah.network import join_from_the_card
        self.card.write_text("network: TheirWifi\npassword: hunter2\n", encoding="utf-8")
        w = self.wifi(joined=True)
        said = join_from_the_card(w, self.card, when="a Tuesday")
        self.assertEqual([("TheirWifi", "hunter2")], w.calls)
        self.assertIn("joined", said)

    def test_the_password_is_wiped_once_it_has_been_used(self):
        from salaah.network import join_from_the_card, read_hatch
        self.card.write_text("network: TheirWifi\npassword: hunter2\n", encoding="utf-8")
        join_from_the_card(self.wifi(joined=True), self.card, when="a Tuesday")
        left = self.card.read_text(encoding="utf-8")
        self.assertNotIn("hunter2", left, "the password is still on the card")
        self.assertIn("TheirWifi", left, "it should still say what it joined")
        self.assertEqual(("TheirWifi", ""), read_hatch(self.card))

    def test_the_password_is_kept_if_joining_failed(self):
        """Wiping a password that never worked would take away the only thing they could fix."""
        from salaah.network import join_from_the_card
        self.card.write_text("network: TheirWifi\npassword: hunter2\n", encoding="utf-8")
        said = join_from_the_card(self.wifi(joined=False, why="password"), self.card)
        self.assertIn("hunter2", self.card.read_text(encoding="utf-8"))
        self.assertIn("password", said)

    def test_it_does_nothing_when_the_mat_is_already_online(self):
        """The card is a way in, not something that re-joins a network on every start."""
        from salaah.network import join_from_the_card
        self.card.write_text("network: TheirWifi\npassword: hunter2\n", encoding="utf-8")
        w = self.wifi(online=True)
        said = join_from_the_card(w, self.card)
        self.assertEqual([], w.calls, "it joined a network despite already being online")
        self.assertIn("already online", said)
        self.assertNotIn("hunter2", self.card.read_text(encoding="utf-8"),
                         "the password should still be cleared off the card")

    def test_a_card_it_cannot_write_to_still_gets_the_mat_online(self):
        """Being unable to tidy up must not be treated as being unable to connect.

        The failure is injected rather than made with chmod, because these tests run as root
        and root ignores file permissions -- a chmod 444 here wrote happily and the test passed
        while proving nothing. On the mat the app runs as `pi` and a read-only card really is
        read-only. What is under test is the handling, and that runs for real.
        """
        from unittest.mock import patch
        from salaah.network import join_from_the_card
        self.card.write_text("network: TheirWifi\npassword: hunter2\n", encoding="utf-8")
        with patch("pathlib.Path.write_text", side_effect=OSError("read-only file system")):
            said = join_from_the_card(self.wifi(joined=True), self.card)
        self.assertIn("joined", said, "it should still report being on the network")
        self.assertIn("could not clear", said, "it should say the password is still on the card")
        self.assertIn("hunter2", self.card.read_text(encoding="utf-8"),
                      "the fixture did not actually stop the write")

    def test_rubbish_in_the_file_is_ignored_rather_than_thrown(self):
        from salaah.network import read_hatch, join_from_the_card
        for junk in ("", "\n\n", "hello", "network:\n", "\x00\xff binary", "password: lonely\n"):
            self.card.write_text(junk, encoding="utf-8", errors="replace")
            name, _ = read_hatch(self.card)
            self.assertEqual("", name, f"{junk!r} should name no network")
            self.assertEqual("", join_from_the_card(self.wifi(), self.card))

    def test_an_open_network_needs_no_password_line(self):
        from salaah.network import join_from_the_card
        self.card.write_text("network: Free Library Wifi\n", encoding="utf-8")
        w = self.wifi(joined=True)
        join_from_the_card(w, self.card)
        self.assertEqual([("Free Library Wifi", "")], w.calls)

    def test_the_hatch_lives_on_the_boot_partition(self):
        """It has to be somewhere a Windows or Mac laptop can write to with the card in a
        reader. That is the FAT partition, and on Bookworm it is /boot/firmware.

        Compared as a posix path, not as str(): a Path prints with the separator of the
        machine printing it, so on Windows this read \\boot\\firmware\\salaah-wifi.txt and
        failed over the spelling while the location it is asserting was perfectly correct.
        """
        from salaah.network import HATCH
        self.assertEqual("/boot/firmware/salaah-wifi.txt", HATCH.as_posix())


class PostcodeTest(unittest.TestCase):
    """Setting where the mat is, from a postcode, with nothing to ask."""

    def places(self):
        from pathlib import Path
        from salaah.places import Places
        return Places(Path(__file__).resolve().parent.parent / "assets")

    def test_the_table_is_there_and_covers_the_country(self):
        p = self.places()
        self.assertTrue(p.there, "no postcode table shipped")
        self.assertGreater(len(p.districts), 2500, "too few districts to be the whole UK")
        for corner in ("BL9", "M1", "EH1", "BT1", "CF10", "TR19", "KW1", "SW1A"):
            self.assertIn(corner, p.districts, f"{corner} is missing")

    def test_it_carries_the_attribution_the_licence_requires(self):
        """Open Government Licence data has to say where it came from. If that ever falls out
        of the file the mat is shipping data it is not entitled to ship."""
        said = self.places().source
        for must in ("Open Government Licence", "Royal Mail", "Crown copyright"):
            self.assertIn(must, said, f"the attribution does not mention {must}")

    def test_a_postcode_lands_where_it_should(self):
        """Checked against coordinates that did not come from this table."""
        import math
        known = {"BL9": (53.593, -2.297, 3), "EH1": (55.95, -3.19, 3), "BT1": (54.60, -5.93, 3),
                 "B1": (52.48, -1.90, 3), "CF10": (51.48, -3.18, 3)}
        p = self.places()
        for code, (lat, lon, tolerance) in known.items():
            got = p.look_up(code)
            self.assertIsNotNone(got, code)
            dy = (got.latitude - lat) * 111.0
            dx = (got.longitude - lon) * 111.0 * math.cos(math.radians(lat))
            self.assertLess(math.hypot(dx, dy), tolerance, f"{code} is {math.hypot(dx,dy):.1f}km out")

    def test_people_type_their_postcode_all_sorts_of_ways(self):
        p = self.places()
        for typed in ("BL9", "bl9", " BL9 ", "BL9 0AB", "bl90ab", "BL9-0AB", "  bl9  0ab  "):
            got = p.look_up(typed)
            self.assertIsNotNone(got, f"{typed!r} was refused")
            self.assertEqual("BL9", got.outward, f"{typed!r} came out as {got.outward}")

    def test_rubbish_is_refused_rather_than_guessed_at(self):
        p = self.places()
        for junk in ("", "   ", "hello", "9BL", "1234", "ZZ99", "BL", "!!!", "BL999999", None):
            self.assertIsNone(p.look_up(junk), f"{junk!r} was accepted")

    def test_every_district_in_the_table_is_a_real_shape_and_in_the_sea_nowhere(self):
        from salaah.places import OUTWARD
        p = self.places()
        for code, (lat, lon) in p.districts.items():
            self.assertTrue(OUTWARD.match(code), f"{code} is not an outward code")
            self.assertTrue(49 < lat < 62, f"{code} is at latitude {lat}")
            self.assertTrue(-11 < lon < 3, f"{code} is at longitude {lon}")

    def test_a_missing_table_is_a_quiet_no_rather_than_a_crash(self):
        from pathlib import Path
        from salaah.places import Places
        p = Places(Path("/nowhere/at/all"))
        self.assertFalse(p.there)
        self.assertIsNone(p.look_up("BL9"))

    def test_moving_the_mat_really_moves_the_prayer_times(self):
        """The whole point. If setting a postcode did not change the times, the screen would be
        decoration."""
        from datetime import date
        from salaah.prayer_times import times_for, Place
        p = self.places()
        bury, cardiff = p.look_up("BL9"), p.look_up("CF10")
        day = date(2026, 6, 21)
        a = times_for(day, Place(bury.latitude, bury.longitude, "BL9"))
        b = times_for(day, Place(cardiff.latitude, cardiff.longitude, "CF10"))
        gap = max(abs((a[x].hour * 60 + a[x].minute) - (b[x].hour * 60 + b[x].minute))
                  for x in a if a[x] and b[x])
        self.assertGreater(gap, 5, "Bury and Cardiff should not share a timetable")

    def test_two_postcodes_in_the_same_town_barely_differ(self):
        """The other half of it: a district is small enough that the exact one hardly matters,
        which is why a district is the unit rather than a full postcode."""
        from datetime import date
        from salaah.prayer_times import times_for, Place
        p = self.places()
        one, two = p.look_up("BL9"), p.look_up("BL8")
        day = date(2026, 6, 21)
        a = times_for(day, Place(one.latitude, one.longitude, "a"))
        b = times_for(day, Place(two.latitude, two.longitude, "b"))
        gap = max(abs((a[x].hour * 60 + a[x].minute) - (b[x].hour * 60 + b[x].minute))
                  for x in a if a[x] and b[x])
        self.assertLessEqual(gap, 1, "two Bury districts should agree to the minute")


class PostureBadgeTest(unittest.TestCase):
    """The drawings come with a "Made with AI" badge in the top right that has to go before the
    picture is trimmed, or the trim keeps the whole margin to hold on to it.

    Rubbing it out used to mean painting the corner white. That is fine on eight of the ten
    drawings and quietly wrong on the other two: in both salam pictures the right-hand figure's
    cap reaches up into that corner, so the white rectangle took the top off his head.
    """

    def tool(self):
        import sys
        sys.path.insert(0, str(ASSETS.parent / "tools"))
        import build_postures
        return build_postures

    def draw(self, size=(1000, 600)):
        """A blank picture with a helper to lay black on it."""
        from PIL import Image, ImageDraw
        img = Image.new("L", size, 255)
        return img, ImageDraw.Draw(img)

    def test_a_mark_floating_in_the_corner_is_rubbed_out(self):
        img, pen = self.draw()
        pen.rectangle((900, 20, 960, 40), fill=0)          # the badge: alone up in the corner
        black = sum(self.tool().clear_badge(img).histogram()[:170])
        self.assertEqual(0, black, "the badge should be gone")

    def test_a_cap_reaching_into_the_corner_is_left_alone(self):
        """The salam case. The figure starts well below the corner and rises into it; every
        pixel of him has to survive, cap included."""
        img, pen = self.draw()
        pen.rectangle((880, 40, 920, 400), fill=0)         # a body, from low down up into the corner
        before = sum(img.histogram()[:170])
        after = sum(self.tool().clear_badge(img).histogram()[:170])
        self.assertEqual(before, after, "the figure should be untouched")

    def test_the_badge_goes_and_the_figure_stays_in_the_same_picture(self):
        """Both at once, which is the real drawing."""
        img, pen = self.draw()
        pen.rectangle((880, 40, 920, 400), fill=0)         # the figure
        pen.rectangle((940, 10, 990, 30), fill=0)          # the badge beside it
        out = self.tool().clear_badge(img)
        px = out.load()
        self.assertLess(px[900, 45], 170, "the top of the figure is still there")
        self.assertLess(px[900, 380], 170, "and so is the rest of him")
        self.assertEqual(255, px[960, 20], "the badge is gone")

    def test_the_two_salam_drawings_keep_their_caps(self):
        """Against the pictures themselves rather than a drawing of my own: the built salam is
        as tall at the right-hand edge as the drawing it came from.

        A cap is a closed outline with white inside it. Cut the corner out and the cap is left
        open at the side, so what was the inside of his head runs out into the air around him --
        which is both how it looks and how this measures it: flood the outside white, and the
        white left inside the right-hand figure's head is what the outline still holds in. A
        whole cap holds a fifth of that part of the picture; a cut one about half as much.
        """
        from PIL import Image, ImageDraw
        for name in ("salam.png", "girl/salam.png"):
            with self.subTest(name):
                img = Image.open(ASSETS / "postures" / name).convert("L")
                img = img.point(lambda v: 0 if v < 170 else 255).convert("L")
                w, h = img.size
                ImageDraw.floodfill(img, (0, 0), 128)          # the air, from both top corners
                ImageDraw.floodfill(img, (w - 1, 0), 128)
                head = img.crop((int(w * 0.5), 0, w, int(h * 0.35)))
                held = sum(head.histogram()[255:]) / (head.width * head.height)
                self.assertGreater(held, 0.18,
                                   f"{name}: the right-hand figure's cap is cut open")


class PostureTrimTest(unittest.TestCase):
    """The pictures are trimmed to the drawing, and "a few marks" has to mean a few relative to
    the picture. The girl's sujood arrived with eight specks of dirt along its top edge; at the
    old floor of 0.4% of 1760 that counted as drawing, and the trim kept nine hundred rows of
    blank paper above her to hold on to them. On screen she was a quarter of everyone else."""

    def tool(self):
        import sys
        sys.path.insert(0, str(ASSETS.parent / "tools"))
        import build_postures
        return build_postures

    def test_dirt_along_an_edge_does_not_hold_the_margin(self):
        from PIL import Image, ImageDraw
        img = Image.new("L", (1760, 2336), 255)
        pen = ImageDraw.Draw(img)
        pen.rectangle((0, 0, 7, 0), fill=0)                  # the dirt, on the very top row
        pen.rectangle((400, 1800, 1300, 2200), fill=0)       # the figure, right down at the bottom
        cut = self.tool().trim(img)
        self.assertLess(cut.height, 500, "the blank paper above her should be gone")

    def test_a_real_stroke_still_holds_the_margin(self):
        """The other side of it: the floor must not be so high that a thin part of the drawing
        is trimmed off. A stroke is eight pixels thick before it is anything else."""
        from PIL import Image, ImageDraw
        img = Image.new("L", (1760, 2336), 255)
        pen = ImageDraw.Draw(img)
        pen.rectangle((880, 100, 900, 2200), fill=0)         # a thin upright, 21px wide
        cut = self.tool().trim(img)
        self.assertGreater(cut.height, 2000, "the whole upright should be kept")

    def test_no_posture_picture_carries_a_band_of_blank_paper(self):
        """Against the built pictures rather than a drawing of my own. Looking at where the ink
        starts is no good -- it was the dirt that came first, and it is ink. What gives the fault
        away is the gap behind it: the widest run of rows with nothing on them at all. Every
        picture here sits between nothing and six thousandths of its height. The badly trimmed
        sujood was 0.557, which is to say more than half of her picture was paper."""
        from PIL import Image
        for folder in ("", "girl"):
            for path in sorted((ASSETS / "postures" / folder).glob("*.png")):
                with self.subTest(f"{folder}/{path.name}"):
                    img = Image.open(path).convert("L")
                    w, h = img.size
                    px = img.load()
                    widest = run = 0
                    for y in range(h):
                        run = 0 if any(px[x, y] < 170 for x in range(w)) else run + 1
                        widest = max(widest, run)
                    self.assertLess(widest / h, 0.05,
                                    f"{folder}/{path.name}: a band of blank paper in the picture")


class GlobeTest(unittest.TestCase):
    """The maths behind the world screen: where a place lands on a drawing of a turning earth,
    and the line from the mat to the Kaaba."""

    BURY = (53.593, -2.298)

    def globe(self):
        from salaah.globe import Globe
        return Globe(ASSETS / "world")

    # -- the projection --------------------------------------------------------------------

    def test_whatever_is_facing_us_is_drawn_in_the_middle(self):
        g = self.globe()
        for frame in (0, 7, 31, 119):
            with self.subTest(frame):
                spot = g.at(frame, *g.facing(frame))
                self.assertAlmostEqual(g.centre[0], spot.x, places=6)
                self.assertAlmostEqual(g.centre[1], spot.y, places=6)
                self.assertAlmostEqual(1.0, spot.facing, places=6)

    def test_a_quarter_of_the_way_round_lands_on_the_edge(self):
        """The rim of the drawing is a quarter of the earth from the middle, by definition.

        Note that a quarter of the earth is not ninety degrees of longitude: the globe is drawn
        tilted, so the point ninety degrees of longitude from the middle is nearer than the rim.
        The distance is what makes it the rim, so the distance is what this goes by."""
        from salaah.globe import apart
        g = self.globe()
        lat, lon = g.facing(0)
        # Down the meridian a quarter turn, and up it a quarter turn -- which goes over the
        # pole and comes down the other side, hence the flip.
        for quarter in ((lat - 90, lon), (90 - lat, lon + 180)):
            self.assertAlmostEqual(6371.0 * math.pi / 2, apart((lat, lon), quarter), delta=1.0,
                                   msg="this test's own point is not a quarter of the way round")
            spot = g.at(0, *quarter)
            gap = ((spot.x - g.centre[0]) ** 2 + (spot.y - g.centre[1]) ** 2) ** 0.5
            self.assertAlmostEqual(g.radius, gap, places=6)
            self.assertAlmostEqual(0.0, spot.facing, places=6)

    def test_the_numbers_describe_the_3_00_film(self):
        """3.00: the globe is Harry's `earth turn kaaba.mp4` -- a whole turn in 120 frames of 3
        degrees, the earth turning EAST (so per_frame is negative), the globe the same size and
        in the same place in the picture as the one it replaced (radius 0.414, centred), and
        everything outside it transparent so it sits on any theme."""
        from PIL import Image
        g = self.globe()
        with Image.open(ASSETS / "world" / "globe.gif") as film:
            self.assertEqual(120, film.n_frames)
            self.assertEqual(film.n_frames, g.frames)
            self.assertEqual((600, 600), film.size)
            film.seek(0)
            corner = film.convert("RGBA").getpixel((2, 2))
        self.assertEqual(0, corner[3], "the corner of the picture is not transparent")
        self.assertAlmostEqual(-360.0, g.per_frame * g.frames, places=6)
        self.assertLess(g.per_frame, 0)
        self.assertAlmostEqual(0.414, g.radius, delta=0.003)
        self.assertAlmostEqual(0.5, g.centre[0], delta=0.003)
        self.assertAlmostEqual(0.5, g.centre[1], delta=0.003)
        self.assertTrue(g.measured)
        self.assertFalse((ASSETS / "world" / "globe-colour.gif").exists(), "the old twin is back")

    def test_the_far_side_is_not_seen(self):
        g = self.globe()
        lat, lon = g.facing(0)
        self.assertFalse(g.at(0, -lat, lon + 180).seen, "the back of the earth is on show")
        self.assertTrue(g.at(0, lat, lon).seen)

    def test_everything_drawn_is_inside_the_circle(self):
        """Nothing that is in sight may be drawn outside the globe, at any latitude, on any
        frame -- a marker floating in the black beside the earth."""
        g = self.globe()
        for frame in range(0, 120, 5):
            for lat in range(-80, 81, 20):
                for lon in range(-180, 180, 30):
                    spot = g.at(frame, lat, lon)
                    if spot.seen:
                        gap = ((spot.x - g.centre[0]) ** 2 + (spot.y - g.centre[1]) ** 2) ** 0.5
                        self.assertLessEqual(gap, g.radius + 1e-9,
                                             f"{lat},{lon} on frame {frame} is off the globe")

    def test_it_turns_the_way_the_animation_turns(self):
        """A place drifts RIGHT across the picture as the earth turns east under it, the way
        the real earth does seen from above; the globe before 3.00 turned the other way. Wrong
        here would put England on the wrong side of the Atlantic for half the loop."""
        g = self.globe()
        across = [g.at(f, *self.BURY).x for f in range(0, 10)]
        self.assertTrue(all(b > a for a, b in zip(across, across[1:])), across)

    # -- against the drawing itself --------------------------------------------------------

    def test_the_kaaba_lands_on_the_one_the_animator_drew(self):
        """The whole point of the calibration, checked against the artwork rather than against
        the numbers that produced it: project Mecca, find the badge drawn on the globe, and
        they should be the same place (3.00: the badge is drawn on the spot it marks)."""
        from PIL import Image
        import numpy as np
        from salaah.globe import KAABA
        g = self.globe()
        with Image.open(ASSETS / "world" / "globe.gif") as picture:
            for frame in (84, 90, 100, 110):
                with self.subTest(frame):
                    picture.seek(frame)
                    spot = g.at(frame, *KAABA)
                    self.assertTrue(spot.seen, "Mecca should be in view on these frames")
                    found = TheColouredFilmsTest.badge_in(np.asarray(picture.convert("RGB")).astype(int))
                    self.assertIsNotNone(found, f"frame {frame}: no badge on the globe")
                    away = ((found[1] - spot.x) ** 2 + (found[2] - spot.y) ** 2) ** 0.5
                    self.assertLess(away, 0.01, f"frame {frame}: Mecca is {away:.3f} of the picture from the badge")

    # -- the route -------------------------------------------------------------------------

    def test_the_way_to_mecca_is_the_way_you_would_actually_go(self):
        """A great circle, not a line ruled on a flat map. From Bury the two are four hundred
        miles apart in the middle -- the real one crosses the Alps, the ruled one Sardinia."""
        from salaah.globe import KAABA, apart, between
        path = between(self.BURY, KAABA, 96)
        walked = sum(apart(path[i], path[i + 1]) for i in range(len(path) - 1))
        self.assertAlmostEqual(apart(self.BURY, KAABA), walked, delta=1.0)
        middle = path[48]
        flat = ((self.BURY[0] + KAABA[0]) / 2, (self.BURY[1] + KAABA[1]) / 2)
        self.assertGreater(apart(middle, flat), 300, "the route has been drawn straight")
        self.assertGreater(middle[0], flat[0], "a great circle bows towards the pole")

    def test_how_far_it_is(self):
        """Against distances anybody can look up, rather than against itself."""
        from salaah.globe import apart
        for one, two, km, name in (
                ((51.5074, -0.1278), (40.7128, -74.0060), 5570, "London to New York"),
                ((51.5074, -0.1278), (-33.8688, 151.2093), 16990, "London to Sydney"),
                ((51.5074, -0.1278), (48.8566, 2.3522), 344, "London to Paris")):
            with self.subTest(name):
                self.assertAlmostEqual(km, apart(one, two), delta=max(5, km * 0.005))

    def test_the_part_in_sight_is_all_in_one_piece(self):
        """The claim route() is built on: the short way between two places in the half of the
        earth facing us never dips round the back and comes out again. Checked here on the
        route that matters and on a thousand random pairs."""
        import random
        from salaah.globe import KAABA, between
        g = self.globe()
        random.seed(11)
        pairs = [(self.BURY, KAABA)] + [((random.uniform(-89, 89), random.uniform(-180, 180)),
                                         (random.uniform(-89, 89), random.uniform(-180, 180)))
                                        for _ in range(1000)]
        for one, two in pairs:
            for frame in (0, 23, 47):
                seen = [g.at(frame, lat, lon).seen for lat, lon in between(one, two, 60)]
                breaks = sum(1 for a, b in zip(seen, seen[1:]) if a != b)
                self.assertLessEqual(breaks, 1,
                                     f"{one} to {two} on frame {frame} left sight and came back")

    def test_the_line_disappears_when_the_mat_turns_away(self):
        g = self.globe()
        from salaah.globe import KAABA
        lengths = [len(g.route(f, self.BURY, KAABA)) for f in range(0, 72, 4)]
        self.assertTrue(any(n == 0 for n in lengths), "the route is never out of sight")
        self.assertTrue(any(n > 90 for n in lengths), "the route is never wholly in sight")

    def test_a_mat_somewhere_else_draws_a_different_line(self):
        """Carry the mat to Cape Town and the line starts from Cape Town."""
        from salaah.globe import KAABA
        g = self.globe()
        here = g.at(0, *self.BURY)
        there = g.at(0, -33.9249, 18.4241)
        self.assertGreater(abs(here.y - there.y), 0.2, "the two places are drawn on top of "
                                                       "each other")

    def test_a_mat_with_no_globe_still_answers(self):
        """A mat whose assets were half copied has no film. It must not throw; the screen is
        simply not offered."""
        from salaah.globe import Globe
        nothing = Globe(ASSETS / "no-such-folder")
        self.assertFalse(nothing.there)
        self.assertTrue(0 <= nothing.at(0, 53.5, -2.3).x <= 1)


class DuaRecordingTest(unittest.TestCase):
    """The du'a recordings and the word timings taken off them.

    Harry recorded all forty-eight and the timings were measured from the audio: the pauses are
    found in the recording, the words are dealt out between them, and inside a stretch of speech
    they are shared by how much Arabic each word carries. That last part is an estimate, which
    is why the file says `estimated: true`. What is tested here is everything that must be true
    whatever the estimate came out as.
    """

    def duas(self):
        from salaah.passages import Passages
        return Passages(ASSETS, "duas").items

    def test_every_dua_has_a_recording_that_is_really_there(self):
        for i, item in enumerate(self.duas(), start=1):
            with self.subTest(f"{i} {item.key}"):
                self.assertEqual(f"duas/{i}.mp3", item.audio,
                                 "the recording is numbered by where the du'a sits in the file")
                self.assertTrue((ASSETS / "audio" / item.audio).is_file(),
                                f"{item.audio} is missing")

    def test_there_is_a_timing_for_every_word_and_no_more(self):
        for i, item in enumerate(self.duas(), start=1):
            with self.subTest(f"{i} {item.key}"):
                self.assertEqual(len(item.arabic.split()), len(item.times),
                                 "a word without a timing is a word that never lights up")

    def test_the_timings_run_forwards_and_do_not_overlap(self):
        for i, item in enumerate(self.duas(), start=1):
            with self.subTest(f"{i} {item.key}"):
                last = -1
                for k, (start, end) in enumerate(item.times, start=1):
                    self.assertLess(start, end, f"word {k} ends before it starts")
                    self.assertGreaterEqual(start, last, f"word {k} starts before {k - 1} ends")
                    last = end

    def test_every_word_has_its_turn_in_order(self):
        """Walked the way the screen walks it -- asking every fiftieth of a second which word is
        sounding -- because that is what decides whether a word is ever seen in red."""
        for i, item in enumerate(self.duas(), start=1):
            with self.subTest(f"{i} {item.key}"):
                words = item.arabic.split()
                order, at = [], 0.0
                end = item.times[-1][1] / 1000.0
                while at < end + 0.2:
                    which = item.word_at(at)
                    if which is not None and (not order or order[-1] != which):
                        order.append(which)
                    at += 0.05
                self.assertEqual(list(range(len(words))), order,
                                 "the words do not light one after another")

    def test_no_word_is_timed_past_the_end_of_its_recording(self):
        import json
        raw = json.loads((ASSETS / "content" / "duas" / "duas.json").read_text(encoding="utf-8"))
        for i, row in enumerate(raw["items"], start=1):
            with self.subTest(f"{i} {row['key']}"):
                seconds = row["seconds"]
                self.assertGreater(seconds, 0)
                self.assertLessEqual(row["times"][-1][1] / 1000.0, seconds + 0.06,
                                     "the last word runs past the end of the recording")

    def test_each_recording_is_the_right_length_for_the_du_a_it_belongs_to(self):
        """The guard against a mis-numbered file. Arabic is spoken at a fairly steady rate, so
        the letters in a du'a divided by the length of its recording lands in a narrow band --
        five to eight letters a second across all forty-eight. A recording filed against the
        wrong du'a falls far outside it, which is how a short du'a with a long recording would
        be caught before anybody heard it."""
        import json
        raw = json.loads((ASSETS / "content" / "duas" / "duas.json").read_text(encoding="utf-8"))
        rates = []
        for i, row in enumerate(raw["items"], start=1):
            letters = sum(1 for c in row["arabic"] if "ء" <= c <= "ي")
            rate = letters / row["seconds"]
            rates.append((rate, i, row["key"]))
        for rate, i, key in rates:
            with self.subTest(f"{i} {key}"):
                self.assertGreater(rate, 3.5, f"{key}: {rate:.1f} letters a second is too slow "
                                              f"-- is {i}.mp3 the right recording?")
                self.assertLess(rate, 11.0, f"{key}: {rate:.1f} letters a second is too fast "
                                            f"-- is {i}.mp3 the right recording?")

    def test_the_timings_are_still_marked_as_estimates(self):
        """They were measured off the audio, not tapped in by ear, and the app is entitled to
        say so. If someone ever does tap them in, this is the line that changes."""
        import json
        raw = json.loads((ASSETS / "content" / "duas" / "duas.json").read_text(encoding="utf-8"))
        self.assertTrue(all(row.get("estimated") for row in raw["items"]))


class SayingsContentTest(unittest.TestCase):
    """The Hadith section's own file. What can be checked without a scholar is checked here;
    what cannot is why the file says reviewed: false."""

    @classmethod
    def setUpClass(cls):
        cls.raw = json.loads((ASSETS / "content" / "hadith" / "hadith.json")
                             .read_text(encoding="utf-8"))
        cls.items = cls.raw["items"]

    def test_it_says_out_loud_that_nobody_qualified_has_read_it(self):
        """The Arabic and the English are both lifted from a corpus, which makes them faithful
        copies and not checked scripture. Which heading each one sits under is a choice the
        build made. Until somebody qualified has been through it, the file has to say so."""
        self.assertFalse(self.raw["reviewed"])
        self.assertIn("DRAFT", self.raw["source"])
        self.assertIn("reviewer", self.raw["source"])

    def test_every_saying_comes_from_one_of_the_two_sahih_collections(self):
        """Harry asked for authentic hadiths. Bukhari and Muslim is the reading of that word
        which does not require anybody here to grade a narration."""
        for item in self.items:
            with self.subTest(item["key"]):
                self.assertTrue(item["ref"].startswith(("Sahih al-Bukhari ", "Sahih Muslim ")),
                                f"{item['ref']} is not from one of the two Sahihs")
                self.assertRegex(item["ref"], r"\d", "no hadith number to check it by")

    def test_each_one_is_arabic_and_an_english_meaning_and_names_where_it_is_from(self):
        for item in self.items:
            with self.subTest(item["key"]):
                self.assertTrue(item["arabic"].strip())
                self.assertTrue(item["text"]["en"].strip())
                self.assertEqual("hadith-api", item["from"],
                                 "a saying that did not come from the corpus")

    def test_the_arabic_is_arabic_and_the_english_is_not(self):
        """A column swapped somewhere in the build would put the translation in the Arabic
        box, which reads as a broken screen rather than as a wrong file."""
        for item in self.items:
            with self.subTest(item["key"]):
                arabic = sum(1 for c in item["arabic"] if "؀" <= c <= "ۿ")
                self.assertGreater(arabic, len(item["arabic"]) * 0.5,
                                   "the Arabic is not mostly Arabic letters")
                latin = sum(1 for c in item["text"]["en"] if c.isascii() and c.isalpha())
                self.assertGreater(latin, len(item["text"]["en"]) * 0.5,
                                   "the English is not mostly Latin letters")

    def test_every_drawn_heading_has_sayings_behind_it(self):
        """Harry drew eighteen tiles. A tile that lands on 'nothing here yet' is a tile that
        should not have been drawn, and the board needs two to fill its columns.

        Counted against SAYINGS rather than a number written here, so redrawing the sheet
        again moves the goalposts in one place instead of two."""
        from salaah.duamenu import SAYINGS
        filed = {}
        for item in self.items:
            for cat in item["cats"]:
                filed[cat] = filed.get(cat, 0) + 1
        for kind in SAYINGS:
            with self.subTest(kind):
                # Five, not two. The board deals two off a shuffled bag every visit, so a
                # heading holding two can only ever show the same two -- which is the thing
                # Harry asked to have fixed, and a count of two would let it back in.
                self.assertGreaterEqual(filed.get(kind, 0), 5,
                                        f"{kind} has {filed.get(kind, 0)}; the board deals two "
                                        f"a visit and nothing should come round that fast")
        self.assertEqual(set(SAYINGS), set(filed), "a saying is filed under no drawn heading")

    def test_no_saying_is_in_the_file_twice(self):
        keys = [item["key"] for item in self.items]
        self.assertEqual(len(keys), len(set(keys)))
        arabic = [item["arabic"] for item in self.items]
        self.assertEqual(len(arabic), len(set(arabic)), "the same narration is in twice")

    def test_the_translations_are_whole_sentences(self):
        """The dataset strips the final full stop off every entry and often the closing quote
        with it. The build puts them back; this is the check that it did."""
        for item in self.items:
            with self.subTest(item["key"]):
                said = item["text"]["en"]
                self.assertTrue(said.endswith((".", '."', ".'", "!", "?", '?"', '!"')),
                                f"ends {said[-20:]!r}")
                self.assertEqual(0, said.count('"') % 2, "a quotation mark was left open")

    def test_every_heading_is_named_in_every_language_the_mat_speaks(self):
        packs = available_packs(ASSETS)
        from salaah.duamenu import SAYINGS
        for lang, pack in full_packs(packs).items():
            for kind in SAYINGS:
                with self.subTest(f"{lang}.{kind}"):
                    self.assertTrue(pack.ui.get(f"saying.{kind}", "").strip(),
                                    f"{lang} cannot name {kind}")


class ArabicOnlyPackTest(unittest.TestCase):
    """What the Arabic pack must carry, and what it is right for it not to carry.

    The six other packs are tested with "every language the mat speaks can name this". Arabic
    is excluded from those, so without this it would be excluded from everything and could rot
    to an empty file without a single test noticing. This is the other half: it says exactly
    which strings Arabic must have, and that the ones it has are Arabic.
    """

    @classmethod
    def setUpClass(cls):
        cls.packs = available_packs(ASSETS)
        cls.pack = cls.packs.get(ARABIC_ONLY)

    def test_it_is_there_and_reads_right_to_left(self):
        self.assertIsNotNone(self.pack, "there is no Arabic pack, so the setting has no row")
        self.assertTrue(self.pack.rtl, "Arabic laid out left to right")
        self.assertTrue(self.pack.native_name.strip())

    def test_it_names_every_menu_heading_the_boards_show(self):
        """These are the headings written over the du'a and hadith boards. They have to be
        there, because in Arabic only the tile that was just pressed is in Arabic and a board
        headed in English underneath it is the seam showing."""
        from salaah.duamenu import CATEGORIES, SAYINGS
        for key in [f"saying.{k}" for k in SAYINGS] + [f"dua.{k}" for k in CATEGORIES]:
            with self.subTest(key):
                said = self.pack.ui.get(key, "")
                self.assertTrue(said.strip(), f"Arabic cannot name {key}")
                arabic = sum(1 for c in said if "؀" <= c <= "ۿ")
                self.assertGreater(arabic, len(said.replace(" ", "")) * 0.8,
                                   f"{key} is {said!r}, which is not Arabic")

    def test_the_headings_are_the_words_off_harrys_drawings(self):
        """Spot-checked against the tiles, because these were transcribed from the artwork
        rather than translated here -- so the heading says what the tile says."""
        for key, want in (("saying.faith", "الإيمان"), ("saying.prayer", "الصلاة"),
                          ("saying.dress", "اللباس"), ("dua.morning", "الصباح"),
                          ("dua.kalima", "الكلمات الست")):
            self.assertEqual(want, self.pack.ui.get(key), key)

    def test_it_is_partial_on_purpose_and_the_rest_falls_back(self):
        """The fallback is what makes a partial pack safe, so it is tested rather than assumed:
        a key Arabic has not got must come back in English, not as the bare key."""
        english = self.packs["en"]
        # settings.language stands for "a key English has and Arabic has not". It was
        # settings.school until 1.83, when the school picker and its wording went -- a test
        # that leans on a particular key has to move when that key does, so this one names a
        # setting the page is built around rather than one that was on its way out.
        self.assertNotIn("settings.language", self.pack.ui,
                         "the pack has grown past its purpose")
        self.assertEqual(english.ui["settings.language"],
                         self.pack.t("settings.language", english))
        self.assertTrue(self.pack.t("settings.language", english).strip())

    def test_it_says_nobody_has_checked_it(self):
        raw = json.loads((ASSETS / "content" / "packs" / ARABIC_ONLY / "pack.json")
                         .read_text(encoding="utf-8"))
        self.assertIsNone(raw["reviewedBy"])
        self.assertIn("DRAFT", raw["translationSource"])


class TransliterationTest(unittest.TestCase):
    """The words of the prayer written so somebody who cannot read Arabic can say them.

    Harry, 4 December 2026: "we have a prayer step translation but we are missing a
    transliteration of arabic in their own language. salaah is prayed in arabic this way the
    user can speak the words."

    WHERE IT CAME FROM, TWICE. At 2.72 it was a machine draft, and nine faults were found and
    fixed while generating it, every one of which read perfectly well in English. On 5
    December 2026 Harry replaced it, writing every line by ear against his own recordings:
    "there could never be an 'authentic' transliteration... who decided this transliteration
    is more 'authentic'?" He was right, and his version is better for the job -- it marks
    stress, uses the stopping endings that are actually said, and catches assimilation no
    script could. tools/land_transliteration.py standardises it to his own conventions.

    IT IS STILL A PLACEHOLDER, in his words, "until someone with a better learned ear than us
    reviews it". A wrong translation misleads somebody's understanding; a wrong
    transliteration puts wrong words in their mouth while they pray. The tests below keep that
    status written down.
    """

    @classmethod
    def setUpClass(cls):
        cls.arabic = json.loads((ASSETS / "content" / "core" / "arabic.json")
                                .read_text(encoding="utf-8"))["text"]
        cls.pack = json.loads((ASSETS / "content" / "packs" / "en" / "pack.json")
                              .read_text(encoding="utf-8"))

    def test_every_recitation_has_one(self):
        said = self.pack["transliteration"]
        self.assertTrue(self.pack["hasTransliteration"])
        self.assertEqual(sorted(self.arabic), sorted(said),
                         "a recitation has Arabic with no transliteration beside it, or the "
                         "other way about")

    def test_every_arabic_word_knows_which_groups_to_light(self):
        """THE RED WORD RIDES ON THIS, AND THE RULE IT REPLACES WAS WRONG.

        Until 5 December this asserted one Latin word per Arabic word. That held for the
        machine draft, which followed the script, and it failed 42 of 75 lines the moment
        somebody wrote the prayer the way it is SAID: "wa" comes off the word it is written on
        ("wa ta-AA-laa" for وَتَعَالَى) and words run together ("Bis-mil-LAA-hir" for بِسۡمِ
        ٱللَّهِ). Forcing the transliteration back onto the script's boundaries would have
        made it read worse aloud, which is the one thing it is for.

        So the guarantee moved. Every Arabic word must have a stored span of groups, the span
        must be inside the line, and the timings must still match the Arabic -- the highlight
        counts Arabic words by time and then looks the groups up here.
        """
        said = self.pack["transliteration"]
        lights = self.pack["transliterationLights"]
        for key, segments in self.arabic.items():
            timings = json.loads((ASSETS / "audio" / f"{key}.json").read_text(encoding="utf-8"))
            self.assertEqual(len(segments), len(said[key]), f"{key}: a line is missing")
            self.assertEqual(len(segments), len(lights[key]), f"{key}: a line has no map")
            for n, (arabic, latin) in enumerate(zip(segments, said[key])):
                spans = lights[key][n]
                groups = len(latin.split())
                self.assertEqual(len(arabic.split()), len(spans),
                                 f"{key}[{n}]: {len(arabic.split())} Arabic words but "
                                 f"{len(spans)} spans -- a word would light nothing")
                for w, (first, stop) in enumerate(spans):
                    self.assertTrue(0 <= first < stop <= groups,
                                    f"{key}[{n}] word {w} points at groups {first}..{stop} of "
                                    f"a line with {groups}")
                self.assertEqual(len(arabic.split()), len(timings["segments"][n]["words"]),
                                 f"{key}[{n}]: the word timings no longer match the Arabic")

    def test_the_stored_map_is_the_one_the_aligner_works_out_today(self):
        """THE MAP CANNOT BE LEFT BEHIND BY AN EDIT. Change one line of the transliteration by
        hand and the stored spans become numbers for a line that no longer exists -- lighting
        groups by position in text they were never worked out for, which looks fine until you
        read both columns. Recomputing here means the edit fails the build until the map is
        landed again with it."""
        import sys as _sys
        _sys.path.insert(0, str(ASSETS.parent / "tools"))
        import align_transliteration
        fresh, failed = align_transliteration.every_line(self.pack["transliteration"])
        self.assertEqual([], failed, "the aligner can no longer place every word")
        self.assertEqual(fresh, self.pack["transliterationLights"],
                         "the stored map is stale: run tools/land_transliteration.py again")

    def test_it_has_no_apostrophes_anywhere(self):
        """Harry, 5 December 2026: "ayn - drop the apostrophe, just keep the hyphens,
        standardise it and make consistent through out." He had marked the ʿayn six times out
        of forty-six. One rule applied everywhere beats a better rule applied a sixth of the
        time, and the recording carries the sound either way. Tested so a hand edit cannot
        quietly bring the inconsistency back."""
        for key, lines in self.pack["transliteration"].items():
            for n, line in enumerate(lines):
                for mark in "'’‘ʿʾ`":
                    self.assertNotIn(mark, line, f"{key}[{n}]: {line}")

    def test_nothing_is_empty(self):
        for key, lines in self.pack["transliteration"].items():
            for n, line in enumerate(lines):
                self.assertTrue(line.strip(), f"{key}[{n}] is blank")

    def test_it_says_plainly_that_nobody_has_checked_it(self):
        """The screen carries a notice while this is true, and the notice is driven by
        `reviewedBy` rather than by a flag somebody has to remember to clear. The day a
        qualified reviewer signs the pack, the notice goes by itself."""
        self.assertIsNone(self.pack["reviewedBy"],
                          "somebody has signed this pack: if that is real, the draft wording "
                          "below should go with it")
        self.assertIn("NOT REVIEWED", self.pack["transliterationSource"])

    def test_the_pack_loader_carries_who_reviewed_it(self):
        """THE NOTICE ON THE PRAYER SCREEN IS DRIVEN BY THIS FIELD, so it has to survive the
        trip from the file into the object. The UI test for the notice sets `reviewed_by` on
        the loaded pack by hand, which proves the screen reacts to it and proves nothing about
        whether loading a pack ever fills it in -- sabotaging the loader left that test green.
        """
        from salaah.content import load_pack
        raw = json.loads((ASSETS / "content" / "packs" / "en" / "pack.json")
                         .read_text(encoding="utf-8"))
        self.assertIsNone(load_pack(ASSETS / "content" / "packs" / "en" / "pack.json")
                          .reviewed_by, "the shipped pack claims to have been reviewed")
        with tempfile.TemporaryDirectory() as room:
            signed = Path(room) / "pack.json"
            raw["reviewedBy"] = "a qualified reviewer"
            signed.write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")
            self.assertEqual("a qualified reviewer", load_pack(signed).reviewed_by,
                             "a signed pack is loaded as though nobody had signed it, so the "
                             "notice would stay up forever")
        self.assertEqual(raw["transliterationLights"],
                         load_pack(ASSETS / "content" / "packs" / "en" / "pack.json")
                         .transliteration_lights,
                         "the map is in the file but not in the loaded pack, so the screen "
                         "would fall back to lighting in proportion")

    def test_it_is_not_taken_from_a_source_we_may_not_use(self):
        """`sources.json` names Tanzil's Qur'an transliteration, whose permission for this
        project is NON-COMMERCIAL ONLY -- and the mat is a product. It would also cover less
        than half of this: about seven of the 26 recitations are Qur'an and the rest are
        wordings Harry typed to match his recordings.

        So it was written here: first by tools/make_transliteration.py, then by Harry by ear
        against his own recordings, which is what the pack holds now. The test exists because
        "where did this text come from" is the question that matters most about it and the
        answer must stay written down.
        """
        source = self.pack["transliterationSource"]
        self.assertIn("by ear", source)
        self.assertIn("own recordings", source)
        self.assertNotIn("tanzil", source.lower())


class SayingsInOtherLanguagesTest(unittest.TestCase):
    """The hadith are no longer English-only.

    Changing the mat's language left every saying in English, because the only translations in
    the file were English ones. The dataset publishes Bukhari and Muslim in French and Urdu as
    well, so those are lifted by hadith number exactly as the English is -- the same join, the
    same provenance, somebody else's published translation either way.

    Spanish, Hindi and Chinese are NOT here, and that is deliberate rather than unfinished:
    there is no Spanish, Hindi or Chinese edition of either collection in this corpus or any
    other I can reach, and writing one is the single thing the builder's header says never to
    do. Those three fall back to English on screen. This is tested rather than left as a
    comment, so the gap is a fact the suite states instead of something to rediscover.
    """

    MAT = ("en", "fr", "es", "ur", "hi", "zh")
    LIFTED = ("en", "fr", "ur")

    @classmethod
    def setUpClass(cls):
        cls.items = json.loads((ASSETS / "content" / "hadith" / "hadith.json")
                               .read_text(encoding="utf-8"))["items"]

    def test_every_saying_carries_every_translation_the_dataset_has(self):
        """Nearly all of them: the dataset has a couple of blanks of its own.

        Sahih Muslim 3499 has no French in it and Bukhari 7563 no Urdu -- the rows are there
        and empty. Those two fall back to English for that one language, which is why the
        fallback is per saying rather than per section. The bar is set at a handful so that
        the two known holes do not fail the suite while a build that quietly dropped half the
        French still would.
        """
        short = {lang: [i["ref"] for i in self.items if not i["text"].get(lang, "").strip()]
                 for lang in self.LIFTED}
        self.assertEqual([], short["en"], "English is lifted for every one or not at all")
        for lang in ("fr", "ur"):
            with self.subTest(lang):
                self.assertLessEqual(len(short[lang]), 3,
                                     f"{len(short[lang])} sayings have no {lang}: "
                                     f"{short[lang][:5]}")

    def test_a_translation_the_dataset_left_empty_is_left_out_rather_than_faked(self):
        """The bug this found when it was written.

        tidy() exists to put back the full stop the dataset strips off the end of every
        narration. Handed an empty string it returned "." -- and the builder's test for "did
        we get a translation" was made on the tidied text, so "." counted as one. Bukhari 7563
        went into the file with its entire Urdu being a full stop, and Muslim 3499 its French:
        a card that would have shown one character where the saying should be. The check is
        made on the raw text now.
        """
        for item in self.items:
            for lang, said in item["text"].items():
                with self.subTest(f"{item['ref']} {lang}"):
                    self.assertGreater(len(said.strip(" .۔")), 10,
                                       f"{item['ref']} has {said!r} for {lang}")

    def test_the_french_is_french_and_the_urdu_is_urdu(self):
        """A join made on hadith number cannot put the wrong narration in, but it can put the
        wrong COLUMN in -- and Urdu in the French slot reads as a broken screen rather than a
        wrong file. Checked by script, which is what tells these two apart."""
        for item in self.items:
            with self.subTest(item["ref"]):
                french = item["text"].get("fr", "")
                if french:
                    latin = sum(1 for c in french if c.isascii() and c.isalpha())
                    self.assertGreater(latin, len(french) * 0.4,
                                       f"the French of {item['ref']} is not in Latin letters")
                urdu = item["text"].get("ur", "")
                if urdu:
                    arabic = sum(1 for c in urdu if "؀" <= c <= "ۿ")
                    self.assertGreater(arabic, len(urdu) * 0.4,
                                       f"the Urdu of {item['ref']} is not in Arabic script")

    def test_the_translations_are_of_the_same_narration_and_not_a_shifted_row(self):
        """An off-by-one in the join would give every saying its neighbour's translation, and
        every test above would still pass. Length is the cheap check that two texts are of the
        same thing: a one-line narration and a page-long one are not translations of each
        other, whatever the numbering says."""
        odd = []
        for item in self.items:
            english = len(item["text"]["en"])
            french = len(item["text"].get("fr", ""))
            if english < 40 or french < 40:
                continue
            if not 0.4 <= french / english <= 2.5:
                odd.append(f"{item['ref']} en {english} vs fr {french}")
        # Three, not a tenth. The file as built has NONE: every French text is between 0.4 and
        # 2.5 times its English, all 108 of them. A tenth would have let eleven through, and a
        # join shifted by one row only produces sixteen -- so the bar has to sit near zero to
        # be the difference between a right file and a wrong one rather than a number that
        # always passes. Three is room for the dataset to carry an unusually terse rendering.
        self.assertLessEqual(len(odd), 3,
                             f"{len(odd)} French texts are nothing like their English in "
                             f"length, which is what a shifted join looks like: {odd[:5]}")

    def test_the_three_the_corpus_has_no_edition_for_are_absent_rather_than_invented(self):
        missing = [l for l in self.MAT if l not in self.LIFTED]
        self.assertEqual(["es", "hi", "zh"], missing)
        for item in self.items:
            for lang in missing:
                with self.subTest(f"{item['ref']} {lang}"):
                    self.assertNotIn(lang, item["text"],
                                     f"{item['ref']} has a {lang} translation, and there is no "
                                     f"{lang} edition of these collections to have taken it "
                                     f"from -- so it was written by somebody who should not "
                                     f"have written it")


class SayingsUnderSeveralHeadingsTest(unittest.TestCase):
    """A narration belonging to more than one heading is written once and carries them all.

    Harry: "some hadiths will fall under multiple categories, which is fine." The other way to
    do it is to copy the narration once per heading under a made-up key, which is how a file
    ends up with the same saying in it three times and the no-duplicates check starts failing
    for a reason that is not a mistake.

    The app needed nothing for this. `cats` has been a list since the du'as -- passages.py
    reads `tuple(row.get("cats"))` and the board asks `self.only in item.cats` -- so a second
    heading on an existing row is a thing the reader already understood. That is worth a test
    precisely BECAUSE no code changed: nothing would have broken loudly if it had not been
    true, the mat would just have shown a short heading.
    """

    @classmethod
    def setUpClass(cls):
        cls.items = json.loads((ASSETS / "content" / "hadith" / "hadith.json")
                               .read_text(encoding="utf-8"))["items"]

    def test_some_sayings_are_filed_under_more_than_one_heading(self):
        several = [i for i in self.items if len(i["cats"]) > 1]
        self.assertGreaterEqual(len(several), 8,
                                f"only {len(several)} of {len(self.items)} sit under two "
                                f"headings; the table is choosing one where it has two")
        for item in several:
            with self.subTest(item["ref"]):
                self.assertEqual(len(item["cats"]), len(set(item["cats"])),
                                 "a heading is on the same saying twice")

    def test_a_saying_under_two_headings_is_in_the_file_once(self):
        """The failure this guards against: the same narration copied per heading."""
        for field in ("key", "ref", "arabic"):
            seen = [i[field] for i in self.items]
            with self.subTest(field):
                self.assertEqual(len(seen), len(set(seen)),
                                 f"two rows share a {field}")

    def test_the_reader_finds_it_under_every_heading_it_claims(self):
        """Read through Passages rather than off the JSON, because the list the board filters
        is the one Passages built, and a `cats` that arrived as a string rather than a list
        would still look right in the file and match nothing here."""
        from salaah.passages import Passages
        listing = Passages(ASSETS, "hadith", folder="hadith")
        by_ref = {i.ref: i for i in listing.items}
        self.assertEqual(len(self.items), len(listing.items))
        for row in self.items:
            if len(row["cats"]) < 2:
                continue
            with self.subTest(row["ref"]):
                read = by_ref[row["ref"]]
                for heading in row["cats"]:
                    self.assertIn(heading, read.cats,
                                  f"{row['ref']} is filed under {heading} and the reader "
                                  f"has it under {read.cats}")

    def test_no_saying_is_filed_under_a_heading_nobody_drew(self):
        from salaah.duamenu import SAYINGS
        for item in self.items:
            for heading in item["cats"]:
                with self.subTest(item["ref"]):
                    self.assertIn(heading, SAYINGS,
                                  f"{item['ref']} is under {heading}, which is not a tile")


class NewHeadingsSpeakToTheirSubjectTest(unittest.TestCase):
    """The six headings Harry added when he redrew the sheet from twelve to eighteen.

    A heading passes the count check with any five narrations at all, so the count says
    nothing about whether Business holds anything about buying and selling. This reads what
    the sayings actually say, by words that would survive a reviewer swapping one narration
    for a better one on the same subject.
    """

    @classmethod
    def setUpClass(cls):
        cls.items = json.loads((ASSETS / "content" / "hadith" / "hadith.json")
                               .read_text(encoding="utf-8"))["items"]

    # The six, and a word each that a saying on that subject would be odd not to use.
    SUBJECTS = {
        "marriage": ("marri", "wedding", "wife", "husband", "divorc"),
        "business": ("buying", "selling", "seller", "buyer", "bargain", "earned", "sadaqa"),
        "justice": ("oppress", "wronged", "suspicion", "jealous", "sins"),
        "greetings": ("greet", "salaam", "meet your", "smiling"),
        "dress": ("garment", "izar", "silk", "shoe", "robe"),
        "health": ("health", "remedy", "disease", "sick", "plague", "honey"),
    }

    def test_each_new_heading_holds_sayings_about_its_own_subject(self):
        for heading, words in self.SUBJECTS.items():
            group = [i for i in self.items if heading in i["cats"]]
            on_subject = [i for i in group
                          if any(w in i["text"]["en"].lower() for w in words)]
            with self.subTest(heading):
                self.assertGreaterEqual(
                    len(on_subject), 3,
                    f"{heading} has {len(group)} sayings and only {len(on_subject)} "
                    f"mention any of {words}")

    def test_the_six_new_headings_are_all_actually_there(self):
        from salaah.duamenu import SAYINGS
        for heading in self.SUBJECTS:
            self.assertIn(heading, SAYINGS, f"{heading} is not one of the drawn tiles")
        self.assertEqual(18, len(SAYINGS))


class NoHeadingIsPaddedTest(unittest.TestCase):
    """No heading is filled out with the same saying wearing a different chain of narrators.

    This is the check none of the others were. Going from twelve headings to eighteen, the
    table padded three of them and said so in its own comments:

      * dress held Bukhari 5783, 5788 and 3665, all three on dragging a garment out of
        conceit, pairwise 0.69 to 0.77 alike by the measure below;
      * hajj held Bukhari 1773 and Muslim 3289, which are one narration from one narrator
        printed in both collections;
      * prayer held Muslim 1478 and Bukhari 646 -- congregation twenty-seven times over and
        twenty-five times over. Not a repeat: a board that deals two at a time can deal
        exactly that pair and put a contradiction in front of a seven-year-old with nothing
        to reconcile it.

    Every existing check passed all three. The hadith numbers differ, the Arabic differs, so
    no-duplicates was satisfied; each heading had its five, so the count was satisfied. What
    was wrong was not catchable by identity, only by similarity, so similarity is what this
    measures.

    The narrator line is cut off before comparing -- "Narrated Abu Huraira:" is shared by a
    quarter of the collection and is not part of what the saying says. The bar is the share of
    the SHORTER saying's words that the longer one also has, because a one-line narration
    inside a long one is still the same narration twice.
    """

    SAME = 0.55      # above what is shipped (0.50), well below the 0.77 that was

    # And the number does not do the whole job, which is worth writing down rather than
    # leaving for somebody to discover. Everything from about 0.40 up was read on a rendered
    # screen this release, because that is where the measure stops being able to tell apart:
    #
    #   caught by eye, removed       Bukhari 106/109 at 0.54, one ruling from two narrators
    #                                Muslim 5646 / Bukhari 6231 at 0.42, one etiquette twice
    #                                Bukhari 6076 inside 6064 at 0.40, nearly word for word
    #   caught by eye, kept          Muslim 3499/3529 at 0.42 -- freeing and marrying a slave
    #                                woman, against a ruling on remarriage. Different subjects
    #                                that share the word "married".
    #   the top of the file now      Bukhari 528 / Muslim 912 at 0.50, a river at your door
    #                                against blessings returned tenfold. Nothing in common but
    #                                "Allah's Messenger said" and a short text to divide by.
    #
    # So the bar below is a floor on gross duplication, and the band under it is a prompt to
    # go and look, not a pass.
    STOP = frozenset("the a an of and to in is was that for he his on at it be as with "
                     "said not i you they".split())

    @classmethod
    def setUpClass(cls):
        cls.items = json.loads((ASSETS / "content" / "hadith" / "hadith.json")
                               .read_text(encoding="utf-8"))["items"]

    def meat(self, said: str) -> set:
        """The words of the saying, without the chain or the little joining words."""
        said = re.sub(r"^[^:]{0,60}:", "", said)
        return {w for w in re.findall(r"[a-z']+", said.lower())
                if w not in self.STOP and len(w) > 2}

    def test_no_two_sayings_under_one_heading_say_the_same_thing(self):
        from salaah.duamenu import SAYINGS
        under = {kind: [i for i in self.items if kind in i["cats"]] for kind in SAYINGS}
        for kind, group in under.items():
            for one, two in itertools.combinations(group, 2):
                a, b = self.meat(one["text"]["en"]), self.meat(two["text"]["en"])
                if not a or not b:
                    continue
                alike = len(a & b) / min(len(a), len(b))
                with self.subTest(f"{kind}: {one['ref']} / {two['ref']}"):
                    self.assertLess(alike, self.SAME,
                                    f"{kind} shows {one['ref']} and {two['ref']} "
                                    f"{alike:.0%} alike; the heading is padded")

    def test_the_measure_would_catch_a_heading_padded_with_one_saying_twice(self):
        """The bar is only worth having if it bites, and this is the narration it was set on:
        Bukhari 5788 beside 5783, which is what the file used to carry."""
        pair = ('Narrated `Abdullah bin `Umar: Allah\'s Messenger said, "Allah will not look at '
                'the person who drags his garment behind him out of conceit".',
                'Narrated Abu Huraira: Allah\'s Messenger, "Allah will not look, on the Day of '
                'Resurrection, at a person who drags his Izar behind him out of conceit".')
        a, b = self.meat(pair[0]), self.meat(pair[1])
        alike = len(a & b) / min(len(a), len(b))
        self.assertGreaterEqual(alike, self.SAME,
                                f"the pair this bar exists to catch measures {alike:.0%}")
        # And the measure has to be able to tell two different sayings apart, or it would
        # catch everything and the bar above would just be a number that always passes.
        other = self.meat("Narrated Anas bin Malik: The most beloved garment to the Prophet "
                          "to wear was the Hibra, a kind of Yemenese cloth.")
        self.assertLess(len(a & other) / min(len(a), len(other)), self.SAME)


class SayingsCrossCheckTest(unittest.TestCase):
    """The build refuses to write a narration the second corpus does not carry. That refusal is
    the only thing standing between the mat and a line nobody has checked, so it is tested here
    rather than trusted -- on made-up Arabic, which is exactly what it exists to stop."""

    @classmethod
    def setUpClass(cls):
        """Read and run the build script's source, rather than importing it.

        Importing it by path goes through tools/__pycache__, and a stale .pyc there is read in
        preference to the file on disk. That is not hypothetical: it happened while these tests
        were being written -- the constant was put back to 12 in the source and the test went on
        reading 1 out of yesterday's bytecode, so a test measuring the safety bar reported on a
        bar that was not there. Reading the text leaves nothing to go stale.
        """
        import types
        path = Path(__file__).resolve().parent.parent / "tools" / "build_hadith_section.py"
        cls.build = types.ModuleType("build_hadith_section")
        cls.build.__file__ = str(path)      # it works out where the repo is from this
        exec(compile(path.read_text(encoding="utf-8"), str(path), "exec"), cls.build.__dict__)

    def test_it_strips_the_vowel_marks_before_comparing(self):
        """Two corpora never agree on diacritics. A check made on the raw string fails on a
        fatha, which is a check that gets switched off within the week."""
        with_marks = "قَالَ رَسُولُ اللَّهِ صَلَّى اللَّهُ عَلَيْهِ وَسَلَّمَ"
        without = "قال رسول الله صلى الله عليه وسلم"
        self.assertEqual(self.build.bare(with_marks), self.build.bare(without))
        self.assertNotIn("َ", self.build.bare(with_marks))

    def test_it_measures_the_longest_unbroken_run_and_not_the_whole_thing(self):
        """Which is the point of it: two compilations write the chain of narrators differently
        and the saying identically. Demanding the whole narration refused fourteen sound ones."""
        corpus = self.build.bare("زيد عن عمرو قال رسول الله صلى الله عليه وسلم انما الاعمال بالنيات")
        # Bared before splitting, the way the build does it: the folding of alef-maqsura is
        # part of the comparison, and a run measured on unfolded words breaks at the first
        # ya somebody spelt the other way.
        same_saying = self.build.bare(
            "بكر عن خالد قال رسول الله صلى الله عليه وسلم انما الاعمال بالنيات").split()
        self.assertNotIn(" ".join(same_saying), corpus, "the whole thing is not in the corpus")
        self.assertEqual(10, self.build.longest_run(same_saying, corpus),
                         "the saying is ten words and all ten are in the corpus")

    def test_a_wording_the_second_corpus_does_not_have_falls_under_the_bar(self):
        corpus = self.build.bare("قال رسول الله صلى الله عليه وسلم انما الاعمال بالنيات")
        invented = ("هذا كلام مخترع لم يقله احد قط وليس في اي كتاب من كتب الحديث ابدا "
                    "ولا رواه راو ولا سمعه سامع").split()
        run = self.build.longest_run(invented, corpus)
        self.assertLess(run, self.build.MATCH_WORDS,
                        f"invented Arabic matched {run} words and would have been written")

    def test_the_bar_is_set_where_a_chain_can_differ_but_a_saying_cannot(self):
        self.assertGreaterEqual(self.build.MATCH_WORDS, 8)
        self.assertGreaterEqual(self.build.MATCH_SHARE, 0.3)

    def test_it_mends_the_datasets_missing_full_stop_without_touching_a_word(self):
        said = self.build.tidy('Narrated Anas:The Prophet said, "None of you will have faith')
        self.assertEqual('Narrated Anas: The Prophet said, "None of you will have faith".', said)
        for word in ("Narrated", "Anas", "Prophet", "faith"):
            self.assertIn(word, said)
        self.assertEqual("Already whole.", self.build.tidy("Already whole."))


class SayingsSubjectsTest(unittest.TestCase):
    """The subjects Harry asked to have put back.

    The first table kept out narrations about slavery and about marital intimacy, which was my
    judgement and not his. He overruled it, and he was right to: the manumission hadiths in
    these two collections are overwhelmingly about FREEING people and about what is owed to
    anybody in your charge, and the intimacy ones are matters of ritual purity -- one of them
    being the standing proof that asking plainly about such things is not shameful.

    Checked by what the narrations SAY rather than by hadith number, so a reviewer swapping one
    for a better one of the same subject does not fail this.
    """

    @classmethod
    def setUpClass(cls):
        cls.items = json.loads((ASSETS / "content" / "hadith" / "hadith.json")
                               .read_text(encoding="utf-8"))["items"]

    def saying(self, *words):
        return [i for i in self.items
                if any(w in i["text"]["en"].lower() for w in words)]

    def test_the_section_speaks_about_freeing_people(self):
        found = self.saying("manumit", "emancipat", "set free", "set him free", "freeing")
        self.assertGreaterEqual(len(found), 3,
                                "the section says nothing about freeing a slave")
        self.assertGreater(len({i["cats"][0] for i in found}), 1,
                           "they are all filed under one heading")

    def test_it_speaks_about_what_is_owed_to_somebody_in_your_charge(self):
        found = self.saying("slave", "servant")
        self.assertTrue(any("expiation" in i["text"]["en"].lower()
                            or "reward" in i["text"]["en"].lower() for i in found),
                        "nothing on how somebody in your charge is to be treated")

    def test_it_speaks_about_marriage_and_the_washing_that_follows(self):
        found = self.saying("janaba", "bath", "husband", "wife", "married")
        self.assertGreaterEqual(len(found), 3, "the section avoids the subject entirely")

    def test_there_are_enough_of_them_that_a_heading_does_not_repeat_within_a_sitting(self):
        self.assertGreaterEqual(len(self.items), 70,
                                f"only {len(self.items)} sayings in the whole section")


class NothingHeldBackTest(unittest.TestCase):
    """The subjects I twice kept out on my own judgement, and Harry twice told me to put in.

    The second time was the explicit ones -- when the washing becomes obligatory, 'azl, a wife
    called to her husband's bed. I had drawn a line between language that was explicit and
    language that was instructive, which is a distinction I invented: a ruling about when a bath
    is compulsory cannot be made delicately and still be a ruling. These are printed in every
    copy of Bukhari and Muslim a family owns.

    Checked by subject rather than by hadith number, so a reviewer swapping one for a better one
    on the same subject does not fail this.
    """

    @classmethod
    def setUpClass(cls):
        cls.items = json.loads((ASSETS / "content" / "hadith" / "hadith.json")
                               .read_text(encoding="utf-8"))["items"]

    def about(self, *words):
        return [i for i in self.items
                if any(w in i["text"]["en"].lower() for w in words)]

    def test_the_washing_that_is_obligatory_after_intercourse_is_in(self):
        found = self.about("bath becomes compulsory", "bathing is obligatory",
                           "obligatory in case of", "take a bath")
        self.assertTrue(found, "the section will not say when the washing is due")

    def test_what_is_owed_between_a_husband_and_a_wife_is_in(self):
        found = self.about("to his bed", "calls his wife", "invites his wife")
        self.assertTrue(found, "nothing on what a husband and wife owe one another")

    def test_the_plain_language_ones_were_not_quietly_dropped(self):
        """The specific thing that was held back: narrations that name what they are about
        rather than talking round it."""
        plain = self.about("sexual intercourse", "coitus interruptus", "'azl",
                           "seminal", "tasted her sweetness")
        self.assertGreaterEqual(len(plain), 3,
                                "the explicit narrations are out again")

    def test_they_went_under_the_headings_they_belong_to(self):
        """Not swept into one heading to keep them together, which would be the same squeamish
        instinct wearing a different hat."""
        where = {i["cats"][0] for i in self.about(
            "sexual intercourse", "coitus interruptus", "'azl", "seminal",
            "tasted her sweetness", "to his bed")}
        self.assertIn("purification", where)
        self.assertIn("family", where)

    def test_they_came_through_the_same_two_corpora_as_everything_else(self):
        """Being asked for them is not a reason to lower the bar they clear."""
        for item in self.about("sexual intercourse", "coitus interruptus", "'azl",
                               "seminal", "tasted her sweetness", "to his bed"):
            with self.subTest(item["ref"]):
                self.assertTrue(item["ref"].startswith(("Sahih al-Bukhari ", "Sahih Muslim ")))
                self.assertEqual("hadith-api", item["from"])
                self.assertTrue(item["arabic"].strip())


class ItSaysWhyItWouldNotStartTest(unittest.TestCase):
    """A version that will not start has to leave a note somewhere the rollback cannot reach.

    1.51 crashed on the mat, the guard put 1.49 back and deleted the broken copy, and there was
    nothing left to look at -- not the code, not the traceback. A day went on working out that
    much. This is the test that it cannot happen the same way twice.
    """

    def mat(self, broken: str = "") -> Path:
        """A folder laid out like the mat's: salaah/, assets/, and run.sh's job done by hand.

        The assets are linked rather than copied, and Windows refuses to make a symlink
        without administrator rights or Developer Mode. Copying twenty-four megabytes four
        times instead would make the suite slower for everybody to buy a check that only
        means anything on Linux anyway, so this is skipped rather than worked around.
        """
        if not ON_LINUX:
            self.skipTest("the mat is simulated with a symlink, which Windows will not make "
                          "without administrator rights")
        import shutil, tempfile
        root = Path(tempfile.mkdtemp(prefix="matsim-"))
        self.addCleanup(shutil.rmtree, root, True)
        shutil.copytree(ASSETS.parent / "salaah", root / "salaah",
                        ignore=shutil.ignore_patterns("__pycache__"))
        # Linked rather than copied: the mat's assets are twenty-four megabytes and this test
        # does not care what is in them, only that the folder is the one an update replaces.
        os.symlink(ASSETS, root / "assets", target_is_directory=True)
        if broken:
            (root / "salaah" / broken).write_text(
                "raise RuntimeError('a deliberately broken release')\n", encoding="utf-8")
        return root

    def start(self, root: Path):
        import subprocess
        env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
        return subprocess.run([sys.executable, "-m", "salaah", "--quit-after", "1"],
                              cwd=root, env=env, capture_output=True, text=True, timeout=180)

    def test_a_second_copy_will_not_start_while_one_is_already_running(self):
        """THE AZAAN PLAYING TWICE, from the other end.

        Two copies of this app run side by side without either knowing. They do not share a
        window, so you see one; they do not share a clock, so each calls the azaan on its own;
        they do not share a stop button, so stopping one leaves the other sounding. Harry: "i
        press stop and there is another azaan playing i press stop again". His crash log has
        pairs of identical lines -- same second, same exit code, same uptime -- which one
        process cannot write and two can.

        THE GUARD IS IN THE APP, NOT IN run.sh, and this test is why that distinction is worth
        a test rather than a comment. Asked what it was running, his mat said
        `/usr/bin/python3 -m salaah` with no run.sh in it at all. A lock in run.sh is a lock
        that way of starting walks past.

        So: two real processes, started the way he starts them. The second has to leave
        quietly and WITH EXIT 0 -- a second copy is somebody opening the app on a mat that is
        already up, not a fault, and a non-zero exit would write a false line into
        crash-log.txt and set run.sh's restart guard chasing it.
        """
        import subprocess
        import tempfile
        root = self.mat()
        # The lock lives under the temp folder, so the test gets one of its own rather than
        # fighting whatever else is on this machine.
        elsewhere = tempfile.mkdtemp(prefix="matlock-")
        self.addCleanup(__import__("shutil").rmtree, elsewhere, True)
        # HOME as well as TMPDIR, and that is not tidiness. These are REAL copies of the app,
        # started the way the mat starts it, so they run with save_settings on and write to
        # ~/.salaah like a real mat does. Pointed at the true home they left a called.json
        # behind in it -- which the next suite run would read back as "these prayers have been
        # called today". A test that writes into the machine it is testing on is a test that
        # hands its own state to the next one.
        env = dict(os.environ, QT_QPA_PLATFORM="offscreen", TMPDIR=elsewhere, HOME=elsewhere)
        first = subprocess.Popen([sys.executable, "-m", "salaah", "--quit-after", "20"],
                                 cwd=root, env=env, stdout=subprocess.PIPE,
                                 stderr=subprocess.PIPE, text=True)
        self.addCleanup(first.kill)
        import time
        for _ in range(100):                       # wait for it to have taken the lock
            if (Path(elsewhere) / f"salaah-{os.getuid()}.lock").exists():
                break
            if first.poll() is not None:
                self.fail(f"the first copy exited at once: {first.communicate()[1][-2000:]}")
            time.sleep(0.1)
        time.sleep(1.0)

        second = subprocess.run([sys.executable, "-m", "salaah", "--quit-after", "20"],
                                cwd=root, env=env, capture_output=True, text=True, timeout=180)
        self.assertEqual(0, second.returncode,
                         f"a second copy exited {second.returncode}, which run.sh would treat "
                         f"as a crash:\n{second.stderr[-2000:]}")
        self.assertIn("already running", second.stderr)
        self.assertIsNone(first.poll(), "the first copy was taken down by the second")

        # And the hatch, for somebody who genuinely wants two.
        allowed = subprocess.run([sys.executable, "-m", "salaah", "--quit-after", "1"],
                                 cwd=root, env=dict(env, SALAAH_ALLOW_TWO="1"),
                                 capture_output=True, text=True, timeout=180)
        self.assertNotIn("already running", allowed.stderr,
                         "SALAAH_ALLOW_TWO did not let a second copy through")

    def test_a_release_that_will_not_import_writes_the_reason_down(self):
        """A module that will not import is the likeliest way a release fails, and it happens
        while __main__'s own imports are running -- which is why the net has to be round the
        import of main() and not just round the call to it. The first version of this file had
        it the other way round and wrote an empty log."""
        root = self.mat(broken="theme.py")
        done = self.start(root)
        self.assertNotEqual(0, done.returncode, "the guard would not have rolled this back")
        log = root / "startup-error.log"
        self.assertTrue(log.is_file(), f"nothing written down. stderr was:\n{done.stderr[-600:]}")
        said = log.read_text(encoding="utf-8")
        self.assertIn("a deliberately broken release", said, "the log does not name the error")
        self.assertIn("version", said, "the log does not say which version it was")

    def test_the_note_survives_the_rollback_that_follows(self):
        """The guard throws salaah/ and assets/ away and puts the previous ones back. The log
        sits outside both, which is the whole reason it is where it is."""
        import shutil
        root = self.mat(broken="theme.py")
        self.start(root)
        log = root / "startup-error.log"
        self.assertTrue(log.is_file())
        # What put_the_old_one_back does: both folders thrown away and the old ones put back.
        shutil.rmtree(root / "salaah")
        self.assertTrue((root / "assets").is_symlink(), "about to delete the real assets")
        (root / "assets").unlink()
        shutil.copytree(ASSETS.parent / "salaah", root / "salaah",
                        ignore=shutil.ignore_patterns("__pycache__"))
        os.symlink(ASSETS, root / "assets", target_is_directory=True)
        self.assertTrue(log.is_file(), "the rollback took the only record of why with it")
        self.assertIn("a deliberately broken release", log.read_text(encoding="utf-8"))

    def test_a_release_that_starts_properly_leaves_no_note(self):
        """A log that appears every time is a log nobody reads."""
        root = self.mat()
        done = self.start(root)
        self.assertEqual(0, done.returncode, done.stderr[-600:])
        self.assertFalse((root / "startup-error.log").is_file(),
                         "a clean start wrote an error log")

    def test_the_trial_is_short_enough_that_touching_the_mat_cannot_undo_an_update(self):
        """The guard reverts a version started a second time without having settled, so the
        trial is also the window in which switching the mat off loses the update. At sixty
        seconds that window swallowed two releases. A version that has kept an event loop
        running this long has started; past that the trial protects against nothing."""
        from salaah.update import Installer
        self.assertLessEqual(Installer.SETTLES, 15,
                             f"{Installer.SETTLES}s is long enough to lose an update in")
        self.assertGreaterEqual(Installer.SETTLES, 5,
                                "too short to notice a release that dies on startup")






class TheWorldMapIsTheSameProjectionTest(unittest.TestCase):
    """Qibla Quest's map, recoloured at 2.44.

    qibla_quest.py: "A REDRAWN MAP INVALIDATES EVERY POINT HERE. There is nothing in the app
    that can notice, because a fraction is a valid fraction wherever it lands." It has happened
    twice. So the five cities are checked against the drawing rather than taken on trust.
    """

    PATH = ASSETS / "children" / "qibla-quest.png"

    @classmethod
    def setUpClass(cls):
        from PIL import Image
        import numpy as np
        with Image.open(cls.PATH) as opened:
            cls.map = np.asarray(opened.convert("RGBA")).astype(int)

    def test_the_paper_is_cut_away_and_the_continents_are_in_colour(self):
        from salaah.filmsheet import KEEP, how_it_turns
        from salaah.qt import QtGui
        clear = self.map[:, :, 3] < 128
        self.assertGreater(float(clear.mean()), 0.5,
                           f"only {clear.mean():.0%} of the map lets the page through")
        self.assertEqual(KEEP, how_it_turns(QtGui.QPixmap(str(self.PATH))),
                         "the mat would turn the map over after dark and the land would "
                         "come out magenta")

    def test_every_city_still_lands_on_the_land(self):
        """Measured under the pin the game draws -- a filled disc of px(16) on a 1920-wide
        screen -- rather than one pixel, because a city is a dot on a coastline and the dot is
        what a child sees. Jakarta is the tightest: a sixth of its pin is Java, which is what a
        thin island looks like, against nothing at all for a pin in open sea."""
        import numpy as np
        from salaah.qibla_quest import ROUNDS
        tall, wide = self.map.shape[:2]
        radius = max(4, round(16 * wide / 1920))
        down, across = np.ogrid[:tall, :wide]
        land = self.map[:, :, 3] >= 128
        for round_ in ROUNDS:
            with self.subTest(round_.city):
                x, y = int(round_.point[0] * wide), int(round_.point[1] * tall)
                pin = (across - x) ** 2 + (down - y) ** 2 <= radius * radius
                on = float(land[pin].mean())
                self.assertGreater(on, 0.05,
                                   f"{round_.city} has {on:.0%} of its pin on land: the map "
                                   f"has been redrawn on a different projection and every "
                                   f"point in qibla_quest.py has to be measured again")


class ThreeScreenModesTest(unittest.TestCase):
    """Light, dark and colour, and nothing else.

    Harry, 18 November 2026: "remove auto from screen mode selection. keep it simple 3 modes to
    choose from", and "colour theme will sit on black".
    """

    def setUp(self):
        from salaah import theme
        self.theme = theme
        was = theme.palette()
        self.addCleanup(lambda: setattr(theme._Current, "palette", was))

    def test_there_are_three_and_auto_is_not_one_of_them(self):
        self.assertEqual(("light", "dark", "colour"), self.theme.MODES)

    def test_colour_is_a_light_palette_of_ink_on_cream(self):
        """3.09: the coloured theme moved from black to cream parchment. Dark ink #20463F on
        cream #FDF8EC, `dark` false, so black-on-white drawings are drawn the same way."""
        self.theme.set_mode("colour")
        self.assertFalse(self.theme.is_dark(), "the colour page is still black")
        self.assertTrue(self.theme.is_colour())
        self.assertEqual("#FDF8EC", self.theme.palette().paper.upper())
        self.assertEqual("#20463F", self.theme.palette().ink.upper())
        self.assertEqual("#986C28", self.theme.palette().line.upper())

    def test_only_colour_says_it_is_colour(self):
        for mode, expected in (("light", False), ("dark", False), ("colour", True)):
            with self.subTest(mode):
                self.theme.set_mode(mode)
                self.assertEqual(expected, self.theme.is_colour())

    def test_set_dark_cannot_reach_the_colour_palette(self):
        """A good deal of the suite switches the screen with set_dark, and none of it means
        colour by it."""
        self.theme.set_mode("colour")
        self.theme.set_dark(True)
        self.assertFalse(self.theme.is_colour())
        self.assertTrue(self.theme.is_dark())

    def test_an_unknown_mode_lands_on_light(self):
        self.theme.set_mode("mauve")
        self.assertFalse(self.theme.is_dark())

    def test_a_mat_that_still_says_auto_keeps_the_screen_it_had(self):
        """AUTO'S LAST DECISION, and the reason it is not simply deleted. Auto was the default,
        so every mat that has never been touched says it -- including Harry's. Dropping it
        without this would move everybody to the fallback at whatever moment they happened to
        upgrade: a white screen at Fajr for somebody who chose auto precisely so that would
        not happen."""
        from datetime import datetime
        for hour, expected in ((20, "dark"), (2, "dark"), (12, "light"), (9, "light")):
            with self.subTest(hour=hour):
                self.assertEqual(expected, self.theme.resolve_auto(
                    "auto", datetime(2026, 11, 18, hour, 0), {}))

    def test_it_uses_maghrib_and_sunrise_when_it_has_them(self):
        from datetime import time
        times = {"sunrise": time(7, 30), "maghrib": time(16, 8)}
        from datetime import datetime
        self.assertEqual("dark", self.theme.resolve_auto(
            "auto", datetime(2026, 11, 18, 16, 30), times))
        self.assertEqual("light", self.theme.resolve_auto(
            "auto", datetime(2026, 11, 18, 15, 30), times))

    def test_a_mode_that_is_already_one_of_the_three_is_left_alone(self):
        from datetime import datetime
        for mode in self.theme.MODES:
            with self.subTest(mode):
                self.assertEqual(mode, self.theme.resolve_auto(
                    mode, datetime(2026, 11, 18, 20, 0), {}))

    def test_a_new_mat_starts_dark(self):
        """Light is the conventional default and the wrong one here. This is a prayer mat, the
        first thing it is used for in a day is Fajr, and Fajr at Bury in November is twenty
        past five in the morning. Auto carried that; with auto gone the default has to."""
        from salaah.settings import Settings
        self.assertEqual("dark", Settings().theme)

    def test_every_mode_has_a_word_for_itself(self):
        """In the nine packs that carry the screen-mode wording at all. ARABIC CARRIES NONE OF
        IT -- not the heading, not light, not dark -- so that row has always shown the English
        through pack.t's fallback, and a lone Arabic "colour" would make it half translated.
        Written down rather than quietly fixed."""
        import json
        packs = Path(__file__).resolve().parent.parent / "assets" / "content" / "packs"
        for pack in sorted(packs.iterdir()):
            if not (pack / "pack.json").is_file():
                continue
            ui = json.loads((pack / "pack.json").read_text(encoding="utf-8")).get("ui", {})
            if "settings.theme_light" not in ui:
                self.assertEqual("ar", pack.name,
                                 f"{pack.name} has lost its screen-mode wording")
                continue
            with self.subTest(pack.name):
                for mode in ("light", "dark", "colour"):
                    self.assertIn(f"settings.theme_{mode}", ui, f"no word for {mode}")
                self.assertNotIn("settings.theme_auto", ui,
                                 "the wording for a mode that no longer exists")


class TheColouredMosquesTest(unittest.TestCase):
    """Harry's coloured mosques, which only the colour theme shows.

    Six drawings: the five-arch front page and the 2, 3, 4 and 6 archway pages behind the
    prayers. NOTHING IS REPLACED -- the light and dark mats go on using exactly what they used
    before, and a mat that never selects colour cannot tell this release happened.
    """

    FOLDERS = ("mosque", "prayers/fajr", "prayers/dhuhr", "prayers/asr",
               "prayers/maghrib", "prayers/isha")

    def described(self, folder):
        import json
        return json.loads((ASSETS / folder / "mosque.json").read_text(encoding="utf-8"))

    def test_every_mosque_has_a_coloured_one_beside_it(self):
        for folder in self.FOLDERS:
            with self.subTest(folder):
                block = self.described(folder).get("colour")
                self.assertIsNotNone(block, "no colour block in this drawing's description")
                picture = ASSETS / folder / block["image"]
                self.assertTrue(picture.is_file(), f"{picture.name} is missing")

    def test_the_night_behind_them_is_cut_away(self):
        """Or the mat paints a sky nothing can see. The stars and the moon are drawn UNDER the
        mosque -- that is how the black-and-white ones get theirs -- so a drawing with its own
        solid black sky hides them, and the colour mat had no moon until this was cut."""
        from PIL import Image
        import numpy as np
        for folder in self.FOLDERS:
            with self.subTest(folder):
                block = self.described(folder)["colour"]
                with Image.open(ASSETS / folder / block["image"]) as opened:
                    picture = np.asarray(opened.convert("RGBA"))
                sky = picture[:, :, 3] < 128
                self.assertGreater(float(sky.mean()), 0.4,
                                   f"only {sky.mean():.0%} of this drawing lets the sky "
                                   f"through")

    def test_they_are_in_colour_and_the_right_size(self):
        """The boxes in mosque.json are in the picture's own pixels, so a drawing of another
        size puts every arch, the clock and both minarets somewhere else."""
        from salaah.render import has_colour
        from salaah.qt import QtGui
        for folder in self.FOLDERS:
            with self.subTest(folder):
                block = self.described(folder)["colour"]
                picture = QtGui.QPixmap(str(ASSETS / folder / block["image"]))
                self.assertFalse(picture.isNull(), "the mat cannot read this drawing")
                self.assertEqual((1920, 1080), (picture.width(), picture.height()))
                self.assertTrue(has_colour(picture), "this drawing is not in colour")

    def test_the_front_page_writes_its_own_names(self):
        """The whole point of it. The painted mosques carry the five prayer names in the
        artwork, which is why there are ten of them, one per language. Harry's coloured one has
        empty arches and the app writes the names in from the pack -- so one picture serves all
        ten, and nine files stop existing the day he is happy to drop them."""
        block = self.described("mosque")["colour"]
        self.assertNotEqual("drawn", block.get("names"),
                            "the colour front page still claims to carry its own names")
        self.assertEqual({}, block.get("images"),
                         "the colour front page still has a drawing per language")

    def test_the_dome_asks_for_light_lettering(self):
        """Harry: "when displaying time on dome in coloured version, change font colour to
        white". The drawing says its dome is dark and mosque.clock_ink turns that into white."""
        for folder in self.FOLDERS:
            with self.subTest(folder):
                block = self.described(folder)["colour"]
                self.assertEqual("light", block.get("clock", {}).get("ink"),
                                 "this coloured dome would take dark red lettering")

    def test_the_light_and_dark_mats_are_untouched(self):
        """Everything the colour block changes, it changes for the colour theme alone."""
        for folder in self.FOLDERS:
            with self.subTest(folder):
                described = self.described(folder)
                self.assertNotIn("colour", described["image"],
                                 "the drawing everybody else sees is the coloured one")
                self.assertTrue((ASSETS / folder / described["image"]).is_file())


class PrayerPagesMatchTheSchoolTest(unittest.TestCase):
    """Harry's five new prayer pages: one arch per unit of that prayer, and no words on them.

    The drawings arrived with the units written into them -- "4 SUNNAH", "3 WITR" -- and the
    numbers were right. They are not in the drawings any more, because the mat speaks seven
    languages and a picture only speaks one; tools/build_prayer_pages.py takes the lettering out
    and salaah/mosque.py writes it back from the pack. What is left in the drawing is the SHAPE,
    and the one thing the shape still has to get right is how many arches there are. These check
    that, and that the words really did come out.
    """

    FOLDER = ASSETS / "prayers"

    def setUp(self):
        if not self.FOLDER.is_dir():
            self.skipTest("the prayer pages have not been built")
        self.school = CONTENT.schools["hanafi"]

    def described(self, prayer: str) -> dict:
        return json.loads((self.FOLDER / prayer / "mosque.json").read_text(encoding="utf-8"))

    def test_every_prayer_has_a_page(self):
        for prayer in PRAYERS:
            with self.subTest(prayer):
                self.assertTrue((self.FOLDER / prayer / "mosque.json").is_file(),
                                f"{prayer} has no drawing")
                self.assertTrue((self.FOLDER / prayer / "mosque.png").is_file(),
                                f"{prayer} has a description but no picture")

    def test_one_arch_for_each_unit_of_that_prayer(self):
        """The arches are matched to the units by POSITION, so a drawing with five arches for a
        four-unit prayer would put Fardh where Nafl should be. There is nothing in the picture
        to catch that at the time: the words come from the pack now and would be written into
        whatever arches were there."""
        for prayer in PRAYERS:
            with self.subTest(prayer):
                arches = self.described(prayer)["arches"]
                units = self.school.prayers[prayer]
                self.assertEqual(len(units), len(arches),
                                 f"{prayer} is prayed in {len(units)} parts and its drawing has "
                                 f"{len(arches)} arches")

    def test_the_arches_run_left_to_right_in_the_order_they_are_prayed(self):
        """They are numbered "1" upwards and read off by position, so the numbering has to
        follow the drawing across the page rather than any order the builder happened to find
        the shapes in."""
        for prayer in PRAYERS:
            with self.subTest(prayer):
                arches = self.described(prayer)["arches"]
                order = [arches[str(i)]["box"][0] for i in range(1, len(arches) + 1)]
                self.assertEqual(sorted(order), order,
                                 f"{prayer}'s arches are not numbered across the page: {order}")

    def test_the_arches_are_empty(self):
        """The words are gone from the picture: nothing is drawn inside an opening.

        IT USED TO ASK A DIFFERENT QUESTION, and the question is what went stale rather than
        the answer. Up to 2.40 an arch was a flat black shape in a flat white wall, so "fill in
        the dark part of the box and call any white inside it lettering" worked. The 2.41
        mosque is brickwork: filling the dark part of the box closes a ring of mortar round
        every brick in the corners of the box and calls each brick a word.

        So the opening is found the way the builder finds it -- as a shape -- and then eaten in
        from its edge before anything is counted, which keeps the arch's own white stonework
        out of it. A word drawn in the middle of an opening survives that; the rim does not.
        """
        for prayer in PRAYERS:
            with self.subTest(prayer):
                no_lettering_inside_an_arch(self, self.FOLDER / prayer, self.described(prayer))


    def test_nothing_is_written_on_the_dome(self):
        """The five pages write the prayer's name on the dome from the pack, so the drawing
        must not be carrying one. Proved by the dome being the SAME PICTURE in all five: a name
        is the one thing that could differ there, and five drawings that agree cannot all be
        carrying a different word.

        WITHIN ONE PIXEL, which the old exact comparison could not be. Up to 2.40 the five came
        off one render and were the same byte for byte above the arches. The 2.41 four were
        rasterised separately, so every mortar line in the brickwork lands a pixel either way
        and an exact comparison calls thirty thousand of those a leftover name. A letter is
        thicker than one pixel; a line that has shifted by one is not.

        Measured over the clock box -- where the name is written, and where it was written in
        the drawings these replaced. Across all five it comes to nought.
        """
        missing = no_scipy()
        if missing:
            self.skipTest(missing)
        from PIL import Image
        import numpy as np
        from scipy import ndimage
        ink = {p: np.asarray(Image.open(self.FOLDER / p / "mosque.png").convert("L")) > 128
               for p in PRAYERS}
        grown = {p: ndimage.binary_dilation(v, np.ones((3, 3), bool)) for p, v in ink.items()}
        first = PRAYERS[0]
        x0, y0, x1, y1 = self.described(first)["clock"]["box"]
        for prayer in PRAYERS[1:]:
            with self.subTest(prayer):
                apart = ((ink[prayer] & ~grown[first]) | (ink[first] & ~grown[prayer]))
                here = int(apart[y0:y1, x0:x1].sum())
                self.assertEqual(0, here,
                                 f"{prayer}'s dome differs from {first}'s in {here} pixels that "
                                 f"are not a line shifted by one: something is written on it")

    def test_the_sky_is_cut_out_of_all_of_them(self):
        """They say "sky": true, which means the app paints the sun, the moon, the stars and the
        birds BEHIND the drawing. If the sky were still painted into the picture there would be
        nothing to see them through."""
        from PIL import Image
        import numpy as np
        for prayer in PRAYERS:
            with self.subTest(prayer):
                described = self.described(prayer)
                self.assertTrue(described.get("sky"), f"{prayer} does not ask for a sky")
                alpha = np.asarray(Image.open(self.FOLDER / prayer / "mosque.png")
                                   .convert("RGBA"))[:, :, 3]
                self.assertEqual(0, int(alpha[2, 2]), f"{prayer}'s corner is not see-through")
                clear = float((alpha == 0).mean())
                self.assertGreater(clear, 0.3, f"only {clear:.0%} of {prayer} is sky")


class TheNewFrontDoorTest(unittest.TestCase):
    """The MySalaah animation Harry drew for the front of the mat.

    It brings no sun, moon or stars of its own -- he asked for the app's -- so the sky has to be
    see-through, and it has to be see-through in the SAME PLACES in every frame. The first build
    worked the sky out frame by frame, and the flood fill disagreed with itself by a pixel along
    the building's soft edge, so the outline crawled all the way round.
    """

    FOLDER = ASSETS / "welcome"

    def setUp(self):
        if not (self.FOLDER / "mosque.gif").is_file():
            self.skipTest("the front door has no film")
        self.described = json.loads((self.FOLDER / "mosque.json").read_text(encoding="utf-8"))

    def frames(self):
        from PIL import Image
        import numpy as np
        film = Image.open(self.FOLDER / "mosque.gif")
        for i in range(getattr(film, "n_frames", 1)):
            film.seek(i)
            yield np.asarray(film.convert("RGBA"))

    def test_the_app_paints_the_sky(self):
        self.assertTrue(self.described.get("sky"),
                        "the front door says it brings its own sky, and it brings none")

    def test_every_frame_is_see_through_in_the_same_places(self):
        import numpy as np
        first = None
        for i, frame in enumerate(self.frames()):
            clear = frame[:, :, 3] == 0
            if first is None:
                first = clear
                self.assertGreater(float(clear.mean()), 0.3,
                                   f"only {clear.mean():.0%} of the film is sky")
                continue
            apart = int((clear != first).sum())
            self.assertEqual(0, apart, f"frame {i} cuts the sky out in {apart} places frame "
                                       f"one does not: the outline crawls")

    def test_the_film_and_the_still_are_the_same_canvas(self):
        """Every box on the screen -- the clock on the dome, the name the walk aims at -- was
        measured on the still, so a film on a different canvas would move the picture out from
        under them."""
        from PIL import Image
        still = Image.open(self.FOLDER / self.described["image"])
        film = Image.open(self.FOLDER / "mosque.gif")
        self.assertEqual(list(still.size), self.described["size"])
        self.assertEqual(still.size, film.size)

    def test_the_clock_sits_on_the_dome(self):
        """Dark numbers on a solid white dome. Checked by looking: every pixel of the box the
        time is written in should be part of the building, and light."""
        from PIL import Image
        import numpy as np
        picture = np.asarray(Image.open(self.FOLDER / self.described["image"]).convert("RGBA"))
        x0, y0, x1, y1 = self.described["clock"]["box"]
        box = picture[y0:y1, x0:x1]
        self.assertEqual(0, int((box[:, :, 3] == 0).sum()),
                         "part of the clock box is sky: the time would be written on nothing")
        self.assertGreater(int(box[:, :, :3].min()), 170,
                           "the clock box is not on clear dome")
        self.assertEqual("dark", self.described["clock"].get("ink"),
                         "light numbers on a white dome")


def a_digit_would_read_on_the_dome(case, folder, described):
    """Whether the lettering can be seen where it is written.

    It asked for a blank dome until 2.42 -- not one pixel under 170 anywhere in the clock box.
    That held for a dome drawn as one flat white shape and not for a tiled one: the 2.41 dome
    is brickwork, a sixth of the box is mortar line, and a rule that calls that illegible calls
    the drawing illegible for having any detail.

    Nor can a box be asked to sit wholly on the dome any more. The lettering is half as big
    again at 2.42, so the box reaches up to where the dome is curving away and its top corners
    are sky -- twenty-one pixels of it, out of a hundred and thirty thousand, in corners where
    no letter goes.

    So this asks the two things that are still true of the BOX, which is all a box can answer:
    the time is dark on a pale dome, and the band the lettering is centred in is dome rather
    than pattern. Whether the lettering itself lands on the dome is a question about drawn
    words in ten languages, and it is asked in test_ui's LetteringOnTheDomeTest, where there
    is a Qt to draw them with. That test is the one that matters; this is the cheap half.
    """
    from PIL import Image
    import numpy as np
    picture = np.asarray(Image.open(folder / described["image"]).convert("RGBA"))
    x0, y0, x1, y1 = described["clock"]["box"]
    box = picture[y0:y1, x0:x1]
    case.assertEqual("dark", described["clock"].get("ink"), "the time is not dark on a pale dome")
    pale = box[:, :, :3].min(axis=2) > 170
    tall = y1 - y0
    middle = pale[int(tall * 0.2):int(tall * 0.8)]
    case.assertGreater(float(middle.mean()), 0.8,
                       f"the band the lettering sits in is only {middle.mean():.0%} pale dome: "
                       f"the time would be written over the pattern")
    case.assertGreater(float(pale.mean()), 0.75,
                       f"the clock box is only {pale.mean():.0%} pale dome")


def no_lettering_inside_an_arch(case, folder, described):
    """Nothing is drawn inside these openings; the app writes what goes in them.

    The opening is found as a shape and then eaten in from its edge, the way the builder finds
    it. Filling the dark part of the box instead -- which is what this did until 2.41 -- closes
    a ring of mortar round every brick in the box's corners and calls each brick a word.
    """
    missing = no_scipy()
    if missing:
        case.skipTest(missing)
    from PIL import Image
    import numpy as np
    from scipy import ndimage
    block = np.ones((9, 9), bool)
    grey = np.asarray(Image.open(folder / described["image"]).convert("L"), dtype=np.uint8)
    white = grey > 128
    building = ndimage.binary_fill_holes(ndimage.binary_closing(white, structure=block))
    openings = ndimage.binary_opening(building & ~white, structure=block)
    for name, arch in described["arches"].items():
        with case.subTest(name):
            x0, y0, x1, y1 = arch["box"]
            here = openings[y0:y1, x0:x1]
            labels, count = ndimage.label(here)
            case.assertTrue(count, f"{name}: no opening inside the box")
            sizes = ndimage.sum(here, labels, range(1, count + 1))
            opening = ndimage.binary_fill_holes(labels == int(np.argmax(sizes)) + 1)
            inside = ndimage.binary_erosion(opening, structure=np.ones((21, 21), bool))
            left = int((white[y0:y1, x0:x1] & inside).sum())
            case.assertEqual(0, left, f"{name} has {left} pixels of lettering in it")


class MainPageIsDrawnLikeTheOthersTest(unittest.TestCase):
    """The Salaah menu: five arches with the five names drawn in them, the clock on the dome.

    IT SAID THE OPPOSITE UNTIL 2.41, and had been failing for saying it since 1.84. 1.63
    replaced a drawing that had the names written into it in English with one that arrived
    empty, so the app could write them from the pack; 1.84 replaced THAT with ten drawings,
    one per language, names printed in, and these were never caught up with. Six of the core
    suite's standing failures were this class asking a 1.63 question about a 1.84 drawing.

    So the claims turn round: every arch HAS a name in it, and the drawing says where that name
    sits, because that band is the only part of an arch the app may turn green.
    """

    FOLDER = ASSETS / "mosque"

    def setUp(self):
        self.described = json.loads((self.FOLDER / "mosque.json").read_text(encoding="utf-8"))

    def test_an_arch_for_each_prayer_in_the_order_of_the_day(self):
        arches = self.described["arches"]
        self.assertEqual(list(PRAYERS), list(arches))
        across = [arches[p]["box"][0] for p in PRAYERS]
        self.assertEqual(sorted(across), across,
                         f"the arches are not in the order of the day across the page: {across}")

    def test_every_arch_has_a_name_drawn_in_it(self):
        """Five blank arches is what a half-built drawing looks like, and the app would write
        nothing over them because it has been told the drawing has its own."""
        missing = no_scipy()
        if missing:
            self.skipTest(missing)
        from PIL import Image
        import numpy as np
        from scipy import ndimage
        self.assertEqual("drawn", self.described.get("names"),
                         "the drawing does not say it carries its own names")
        grey = np.asarray(Image.open(self.FOLDER / self.described["image"]).convert("L"))
        white = grey > 128
        building = ndimage.binary_fill_holes(
            ndimage.binary_closing(white, structure=np.ones((9, 9), bool)))
        openings = ndimage.binary_opening(building & ~white, structure=np.ones((9, 9), bool))
        for name, arch in self.described["arches"].items():
            with self.subTest(name):
                x0, y0, x1, y1 = arch["box"]
                here = ndimage.binary_fill_holes(openings[y0:y1, x0:x1])
                inside = ndimage.binary_erosion(here, structure=np.ones((21, 21), bool))
                ink = int((white[y0:y1, x0:x1] & inside).sum())
                self.assertGreater(ink, 500, f"the {name} arch has nothing written in it")

    def test_it_says_which_part_of_an_arch_may_be_turned_green(self):
        """The app turns the drawn name green by MULTIPLYING a rectangle of the picture, so
        white inside that rectangle goes green whether it is a letter or the arch's own stone.
        The drawing gives the rectangle, measured off all ten languages when it was built."""
        band = self.described.get("text", {}).get("name")
        self.assertIsNotNone(band, "the drawing does not say where its names sit")
        left, top, right, bottom = band
        self.assertLess(left, right, "the band has no width")
        self.assertLess(top, bottom, "the band has no height")
        self.assertGreater(left, 0, "the band reaches the side of the box, where the stone is")
        self.assertLess(right, 1, "the band reaches the side of the box, where the stone is")
        self.assertGreater(top, 0.3, "the band reaches up into the arch's curve")
        self.assertLessEqual(bottom, 1.0)

    def test_the_clock_is_on_dome_a_digit_would_read_on(self):
        a_digit_would_read_on_the_dome(self, self.FOLDER, self.described)

    def test_the_app_paints_the_sky_and_the_minarets_can_glow(self):
        from PIL import Image
        import numpy as np
        self.assertTrue(self.described.get("sky"), "the main page does not ask for a sky")
        alpha = np.asarray(Image.open(self.FOLDER / self.described["image"]).convert("RGBA"))[:, :, 3]
        self.assertEqual(0, int(alpha[2, 2]), "the corner is not see-through")
        self.assertEqual({"left", "right"}, set(self.described.get("minarets", {})),
                         "no minaret tops to glow when no prayer is due")


class KalimaDrawingTest(unittest.TestCase):
    """Harry's new six-kalima drawing, built by the same tool as the main prayer page.

    Until 1.64 this was the last of the old artwork -- outlines at 1624 by 853 with the numbers
    drawn in -- and it no longer matched the mosque it is meant to echo. The gap was recorded
    in TwoMosquesTest with a note saying to put the checks back when he redrew it; this is that.
    """

    FOLDER = ASSETS / "kalima"

    def setUp(self):
        self.described = json.loads((self.FOLDER / "mosque.json").read_text(encoding="utf-8"))

    def test_six_arches_numbered_across_the_page(self):
        arches = self.described["arches"]
        self.assertEqual([str(i) for i in range(1, 7)], list(arches))
        across = [arches[str(i)]["box"][0] for i in range(1, 7)]
        self.assertEqual(sorted(across), across, f"not in order across the page: {across}")

    def test_the_arches_are_empty(self):
        """The numbers are the app's now, so nothing may be drawn inside an opening."""
        no_lettering_inside_an_arch(self, self.FOLDER, self.described)

    @staticmethod
    def landmarks(path):
        """Where the two minaret tips and the top of the dome are in a drawing.

        The topmost drawn pixel in each third of the picture, and how far across it sits. Not
        a pixel-by-pixel comparison: the two drawings were exported separately and their edges
        disagree by a pixel all the way round, which is forty thousand pixels of "difference"
        and nothing anybody can see. Where the landmarks land is the thing that matters, and
        it is what shows if one building sits higher or further over than the other.
        """
        from PIL import Image
        import numpy as np
        solid = np.asarray(Image.open(path).convert("RGBA"))[:, :, 3] > 40
        wide = solid.shape[1]
        out = {}
        for name, low, high in (("left", 0, wide // 4), ("dome", wide // 4, 3 * wide // 4),
                                ("right", 3 * wide // 4, wide)):
            band = solid[:, low:high]
            rows = np.nonzero(band.any(axis=1))[0]
            top = int(rows.min())
            xs = np.nonzero(band[top])[0]
            out[name] = (low + int(xs.mean()), top)
        return out

    def test_it_is_the_same_building_in_the_same_place_as_the_mosque(self):
        here = json.loads((ASSETS / "mosque" / "mosque.json").read_text(encoding="utf-8"))
        self.assertEqual(here["size"], self.described["size"], "drawn at different sizes")
        mosque = self.landmarks(ASSETS / "mosque" / "mosque.png")
        kalima = self.landmarks(self.FOLDER / "mosque.png")
        for part in ("left", "dome", "right"):
            with self.subTest(part):
                across = abs(mosque[part][0] - kalima[part][0])
                down = abs(mosque[part][1] - kalima[part][1])
                self.assertLess(across, 8, f"{part} is {across}px across from the mosque's")
                self.assertLess(down, 8, f"{part} is {down}px below the mosque's")

    def test_the_clock_is_on_clear_dome_and_the_sky_is_cut_out(self):
        from PIL import Image
        import numpy as np
        self.assertTrue(self.described.get("sky"), "the kalima menu does not ask for a sky")
        picture = np.asarray(Image.open(self.FOLDER / self.described["image"]).convert("RGBA"))
        self.assertEqual(0, int(picture[2, 2, 3]), "the corner is not see-through")
        a_digit_would_read_on_the_dome(self, self.FOLDER, self.described)

    def test_the_minarets_can_glow(self):
        self.assertEqual({"left", "right"}, set(self.described.get("minarets", {})))


class CrashesEndTheAppTest(unittest.TestCase):
    """An exception nobody caught has to END the app, so run.sh can start a fresh one.

    This is the half of the auto-restart that is not in run.sh. The guard can only act on a
    process that exits, and what a loose exception does to the process depends on the toolkit:
    PyQt6 prints it and aborts, PySide6 prints it and carries on with whatever half-finished
    state the slot left behind. A mat sitting in that state looks alive and is not, and nothing
    will ever restart it.
    """

    def run_it(self, body: str):
        """Run [body] in a fresh interpreter with the app's own hook in place."""
        import os
        import subprocess
        import sys
        import tempfile
        root = Path(__file__).resolve().parent.parent
        work = Path(tempfile.mkdtemp(prefix="salaah-hook-"))
        import shutil
        self.addCleanup(shutil.rmtree, work, ignore_errors=True)
        script = work / "go.py"
        script.write_text(
            "import sys, os\n"
            f"sys.path.insert(0, {str(root)!r})\n"
            f"os.chdir({str(work)!r})\n"
            "import salaah.__main__ as m\n"
            # Point the log at the throwaway folder rather than writing into the project while
            # the tests run. Where it really goes is checked on its own below.
            "from pathlib import Path\n"
            f"m.ROOT = Path({str(work)!r})\n"
            "sys.excepthook = m.fall_over\n"
            "from salaah.qt import QtCore, QtWidgets\n"
            "app = QtWidgets.QApplication([])\n"
            + body +
            "\nQtCore.QTimer.singleShot(2500, app.quit)\n"
            "app.exec()\n"
            "print('STILL ALIVE')\n", encoding="utf-8")
        env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
        done = subprocess.run([sys.executable, str(script)], capture_output=True, timeout=90,
                              env=env, cwd=work)
        return done, work

    def test_an_exception_in_a_slot_takes_the_app_down(self):
        done, _ = self.run_it(
            "def boom():\n"
            "    raise RuntimeError('a slot blew up mid-prayer')\n"
            "t = QtCore.QTimer()\n"
            "t.timeout.connect(boom)\n"
            "t.start(10)\n")
        self.assertNotEqual(0, done.returncode,
                            "the app carried on after an exception nobody caught")
        self.assertNotIn(b"STILL ALIVE", done.stdout,
                         "the event loop kept going with the app in an unknown state")

    def test_it_is_written_down_where_a_rollback_cannot_delete_it(self):
        """The traceback scrolls away when the app starts again, and salaah/ and assets/ are
        both replaced by a rollback, so the log has to live outside them -- which is what
        startup-error.log already does for a version that will not start."""
        done, work = self.run_it(
            "def boom():\n"
            "    raise RuntimeError('a slot blew up mid-prayer')\n"
            "t = QtCore.QTimer()\n"
            "t.timeout.connect(boom)\n"
            "t.start(10)\n")
        log = work / "startup-error.log"
        self.assertTrue(log.is_file(), "nothing was written down")
        said = log.read_text(encoding="utf-8")
        self.assertIn("a slot blew up mid-prayer", said)
        self.assertIn("RuntimeError", said)

    def test_the_log_lives_outside_the_folders_a_rollback_replaces(self):
        """Where it goes, rather than that it goes somewhere. salaah/ and assets/ are the two
        folders an update and a rollback swap wholesale, so a log written inside either is
        deleted by the very event that makes it worth reading."""
        import salaah.__main__ as entry
        from salaah.update import REPLACES
        where = (entry.ROOT / entry.LOG).resolve()
        for name in REPLACES:
            self.assertNotIn(name, where.parts,
                             f"the log sits inside {name}, which a rollback replaces")
        self.assertEqual((Path(__file__).resolve().parent.parent).resolve(), where.parent,
                         "the log should sit next to run.sh")

    def test_an_app_that_does_not_fall_over_is_left_alone(self):
        """The hook must not be something that ends a healthy run: the mat spends most of its
        life in the event loop with nothing going wrong."""
        done, _ = self.run_it("pass\n")
        self.assertEqual(0, done.returncode, done.stderr.decode()[-400:])
        self.assertIn(b"STILL ALIVE", done.stdout)

    # The two above run fall_over directly, which proves the hook works and says nothing about
    # whether the app installs it. These two go through the real entry point for that, with
    # main() stood in for so no window is built: what is being checked is the wiring.

    @staticmethod
    def through_the_entry_point(main):
        import runpy
        import sys
        import salaah.__main__ as entry
        with mock.patch("salaah.main.main", main):
            try:
                runpy.run_module("salaah", run_name="__main__")
            except SystemExit as leaving:
                return leaving.code, entry
        return None, entry

    def test_the_app_installs_the_hook_before_it_runs(self):
        """Without this line the mat keeps running after an exception nobody caught, in
        whatever state the slot left it, and run.sh never gets a chance to start a fresh one."""
        import sys
        was = sys.excepthook
        self.addCleanup(lambda: setattr(sys, "excepthook", was))
        seen = {}

        def main(argv=None):
            seen["hook"] = sys.excepthook
            return 0

        code, entry = self.through_the_entry_point(main)
        self.assertEqual(0, code)
        hook = seen.get("hook")
        # By name and by where it was defined, not by identity: run_module builds a fresh copy
        # of the module, so the function it installs is a different object from the one on the
        # already-imported salaah.__main__, and `is` would fail on a perfectly wired app.
        self.assertIsNotNone(hook, "main() was never reached")
        self.assertEqual("fall_over", getattr(hook, "__name__", ""),
                         "the app runs without the hook in place")
        self.assertEqual(Path(entry.__file__).resolve(),
                         Path(hook.__code__.co_filename).resolve(),
                         "something else installed a hook of that name")

    def test_a_clean_run_still_exits_cleanly(self):
        """The hook is installed for the whole run, so it has to be something a healthy run
        never notices."""
        import sys
        was = sys.excepthook
        self.addCleanup(lambda: setattr(sys, "excepthook", was))
        code, _ = self.through_the_entry_point(lambda argv=None: 0)
        self.assertEqual(0, code, "a run that went fine did not come out cleanly")


class AScreenGoingAwayDoesNotTakeTheMatDownTest(unittest.TestCase):
    """THE CRASH BEHIND THE AZAAN PLAYING TWICE. From Harry's startup-error.log:

        2026-11-14 19:45:09  version 2.25
          File ".../salaah/main.py", line 402, in cover
            box = screen.geometry()
        RuntimeError: wrapped C++ object of type QScreen has been deleted

    A QScreen is a handle on an object the toolkit owns. The screen is chosen near the top of
    main() and used a long way further down, with the status light, the fan and the cursor in
    between. If the display goes in that gap -- and his main display sometimes does not come
    back -- Qt deletes the object while Python goes on holding a wrapper that looks perfectly
    fine until it is touched.

    What followed is why it mattered: run.sh restarted the app two seconds later, the
    restarted app found the prayer still inside its two-minute grace window and called the
    azaan again, and the player belonging to the app that died was still sounding with nothing
    able to stop it. Two azaans, and a stop button that only reached one.

    BOTH FAILURES ARE CHECKED, because they are different faults. One is a screen that has
    already gone when it is asked about. The other is a screen that is alive when asked about
    and gone when used -- a race that no amount of checking first can close, and the one that
    decides whether the guard is real or just well-meant.
    """

    class Gone:
        """What Qt hands back after a display has left: fine to hold, raises on use."""
        BANG = "wrapped C++ object of type QScreen has been deleted"

        def geometry(self):
            raise RuntimeError(self.BANG)

        def name(self):
            raise RuntimeError(self.BANG)

        def __eq__(self, other):
            raise RuntimeError(self.BANG)

        __hash__ = None

    class DiesWhenUsed(Gone):
        """Answers "am I still there?" and then dies anyway."""

        def __eq__(self, other):
            return True

    def app(self):
        from salaah.qt import QtWidgets
        return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def test_a_screen_that_has_already_gone_does_not_stop_the_window_appearing(self):
        from salaah.main import fill_screen, still_connected
        from salaah.qt import QtWidgets
        app = self.app()
        self.assertFalse(still_connected(app, self.Gone()))
        widget = QtWidgets.QWidget()
        self.addCleanup(widget.deleteLater)
        fill_screen(app, widget, self.Gone())
        self.assertTrue(widget.isVisible(),
                        "the mat came up with no window because a display had gone")

    def test_a_screen_that_dies_while_the_window_is_being_placed_does_not_either(self):
        """The race, and the half that actually holds. Ask this screen whether it is there and
        it says yes; use it and it is gone -- which is exactly what happened on the mat."""
        from salaah.main import fill_screen
        from salaah.qt import QtWidgets
        app = self.app()
        widget = QtWidgets.QWidget()
        self.addCleanup(widget.deleteLater)
        fill_screen(app, widget, self.DiesWhenUsed())
        self.assertTrue(widget.isVisible(),
                        "a screen that died mid-placement took the window with it")

    def test_reporting_which_screen_a_window_landed_on_cannot_take_the_mat_down(self):
        """It only reports and tidies. There is nothing in it worth a crash."""
        from salaah.main import report_windows
        from salaah.qt import QtWidgets
        self.app()
        window = QtWidgets.QWidget()
        self.addCleanup(window.deleteLater)
        window.side = None
        report_windows(window, self.Gone(), self.Gone())


class AutostartSurvivesACopyTest(unittest.TestCase):
    """The mat has to come up by itself after a reboot, and that must not hang on a file
    permission that a copy can quietly drop.

    It did once. run.sh is handed over on its own whenever the guard changes -- an update
    never replaces it, by design -- and a copy that goes through Windows arrives without its
    executable bit. The autostart entry ran it directly, so it failed with "Permission denied"
    somewhere nobody sees, the mat sat on the desktop after every reboot, and `bash ./run.sh`
    in a terminal still worked perfectly, which pointed away from the cause rather than at it.
    """

    ROOT = Path(__file__).resolve().parent.parent

    def entry(self) -> dict:
        said = {}
        for line in (self.ROOT / "salaah.desktop").read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith(("#", "[")):
                continue
            key, _, value = line.partition("=")
            said[key] = value
        return said

    def test_the_entry_is_pointed_at_a_program_and_at_run_sh(self):
        """Not that it mentions bash for its own sake: that the first word of Exec is an
        absolute path to a program rather than the script, which may arrive unexecutable.

        Split in two so that the half which is only about what the file SAYS runs anywhere:
        whether /bin/bash is really on the machine is a separate question, below, and one
        only a Linux machine can answer.
        """
        started = self.entry()["Exec"]
        first = started.split()[0]
        self.assertTrue(first.startswith("/"), f"Exec starts with {first!r}, not a program")
        self.assertIn("run.sh", started, "the entry no longer starts the app")

    @unittest.skipUnless(ON_LINUX, NOT_LINUX)
    def test_the_entry_names_the_interpreter(self):
        """And that the program it names is really there, on a machine where it would be."""
        first = self.entry()["Exec"].split()[0]
        self.assertTrue(Path(first).is_file(), f"{first} is not there to run anything")

    @unittest.skipUnless(ON_LINUX, NOT_LINUX)
    def test_it_starts_the_app_with_the_bit_taken_off(self):
        """The failure itself, reproduced: strip the bit and start it the way the desktop
        entry does."""
        import os
        import shutil
        import subprocess
        import tempfile
        work = Path(tempfile.mkdtemp(prefix="salaah-autostart-"))
        self.addCleanup(shutil.rmtree, work, ignore_errors=True)
        shutil.copy(self.ROOT / "run.sh", work / "run.sh")
        os.chmod(work / "run.sh", 0o644)          # as a copy through Windows arrives

        started = self.entry()["Exec"].replace("@DIR@", str(work))
        # SALAAH_NO_GUARD and a python that is not there: the app cannot start in a test, and
        # it does not need to. What is being watched for is Permission denied, which happens
        # before anything of the app is reached.
        done = subprocess.run(["sh", "-c", started], capture_output=True, text=True,
                              timeout=60, cwd=work,
                              env=dict(os.environ, SALAAH_NO_GUARD="1", PATH="/usr/bin:/bin"))
        self.assertNotIn("Permission denied", done.stdout + done.stderr,
                         "autostart depends on run.sh keeping its executable bit")

    @unittest.skipUnless(ON_LINUX, NOT_LINUX)
    def test_running_it_directly_is_what_used_to_fail(self):
        """The other half, so the test above is known to be testing something. Run directly,
        a script without the bit IS refused -- which is why the entry must not do that."""
        import os
        import shutil
        import subprocess
        import tempfile
        work = Path(tempfile.mkdtemp(prefix="salaah-autostart-"))
        self.addCleanup(shutil.rmtree, work, ignore_errors=True)
        shutil.copy(self.ROOT / "run.sh", work / "run.sh")
        os.chmod(work / "run.sh", 0o644)
        done = subprocess.run(["sh", "-c", f"{work / 'run.sh'}"], capture_output=True,
                              text=True, timeout=60, cwd=work)
        self.assertIn("Permission denied", done.stdout + done.stderr,
                      "a script with no executable bit ran anyway; this test proves nothing")

    def test_the_installer_still_marks_it_executable(self):
        """People run it by hand as well, and the error that gives is just as confusing."""
        self.assertIn("chmod +x run.sh",
                      (self.ROOT / "install.sh").read_text(encoding="utf-8"))

    def test_the_installer_writes_the_entry_where_the_desktop_looks(self):
        said = (self.ROOT / "install.sh").read_text(encoding="utf-8")
        self.assertIn(".config/autostart/salaah.desktop", said,
                      "nothing starts the mat at login")
        self.assertIn("salaah.desktop", said)


class StreamPlayerTest(unittest.TestCase):
    """The player the radio uses: a URL, played until it is stopped.

    Its own class rather than a flag on Call, because the two differ in the one way that
    matters to everything around them -- a call ends, and a station does not.
    """

    def test_every_player_can_be_handed_a_url(self):
        """Which is the whole reason the radio needed no new dependency: the mat already
        shells out to one of these, and all four take a URL where they take a path."""
        from salaah.audio import STREAMERS
        url = "https://example.invalid/stream.mp3"
        for name, build in STREAMERS.items():
            with self.subTest(name):
                command = build(url, 70)
                self.assertEqual(name, command[0])
                self.assertIn(url, command, f"{name} is not given the address")

    def test_nothing_is_told_to_seek_or_to_stop_after_a_while(self):
        """A live stream has no beginning to seek to and no length to stop after. Asking for
        either is how a player is handed a position in something that has none."""
        from salaah.audio import STREAMERS
        seeky = ("-ss", "-t", "--start", "--length", "--start-time", "--stop-time", "-k", "-n")
        for name, build in STREAMERS.items():
            with self.subTest(name):
                for bit in build("https://example.invalid/s", 70):
                    self.assertFalse(str(bit).split("=")[0] in seeky,
                                     f"{name} is told {bit}, which a stream cannot do")

    def test_every_player_is_told_the_volume(self):
        from salaah.audio import STREAMERS
        for name, build in STREAMERS.items():
            with self.subTest(name):
                quiet = " ".join(str(x) for x in build("https://example.invalid/s", 10))
                loud = " ".join(str(x) for x in build("https://example.invalid/s", 90))
                self.assertNotEqual(quiet, loud, f"{name} plays at one volume whatever it is told")

    def test_a_station_is_only_counted_as_answering_once_it_has_been_sounding(self):
        """How a station that is not there is told apart from one that is: a player handed a
        URL it cannot use dies at once, and one that is playing stays up. Nothing else about
        the two is different enough to go on -- the alternative is parsing four players'
        error output, which differs between them and between versions."""
        import time
        from salaah import audio
        from salaah.audio import Stream
        audio.STREAMERS["alive"] = lambda u, v: a_process_that_lasts(30)
        audio.STREAMERS["dead"] = lambda u, v: a_process_that_ends()
        try:
            live = Stream(player="alive")
            live.SETTLE = 0.3
            self.assertTrue(live.play("https://example.invalid/s"))
            self.assertIsNone(live.answered(), "it cannot be known this early")
            time.sleep(0.5)
            self.assertTrue(live.answered())
            live.stop()
            self.assertIsNone(live.answered(), "stopped is not the same as never answered")

            gone = Stream(player="dead")
            gone.SETTLE = 0.3
            self.assertTrue(gone.play("https://example.invalid/s"),
                            "starting the player is not the same as the station answering")
            time.sleep(0.5)
            self.assertFalse(gone.answered())
        finally:
            audio.STREAMERS.pop("alive", None)
            audio.STREAMERS.pop("dead", None)

    def test_it_will_not_play_nothing(self):
        from salaah import audio
        from salaah.audio import Stream
        audio.STREAMERS["alive"] = lambda u, v: a_process_that_lasts(5)
        try:
            s = Stream(player="alive")
            for empty in ("", "   ", None):
                with self.subTest(repr(empty)):
                    self.assertFalse(s.play(empty or ""))
            s.volume = 0
            self.assertFalse(s.play("https://example.invalid/s"), "turned right down")
        finally:
            audio.STREAMERS.pop("alive", None)


class TheMiddleButtonHoldsTheSoundTest(unittest.TestCase):
    """Pausing what is playing, and the two different things that means.

    Harry, 3 December 2026: "during playback of quran or radio, the middle button does
    nothing, which is right but can i make it stop/pause the quran and radio, pressing again
    will resume it."

    TWO MECHANISMS FOR ONE BUTTON, and the tests are separate because the promises are. A
    FILE can be suspended and continued mid-word, so Recitation does that. A LIVE STREAM
    cannot: freeze the player and it either falls behind the broadcast by however long you
    waited or wakes to a buffer of silence. So Stream stops properly and rejoins live, which
    Harry was told before it was built -- "radio will stop and resume, expected, thats fine".

    Driven against a real process rather than a mock, because what is being tested IS the
    signal: a mock would agree that SIGSTOP was sent without anything having been stopped.
    """

    def a_player(self, kind="recitation"):
        from salaah import audio
        if kind == "recitation":
            audio.PLAYERS["held-test"] = lambda f, s, d, v: a_process_that_lasts(30)
            self.addCleanup(lambda: audio.PLAYERS.pop("held-test", None))
            player = audio.Recitation(player="held-test")
            self.addCleanup(player.stop)
            started = player.play(ASSETS / "audio" / "fatiha.mp3", audio.Span(0.0, 5.0))
        else:
            audio.STREAMERS["held-test"] = lambda u, v: a_process_that_lasts(30)
            self.addCleanup(lambda: audio.STREAMERS.pop("held-test", None))
            player = audio.Stream(player="held-test")
            self.addCleanup(player.stop)
            started = player.play("https://example.invalid/s")
        self.assertTrue(started, f"the {kind} did not start, so this proves nothing")
        return player

    @unittest.skipUnless(CAN_SUSPEND, NO_SUSPEND)
    def test_a_recitation_really_stops_making_progress_while_it_is_held(self):
        """THE PLAYER ACTUALLY STOPS, proved by watching it stop rather than by asking it.

        The first version of this test asserted `held` and `playing` and passed with SIGSTOP
        taken out of the code entirely -- because `playing` only asks whether the process has
        exited, and a suspended process has not. It agreed with the flag I had just set and
        said nothing about the sound. That is the same mistake that let 2.66 ship a ring fix
        which did nothing, so it is not repeated here.

        So the stand-in WORKS VISIBLY: it appends to a file as fast as it can. Suspended, the
        file stops growing; continued, it grows again. Nothing about that can pass while the
        signal is missing.
        """
        import tempfile, time
        from salaah import audio
        trail = Path(tempfile.mkdtemp(prefix="held-")) / "ticks"
        audio.PLAYERS["held-test"] = lambda f, s, d, v: [
            sys.executable, "-c",
            "import sys, time\n"
            "f = open(sys.argv[1], 'a')\n"
            "while True:\n"
            "    f.write('.'); f.flush(); time.sleep(0.002)",
            str(trail)]
        self.addCleanup(lambda: audio.PLAYERS.pop("held-test", None))
        said = audio.Recitation(player="held-test")
        self.addCleanup(said.stop)
        self.assertTrue(said.play(ASSETS / "audio" / "fatiha.mp3", audio.Span(0.0, 5.0)))

        def ticks() -> int:
            return trail.stat().st_size if trail.exists() else 0

        time.sleep(0.15)
        self.assertGreater(ticks(), 0, "the stand-in never ran, so this proves nothing")

        self.assertFalse(said.held, "it was already held before anything was pressed")
        self.assertTrue(said.hold())
        self.assertTrue(said.held)
        self.assertTrue(said.playing, "the process was ended rather than suspended")
        time.sleep(0.05)                 # let anything already in flight land
        frozen = ticks()
        time.sleep(0.25)
        self.assertEqual(frozen, ticks(),
                         "the player carried on working while it was supposed to be held")

        self.assertTrue(said.carry_on())
        self.assertFalse(said.held)
        time.sleep(0.15)
        self.assertGreater(ticks(), frozen, "letting go did not start it again")

    @unittest.skipUnless(CAN_SUSPEND, NO_SUSPEND)
    def test_holding_twice_and_letting_go_twice_are_both_refused(self):
        """A ring is worn on a finger and gets pressed twice by accident."""
        said = self.a_player("recitation")
        self.assertTrue(said.hold())
        self.assertFalse(said.hold(), "a second hold said it had done something")
        self.assertTrue(said.carry_on())
        self.assertFalse(said.carry_on(), "a second release said it had done something")

    def test_nothing_playing_cannot_be_held(self):
        from salaah import audio
        said = audio.Recitation(player=None)
        self.assertFalse(said.hold())
        self.assertFalse(said.held)
        self.assertFalse(said.carry_on())

    @unittest.skipUnless(CAN_SUSPEND, NO_SUSPEND)
    def test_a_held_recitation_can_still_be_stopped_without_waiting(self):
        """THE FAULT THIS EXISTS FOR. A suspended process does not act on SIGTERM until it is
        running again, so stopping a held player would block for the full half-second wait
        and then kill it -- half a second of a mat not responding, every time a screen is
        left with the sound paused. stop() lets it go first."""
        import time
        said = self.a_player("recitation")
        self.assertTrue(said.hold())
        began = time.monotonic()
        said.stop()
        took = time.monotonic() - began
        self.assertFalse(said.playing)
        self.assertFalse(said.held, "stopping left it thinking it was still held")
        self.assertLess(took, 0.4, f"stopping a held player took {took:.2f}s")

    def test_a_station_is_stopped_and_rejoined_rather_than_suspended(self):
        """The honest difference, asserted rather than described: the process really does end,
        and the station is remembered so the next press can go back to it."""
        radio = self.a_player("radio")
        self.assertTrue(radio.hold())
        self.assertTrue(radio.held)
        self.assertFalse(radio.playing, "the stream was suspended rather than stopped")
        self.assertTrue(radio.carry_on())
        self.assertTrue(radio.playing)
        self.assertEqual("https://example.invalid/s", radio.url,
                         "it came back on a different station, or none")

    def test_stopping_a_station_on_purpose_leaves_nothing_to_rejoin(self):
        """A deliberate stop is not a pause. Without this, pressing stop and then the ring
        would start the radio again, which is the opposite of what either press asked for."""
        radio = self.a_player("radio")
        radio.stop()
        self.assertFalse(radio.held)
        self.assertFalse(radio.carry_on(), "a stopped station came back from the dead")


class NoRealAddressesInThePublicRepoTest(unittest.TestCase):
    """No real Bluetooth address anywhere in the tree. This repository is public.

    The fixtures in this file and its UI twin are captures from Harry's own mat, and until
    2.69 two real addresses rode along in them: the mat's own adapter and the ring. Neither
    is a secret -- a Bluetooth address is visible to anything in radio range -- but it ties
    a public repository to particular hardware in a child's bedroom, and nothing in these
    tests works better for the digits being genuine.

    The fix was a one-line swap. THIS is the part that lasts: the next capture pasted in
    from a mat will arrive with real addresses in it, because that is what captures contain,
    and the person pasting it will be thinking about the bug they are chasing.

    Placeholders are recognised by their first three groups being plainly invented. The
    check is deliberately crude -- a prefix allow-list rather than a vendor lookup -- because
    a rule that needs a database is a rule that stops being run.
    """

    #: Known-invented prefixes. aa:bb:cc is the one to use for anything new.
    MADE_UP = ("aa:bb:cc", "11:22:33", "00:00:00")

    LOOKS_LIKE_ONE = re.compile(r"\b(?:[0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2}\b")

    def test_every_address_in_the_tree_is_an_invented_one(self):
        here = Path(__file__).resolve().parent.parent
        caught = []
        for path in sorted(here.rglob("*.py")) + sorted(here.rglob("*.json")):
            if "__pycache__" in path.parts or ".git" in path.parts:
                continue
            try:
                text = path.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):             # pragma: no cover
                continue
            for found in set(self.LOOKS_LIKE_ONE.findall(text)):
                if not found.lower().startswith(self.MADE_UP):
                    caught.append(f"{path.relative_to(here)}: {found}")
        self.assertEqual([], sorted(caught),
                         "a real-looking Bluetooth address is in a public repository. "
                         f"Replace it with one starting {self.MADE_UP[0]}, keeping the "
                         "shape the parser reads")


class StaleBytecodeTest(unittest.TestCase):
    """An update must take __pycache__ out, because Python trusts it over the file beside it.

    The import system's whole check is the source's mtime TO THE SECOND and its byte size --
    neither is a hash -- so a .pyc built from an older module can survive next to a correct new
    one and win. The mat hit this at 1.89 and died with

        ImportError: cannot import name 'ArrowButton' from 'salaah.render'

    with ArrowButton defined in render.py on line 53.
    """

    def test_a_cache_that_disagrees_with_its_source_is_really_believed(self):
        """The premise first. If Python did NOT prefer the stale cache, there is nothing here
        worth guarding against and the rest of this class is theatre."""
        import compileall
        import importlib.util
        import os
        import sys
        with tempfile.TemporaryDirectory() as where:
            box = Path(where)
            mod = box / "staleish.py"
            mod.write_text("WHO = 'old'\n", encoding="utf-8")
            when = mod.stat().st_mtime
            compileall.compile_dir(str(box), quiet=2)
            # Rewrite it to something the same length, and put the timestamp back: now the
            # cache matches on both counts and disagrees on content.
            mod.write_text("WHO = 'new'\n", encoding="utf-8")
            os.utime(mod, (when, when))
            sys.path.insert(0, str(box))
            try:
                importlib.invalidate_caches()
                import staleish
                believed = staleish.WHO
            finally:
                sys.path.remove(str(box))
                sys.modules.pop("staleish", None)
        self.assertEqual("old", believed,
                         "Python no longer prefers a stale cache; this guard can go")

    def test_installing_an_update_removes_every_cache(self):
        from salaah.update import drop_bytecode
        with tempfile.TemporaryDirectory() as where:
            root = Path(where)
            for part in ("salaah", "salaah/sub", "assets"):
                (root / part / "__pycache__").mkdir(parents=True)
                (root / part / "__pycache__" / "x.cpython-311.pyc").write_bytes(b"stale")
            gone = drop_bytecode(root)
            self.assertEqual(3, gone)
            self.assertEqual([], list(root.rglob("__pycache__")))

    def test_it_does_not_mind_a_tree_with_no_caches_at_all(self):
        from salaah.update import drop_bytecode
        with tempfile.TemporaryDirectory() as where:
            self.assertEqual(0, drop_bytecode(Path(where)))

    def test_both_installing_and_rolling_back_clear_them(self):
        """A rollback puts a different set of modules back under the same names, so its leftover
        cache describes the version that just failed."""
        source = (Path(__file__).resolve().parent.parent / "salaah" / "update.py") \
            .read_text(encoding="utf-8")
        body = source.split("def swap(", 1)[1]
        self.assertIn("drop_bytecode(self.root)", body.split("def ", 1)[0],
                      "swap() does not clear the caches")
        after = source.split("def roll_back(", 1)[1]
        self.assertIn("drop_bytecode(self.root)", after.split("\ndef ", 1)[0],
                      "roll_back() does not clear the caches")


class TheColouredFilmsTest(unittest.TestCase):
    """Harry's coloured animations, which only the colour theme shows.

    Harry, 18 November 2026: "the kaaba animation will be the main screen for coloured version.
    the azaan, side menu, childrens menu and spinning globe all need to go into the coloured
    version only." And a day later, five more menus drawn the other way up -- a white outline
    and white words straight onto black, where the 2.46 sheets were white tiles carrying black
    words.

    NOTHING IS REPLACED. The light and dark mats go on using exactly the films they used before,
    and a mat that never selects colour cannot tell either release happened.

    THREE SINGLE PICTURES AND FIVE MENUS, and the two are built differently on purpose. A front
    door or a globe is one drawing, so its coloured version is one more film beside it. A menu
    is drawn ten times over, once per language, and the ten differ ONLY in the words at the foot
    of each tile -- so a menu is ONE coloured film with no captions on it and ten small pictures
    of the words. 2.47 shipped ten complete coloured films per menu first: 41MB for the five,
    against 4.9MB this way, because a coloured drawing with glows compresses about four times
    worse than the line art it stands beside.
    """

    #: The single-picture films, and the black-and-white one each stands beside.
    TWINS = ("welcome/front.gif", "azaan/muezzin.gif")   # 3.00: the globe is one colour film, no twin

    #: The menus, each of which has one coloured film and a picture of the words per language.
    MENUS = ("knowledge", "children", "hadith-menu", "duas-menu", "knowledge-menu")

    @staticmethod
    def twin(path):
        return path.with_name(f"{path.stem}-colour{path.suffix}")

    def menu(self, folder):
        described = json.loads((ASSETS / folder / "menu.json").read_text(encoding="utf-8"))
        return described, ASSETS / folder

    def every_film(self):
        out = [(ASSETS / name, self.twin(ASSETS / name)) for name in self.TWINS]
        for folder in self.MENUS:
            described, where = self.menu(folder)
            plain = where / described["films"]["en"]
            out.append((plain, self.twin(plain)))
        return out

    def every_word_picture(self):
        out = []
        for folder in self.MENUS:
            described, where = self.menu(folder)
            for lang in described["films"]:
                out.append((folder, lang, where / "words" / f"{lang}.png"))
        return out

    def test_every_one_of_them_is_there(self):
        """Seven coloured films (the globe is one film for every theme since 3.00) and fifty pictures of words. A missing one is not a crash -- the mat
        falls back to the black-and-white film, by design -- which is exactly why it needs
        counting here rather than being noticed on the glass."""
        films = self.every_film()
        words = self.every_word_picture()
        self.assertEqual(7, len(films), "the number of coloured films has changed")
        self.assertEqual(50, len(words), "the number of word pictures has changed")
        for was, now in films:
            with self.subTest(now.name):
                self.assertTrue(was.is_file(), f"{was.name}, the film it stands beside, is gone")
                self.assertTrue(now.is_file(), f"{now.name} is missing")
        for folder, lang, picture in words:
            with self.subTest(f"{folder}/{lang}"):
                self.assertTrue(picture.is_file(), f"{picture.name} is missing")

    def test_no_per_language_coloured_films_are_left_behind(self):
        """2.46 shipped one coloured film per language for two of these menus. 2.47 replaced
        them with one film and a picture of the words, and the old ones have to be GONE rather
        than merely unused: they are ten megabytes, the mat would still find them by name, and
        a file nobody reads is a file nobody notices has gone stale."""
        for folder in self.MENUS:
            described, where = self.menu(folder)
            shared = self.twin(where / described["films"]["en"]).name
            stale = sorted(p.name for p in where.glob("*-colour.gif") if p.name != shared)
            with self.subTest(folder):
                self.assertEqual([], stale, f"{folder} still carries per-language coloured films")

    def test_they_are_films_and_not_pictures(self):
        from PIL import Image
        for _, now in self.every_film():
            with self.subTest(now.name):
                with Image.open(now) as film:
                    self.assertGreater(getattr(film, "n_frames", 1), 1,
                                       f"{now.name} has one frame")

    def test_they_are_in_colour(self):
        """THE POINT OF THE RELEASE, so it is measured rather than assumed. A coloured film that
        came back grey -- an exporter set wrong, a palette collapsed on the way through a tool --
        would otherwise ship as a colour theme that looks like the dark one.

        MEASURED AGAINST WHAT IS DRAWN, not against the canvas, which is the same lesson that
        changed render.has_colour at 2.46: a share taken over the whole picture is diluted by
        however much empty space the drawing was given. The wu'du menu is seventeen empty tiles
        and one tap, so it is 0.35% of its canvas and would fail any bar the other seven pass.

        Of the ink actually laid down, the eight coloured films run from 4.7% to 98.5%, and
        every black-and-white film in the tree is EXACTLY 0.00%. There is nothing in between to
        choose a threshold in, which is the whole point.
        """
        from PIL import Image, ImageSequence
        import numpy as np
        for _, now in self.every_film():
            with self.subTest(now.name):
                with Image.open(now) as film:
                    frame = np.asarray(next(ImageSequence.Iterator(film)).convert("RGB")).astype(int)
                lit = frame.max(2) > 24
                self.assertTrue(lit.any(), f"{now.name} is blank")
                coloured = float((frame.max(2) - frame.min(2) > 30)[lit].mean())
                self.assertGreater(coloured, 0.01,
                                   f"{now.name} is {100 * coloured:.2f}% coloured where it is "
                                   f"drawn at all, which is a grey picture")

    def test_they_are_the_shape_of_the_film_they_stand_beside(self):
        """Not the same size -- they are scaled to whatever screen they land on, and Harry draws
        them larger -- but the same shape. A twin at a different aspect would be letterboxed or
        cropped where the original is not."""
        from PIL import Image
        for was, now in self.every_film():
            with self.subTest(now.name):
                with Image.open(was) as old, Image.open(now) as new:
                    before, after = old.size[0] / old.size[1], new.size[0] / new.size[1]
                self.assertAlmostEqual(before, after, delta=0.01 * before,
                                       msg=f"{now.name} is {after:.4f} and {was.name} "
                                           f"is {before:.4f}")

    def test_the_coloured_menus_carry_no_captions_of_their_own(self):
        """The film is shared by all ten languages, so it must have NOTHING written on it.

        A caption left on it would show through under every translation -- the English word
        and the Urdu one on top of each other, which is the sort of fault that looks like a
        rendering glitch and is actually a build that skipped a step. Measured where the words
        would be: the band of every tile has to be as dark as the ground around it.
        """
        from PIL import Image, ImageSequence
        import numpy as np
        for folder in self.MENUS:
            described, where = self.menu(folder)
            film = self.twin(where / described["films"]["en"])
            with Image.open(film) as f:
                frames = np.array([np.asarray(x.convert("L"))
                                   for x in ImageSequence.Iterator(f)], dtype=np.uint8)
            brightest = frames.max(0)
            for name, (x0, y0, x1, y1) in described["tiles"].items():
                picture = self.twin(where / described["films"]["en"])
                words = where / "words" / "en.png"
                with Image.open(words) as w:
                    alpha = np.asarray(w.convert("RGBA"))[:, :, 3]
                band = alpha[y0:y1, x0:x1]
                if not band.any():
                    continue
                rows = np.nonzero(band.any(1))[0]
                top, bottom = int(rows.min()), int(rows.max()) + 1
                lit = brightest[y0 + top:y0 + bottom, x0 + 20:x1 - 20]
                with self.subTest(f"{folder}/{name}"):
                    self.assertLess(float((lit > 100).mean()), 0.005,
                                    f"{picture.name} still has something written in {name}'s "
                                    f"caption band: {100 * float((lit > 100).mean()):.2f}% of "
                                    f"it is lit")

    def test_the_words_are_white_and_sit_only_where_a_caption_goes(self):
        """A word picture is white letterforms and nothing else. If it carried any of the
        drawing it was lifted from, that would be painted over Harry's own."""
        from PIL import Image
        import numpy as np
        for folder in self.MENUS:
            described, where = self.menu(folder)
            inside = None
            for lang in described["films"]:
                picture = where / "words" / f"{lang}.png"
                with Image.open(picture) as w:
                    shot = np.asarray(w.convert("RGBA"))
                with self.subTest(f"{folder}/{lang}"):
                    self.assertEqual(tuple(described["size"]), (shot.shape[1], shot.shape[0]),
                                     f"{picture.name} is not the size of the menu")
                    alpha = shot[:, :, 3]
                    self.assertTrue(alpha.any(), f"{picture.name} is blank")
                    lit = alpha > 0
                    rgb = shot[:, :, :3][lit]
                    self.assertEqual(255, int(rgb.min()),
                                     f"{picture.name} has letterforms that are not white")
                    if inside is None:
                        inside = np.zeros(alpha.shape, bool)
                        for x0, y0, x1, y1 in described["tiles"].values():
                            inside[y0:y1, x0:x1] = True
                    self.assertEqual(0, int((lit & ~inside).sum()),
                                     f"{picture.name} paints outside the tiles")

    def test_each_word_picture_carries_its_own_language(self):
        """THE 2.45 REGRESSION, ASKED OF THE PICTURES THAT NOW CARRY THE LANGUAGE.

        A colour theme falling back to the English drawing is the fault that put an Urdu mat
        back on the black-and-white mosque. With the film shared between all ten, these fifty
        pictures are the only thing standing between a colour mat and an English one -- so each
        is measured against the SHIPPED film of its own language and against the shipped
        ENGLISH film. It has to look more like its own.
        """
        from PIL import Image, ImageSequence
        import numpy as np
        for folder in self.MENUS:
            described, where = self.menu(folder)
            tiles = described["tiles"]

            def ink_of(path):
                with Image.open(path) as film:
                    return np.asarray(next(ImageSequence.Iterator(film)).convert("L")) < 128

            english = ink_of(where / described["films"]["en"])
            for lang, name in described["films"].items():
                if lang == "en":
                    continue
                mine = ink_of(where / name)
                with Image.open(where / "words" / f"{lang}.png") as w:
                    painted = np.asarray(w.convert("RGBA"))[:, :, 3] > 0
                if not painted.any():
                    continue
                like_mine = float((painted & mine).sum()) / painted.sum()
                like_english = float((painted & english).sum()) / painted.sum()
                with self.subTest(f"{folder}/{lang}"):
                    self.assertGreater(like_mine, like_english,
                                       f"{folder}/{lang}: the painted words sit on the English "
                                       f"lettering {100 * like_english:.1f}% of the time and on "
                                       f"their own {100 * like_mine:.1f}%, so this is English")

    def test_the_front_door_still_turns_through_every_language(self):
        """Ten languages live inside that one film, a beat on each, and a coloured front door
        that had lost six of them would still look right in a screenshot."""
        from PIL import Image, ImageSequence
        import numpy as np
        counts = {}
        for name in ("welcome/front.gif", "welcome/front-colour.gif"):
            with Image.open(ASSETS / name) as film:
                held = [f.info.get("duration", 100) for f in ImageSequence.Iterator(film)]
                frames = [np.asarray(f.convert("L")).astype(int)
                          for f in ImageSequence.Iterator(film)]
            rested = [frames[i] for i, ms in enumerate(held) if ms >= 400]
            apart = [a for i, a in enumerate(rested)
                     if all(np.abs(a - b).mean() > 0.4 for b in rested[:i])]
            counts[name] = (len(held), len(rested), len(apart))
        self.assertEqual(counts["welcome/front.gif"][0], counts["welcome/front-colour.gif"][0],
                         f"the two films are different lengths: {counts}")
        for name, (_, rested, apart) in counts.items():
            self.assertEqual(10, rested, f"{name} rests {rested} times, not ten")
            self.assertEqual(10, apart, f"{name} rests on {apart} different pictures, not ten")

    #: Where the Kaaba badge sits on the coloured globe, as a fraction of the picture, measured
    #: against where the app works Makkah out to be. It comes out at most 0.047 across the
    #: twenty-three frames the badge is well in view for -- the badge is a map pin, so its
    #: middle sits about twenty pixels above the place it marks, which is nearly all of that.
    #: The bar is a sixteenth, a third again on the worst frame; a globe that started at a
    #: different longitude or turned the other way misses by hundreds of pixels, not fifty.
    PIN_WITHIN = 0.01

    #: How well in view Makkah has to be before the badge is required. Not a tuned number: the
    #: animator stops drawing the badge as it goes round the edge, and this is "well in view"
    #: rather than "just in view". The badge is found on all twenty-three such frames.
    WELL_IN_VIEW = 0.6

    @staticmethod
    def badge_in(frame):
        """The Kaaba badge: a pale, colourless, round blob of about the right size with a dark
        drawing inside it. NOT "the whitest thing", which was the first version and which finds
        the snow on Greenland -- the old globe has no ice and the new one does."""
        import numpy as np
        from scipy import ndimage
        height, width, _ = frame.shape
        pale = (frame.min(2) > 170) & ((frame.max(2) - frame.min(2)) < 45)
        dark = frame.mean(2) < 100
        labels, _ = ndimage.label(pale)
        best = None
        for i, where in enumerate(ndimage.find_objects(labels), start=1):
            tall = where[0].stop - where[0].start
            wide = where[1].stop - where[1].start
            if not (0.020 * width < wide < 0.090 * width):
                continue
            if not (0.020 * height < tall < 0.090 * height):
                continue
            if not (0.55 < wide / tall < 1.8):
                continue
            if dark[where].mean() < 0.08:
                continue
            area = int((labels[where] == i).sum())
            if best is None or area > best[0]:
                best = (area, (where[1].start + where[1].stop) / 2 / width,
                        (where[0].start + where[0].stop) / 2 / height)
        return best

    def test_the_line_to_makkah_ends_on_the_badge_the_animator_drew(self):
        """What the calibration is FOR, asked of the pixels rather than of the file.

        build_globe.py fitted those five numbers so that the arc the app draws ends on the
        marker the animator drew, because both are placed by the same arithmetic. Nothing in
        the suite had ever checked that against the picture -- it was taken on the build tool's
        word -- and the coloured globe is the first time a second film has had to honour it.
        """
        missing = no_scipy()
        if missing:
            self.skipTest(missing)
        from PIL import Image, ImageSequence
        import numpy as np
        from salaah.globe import Globe, KAABA

        globe = Globe(ASSETS / "world")
        self.assertTrue(globe.measured, "globe.json is missing; nothing is calibrated")
        with Image.open(ASSETS / "world" / "globe.gif") as film:
            frames = [np.asarray(f.convert("RGB")).astype(int)
                      for f in ImageSequence.Iterator(film)]
        checked, worst, where = 0, 0.0, -1
        for at, frame in enumerate(frames):
            spot = globe.at(at, *KAABA)
            if spot.facing < self.WELL_IN_VIEW:
                continue
            found = self.badge_in(frame)
            self.assertIsNotNone(found, f"frame {at}: Makkah is {spot.facing:+.2f} towards us "
                                        f"and there is no badge on the globe at all")
            away = float(np.hypot(found[1] - spot.x, found[2] - spot.y))
            if away > worst:
                worst, where = away, at
            checked += 1
        self.assertGreater(checked, 15,
                           f"only {checked} frames were checked; the test is not doing its job")
        self.assertLess(worst, self.PIN_WITHIN,
                        f"frame {where}: the app puts Makkah {worst:.4f} of the picture away "
                        f"from the badge drawn on it (the bar is {self.PIN_WITHIN:.4f})")


class TheColouredPosturesTest(unittest.TestCase):
    """Harry's coloured prayer steps, which only the colour theme shows.

    Harry, 19 November 2026: "i have included coloured prayer step pictures for both girl &
    boy, this should be used in coloured theme, the dimensions should be the same."

    NOTHING IS REPLACED, as with every coloured twin since 2.46: the light and dark mats go on
    using the line drawings they always used, and a mat that never selects colour cannot tell
    this release happened.

    WHAT "THE SAME DIMENSIONS" HAS TO MEAN. His drawings arrive at 1024x1536, 1536x1024 and
    2496x1664 where the mat's are 1200x839 and 699x1200, so they are made to match. But
    matching the canvas is not enough on its own: render.PostureView scales a picture into its
    frame and stands it on the bottom line, and assets/postures/modes.json says how tall each
    posture is drawn relative to that frame. All of it is tuned to the pictures that ship. What
    has to agree is therefore WHERE THE DRAWING SITS INSIDE THE CANVAS -- get that wrong and
    the boy changes size, or hops up the screen, at the moment the theme changes, which is the
    one moment a child is watching the picture rather than the words.

    So both things are checked, and the second is checked in the twin's own terms: the mat's
    picture is dark ink on white and the twin is light drawing on black, so the same rule
    cannot read both. Two rules are used, each the obvious one for the picture it reads, and
    the answers are required to agree.
    """

    #: Both figures, as render.py finds them: the boy at the top of assets/postures and the
    #: girl in her own folder beside him.
    FIGURES = ("", "girl")

    #: How far a twin's drawing may sit from where the mat's drawing sits, in pixels of the
    #: shared canvas. The twenty come in at 4px and under, seventeen of them at 2px or less, on
    #: canvases around 1200px -- a third of one per cent. The bar is well clear of that and far
    #: under anything a child could see: a figure that jumped by 10px on a theme change would
    #: be a fifth of the width of its own head.
    SITS_WITHIN = 12

    #: Darker than this is the drawing, on the mat's white page.
    INK = 250

    #: Lighter than this is the black Harry drew on. The twins keep that black rather than
    #: having it cut away -- the colour theme sits on black by definition, so an opaque black
    #: ground is invisible under the drawing, and deciding which blacks in a picture are
    #: background and which are the outlines of a boy, a prayer mat and the lines on it is a
    #: judgement that went wrong once already on the wu'du steps at 2.44.
    GROUND = 24

    def every_posture(self):
        """Every line drawing that ships, and the coloured twin that stands beside it."""
        out = []
        for figure in self.FIGURES:
            where = ASSETS / "postures" / figure
            for plain in sorted(where.glob("*.png")):
                if plain.stem.endswith("-colour"):
                    continue
                out.append((figure or "boy", plain,
                            plain.with_name(f"{plain.stem}-colour{plain.suffix}")))
        return out

    @staticmethod
    def box(drawn):
        """The rectangle the drawing occupies, as (left, top, right, bottom)."""
        import numpy as np
        rows, cols = np.nonzero(drawn)
        return (int(cols.min()), int(rows.min()), int(cols.max()) + 1, int(rows.max()) + 1)

    def read(self, path, lit):
        import numpy as np
        from PIL import Image
        with Image.open(path) as im:
            shot = np.asarray(im.convert("RGB")).astype(int)
        drawn = shot.max(2) > self.GROUND if lit else shot.mean(2) < self.INK
        self.assertTrue(drawn.any(), f"{path.name} is blank")
        return shot, drawn

    def test_every_posture_that_ships_has_a_coloured_twin(self):
        """Both figures, all ten steps. A missing twin is not a crash -- render.py falls back
        to the line drawing -- which is exactly why it needs a test: the colour theme would
        quietly show one step in black and white and nobody would be told."""
        for figure, plain, twin in self.every_posture():
            with self.subTest(f"{figure}/{plain.stem}"):
                self.assertTrue(twin.is_file(),
                                f"{figure}'s {plain.stem} has no coloured twin, so the colour "
                                f"theme shows the line drawing for that step alone")

    def test_no_coloured_posture_is_left_behind(self):
        """The other way round. A twin whose line drawing has been renamed or dropped is dead
        weight in the release and a sign the two sets have come apart."""
        for figure in self.FIGURES:
            where = ASSETS / "postures" / figure
            for twin in sorted(where.glob("*-colour.png")):
                with self.subTest(f"{figure or 'boy'}/{twin.stem}"):
                    plain = twin.with_name(f"{twin.stem[:-len('-colour')]}{twin.suffix}")
                    self.assertTrue(plain.is_file(),
                                    f"{twin.name} stands beside nothing; {plain.name} is gone")

    def test_a_twin_is_the_same_canvas_as_the_picture_it_stands_beside(self):
        """Harry: "the dimensions should be the same". Literally the same, pixel for pixel,
        because modes.json is written in the mat's own pixels."""
        from PIL import Image
        for figure, plain, twin in self.every_posture():
            with self.subTest(f"{figure}/{plain.stem}"):
                with Image.open(plain) as a, Image.open(twin) as b:
                    self.assertEqual(a.size, b.size,
                                     f"{figure}'s {plain.stem} is {a.size} and its coloured "
                                     f"twin is {b.size}")

    def test_the_drawing_sits_where_the_mat_expects_to_find_it(self):
        """THE ONE THAT MATTERS ON THE GLASS. A twin on the right canvas with the figure drawn
        smaller, or higher, inside it would pass the size check and still make the boy jump
        when the theme changed.

        Read with a rule each: the mat's picture is dark on white, the twin is lit on black.
        Using one threshold for both was tried and it cannot work -- there is no brightness
        that is 'drawing' in a picture whose ground is white and in one whose ground is black.
        """
        worst, worst_name = 0, ""
        for figure, plain, twin in self.every_posture():
            with self.subTest(f"{figure}/{plain.stem}"):
                _, ink = self.read(plain, lit=False)
                _, bright = self.read(twin, lit=True)
                off = max(abs(a - b) for a, b in zip(self.box(ink), self.box(bright)))
                if off > worst:
                    worst, worst_name = off, f"{figure}/{plain.stem}"
                self.assertLessEqual(off, self.SITS_WITHIN,
                                     f"{figure}'s coloured {plain.stem} has its drawing {off}px "
                                     f"from where the line drawing puts it, so the figure would "
                                     f"move on the screen when the theme changed")
        self.assertLessEqual(worst, self.SITS_WITHIN, f"worst was {worst}px at {worst_name}")

    def test_they_are_in_colour(self):
        """The point of them, so it is measured rather than taken on the build tool's word. A
        set that came back grey -- an exporter set wrong, a palette collapsed on the way
        through a tool -- would ship as a colour theme that looks like the dark one.

        Measured against what is DRAWN, not against the canvas, which is the lesson that
        changed render.has_colour at 2.46: a share taken over the whole picture is diluted by
        however much black the figure was drawn on. Of the ink actually laid down the twenty
        run from 74.9% to 90.5%, and the line drawings they stand beside are nought.
        """
        import numpy as np
        for figure, plain, twin in self.every_posture():
            with self.subTest(f"{figure}/{plain.stem}"):
                shot, bright = self.read(twin, lit=True)
                coloured = float((shot.max(2) - shot.min(2) > 30)[bright].mean())
                self.assertGreater(coloured, 0.20,
                                   f"{figure}'s coloured {plain.stem} is {100 * coloured:.1f}% "
                                   f"coloured where it is drawn at all, which is a grey picture")


class TheColouredStationMarksTest(unittest.TestCase):
    """The radio stations' own marks, cut out of the coloured radio page Harry drew.

    HIS SHEET IS NOT SHIPPED, and this is the reason. The radio page is not a drawing:
    salaah/radio.py builds it from stations.json, sizes the grid to however many stations
    answer and tools/check_stations.py takes out the ones that do not. Shipping the sheet flat
    would freeze all of that -- a station that stopped answering would stay pictured and stay
    pressable, and adding one would need the sheet redrawn. So the sheet was taken apart into
    ten marks, one beside each stencil, and the page goes on being built as it always was.

    WHAT CAN GO WRONG HERE is not that a mark looks bad. It is that a mark lands on the WRONG
    STATION -- a square cut from the wrong place, or stations.json reordered without the sheet
    being redrawn. That would look perfectly fine on the glass, and the only person who would
    ever notice is a child who pressed Unity FM and got Ramadan FM. It is the fault this class
    exists for.
    """

    #: Where both the stencils and the coloured marks live.
    LOGOS = ASSETS / "content" / "radio" / "logos"

    #: Alpha above this is the mark; the soft edge of a stroke below it is not counted. The
    #: marks keep real alpha, soft edges and all, so a stroke fades out the way it was drawn.
    SOLID = 48

    #: The grid both shapes are squashed onto before they are compared, so a mark drawn at one
    #: size can be matched against a stencil drawn at another.
    GRID = 48

    #: How much more of its own box a mark may cover than its stencil does, in points.
    #:
    #: THE FAULT THIS IS FOR is a mark cut out as a full opaque square. Several of Harry's
    #: squares carry a faint halo spreading to the edges, and cropping to that halo instead of
    #: to the drawing is what the build tool's GROUND threshold had to be raised to stop:
    #: mishary came out as a complete square, 19% fill against its stencil's 19% becoming 100%.
    #:
    #: Asked as a comparison against each mark's OWN stencil rather than against a fixed share,
    #: because the ten are honestly between 19% and 83% full -- unity-fm's logo is a solid
    #: wordmark and nasheeds is thin Arabic script, and no single figure is wrong for both. A
    #: mark runs a few points fuller than its stencil because its edges are soft; today's worst
    #: is ramadan-fm at 8.5 points, and a full square would be 81.
    FULLER_THAN_ITS_STENCIL = 20

    #: How far ahead of its nearest rival a mark has to match its own stencil. See
    #: test_no_mark_has_landed_on_the_wrong_station for why this is a comparison and not a bar.
    AHEAD_BY = 0.10

    def stations(self):
        described = json.loads((self.LOGOS.parent / "stations.json").read_text(encoding="utf-8"))
        return [s["key"] for s in described["stations"]]

    def pairs(self):
        """Each station that has a stencil, with the stencil and the coloured mark beside it.

        Asked of the disk by name, exactly as radio.py asks: a station's artwork is
        logos/<key>.png or there isn't one. Reading a list instead would let the list and the
        folder drift apart, which is the thing being tested.
        """
        out = []
        for key in self.stations():
            plain = self.LOGOS / f"{key}.png"
            if plain.is_file():
                out.append((key, plain, self.LOGOS / f"{key}-colour.png"))
        return out

    def squashed(self, mask):
        """A shape cropped to itself and squashed onto one small grid."""
        import numpy as np
        from PIL import Image
        rows, cols = np.nonzero(mask)
        cut = mask[rows.min():rows.max() + 1, cols.min():cols.max() + 1]
        small = Image.fromarray((cut * 255).astype("uint8")).resize((self.GRID, self.GRID),
                                                                    Image.BILINEAR)
        return np.asarray(small) > 110

    def shape_of(self, path, bar):
        import numpy as np
        from PIL import Image
        with Image.open(path) as im:
            alpha = np.asarray(im.convert("RGBA"))[:, :, 3]
        drawn = alpha > bar
        self.assertTrue(drawn.any(), f"{path.name} is blank")
        return drawn

    def test_every_station_with_a_stencil_has_a_coloured_mark(self):
        """A missing one is not a crash -- radio.py paints the stencil instead -- which is why
        it needs saying out loud: one square on the colour page would be in white line art
        among nine in Harry's colours, and it would look like a fault in his drawing."""
        for key, _, mark in self.pairs():
            with self.subTest(key):
                self.assertTrue(mark.is_file(), f"{key} has no coloured mark")

    def test_no_coloured_mark_is_left_behind(self):
        """A mark for a station that is no longer listed is dead weight in the release, and a
        sign that stations.json and the artwork have come apart."""
        listed = set(self.stations())
        for mark in sorted(self.LOGOS.glob("*-colour.png")):
            with self.subTest(mark.stem):
                key = mark.stem[:-len("-colour")]
                self.assertIn(key, listed,
                              f"{mark.name} is a mark for a station stations.json does not list")

    def test_a_mark_is_cut_to_its_drawing_and_not_to_the_square_around_it(self):
        """Harry's squares carry a faint halo spreading to their edges, and a mark cropped to
        the halo is a filled rectangle wearing the drawing's colours. On the glass it would
        read as a coloured tile where the other nine are marks."""
        worst, worst_name = 0.0, ""
        for key, plain, mark in self.pairs():
            with self.subTest(key):
                his = float(self.shape_of(mark, self.SOLID).mean())
                theirs = float(self.shape_of(plain, 40).mean())
                fuller = 100 * (his - theirs)
                if fuller > worst:
                    worst, worst_name = fuller, key
                self.assertLess(fuller, self.FULLER_THAN_ITS_STENCIL,
                                f"{key}'s mark fills {100 * his:.0f}% of its box where its "
                                f"stencil fills {100 * theirs:.0f}%, so it has been cut to the "
                                f"square around the drawing rather than to the drawing")
        self.assertLess(worst, self.FULLER_THAN_ITS_STENCIL,
                        f"worst was {worst:.1f} points at {worst_name}")

    def test_no_mark_has_landed_on_the_wrong_station(self):
        """Every mark must look more like its own station's stencil than like any other's.

        ASKED AS A COMPARISON, not against a threshold, because there is no threshold that
        works: the weakest true pairing is radio-seerah at 0.61, whose mosque glyph Harry
        redrew, and the strongest false one is radio-sunna against unity-fm at 0.64, two round
        marks of a similar weight. Any fixed bar either passes a swap or fails a redraw.
        Whether each mark beats its own nearest rival is a different question, and the ten
        answer it by 0.245 at worst.
        """
        pairs = self.pairs()
        marks = {key: self.squashed(self.shape_of(mark, self.SOLID)) for key, _, mark in pairs}
        stencils = {key: self.squashed(self.shape_of(plain, 40)) for key, plain, _ in pairs}

        def overlap(one, other):
            return float((one & other).sum()) / max(int((one | other).sum()), 1)

        for key, mine in marks.items():
            with self.subTest(key):
                scored = sorted(((overlap(mine, shape), other)
                                 for other, shape in stencils.items()), reverse=True)
                (best, whose), (next_best, runner) = scored[0], scored[1]
                self.assertEqual(key, whose,
                                 f"{key}'s coloured mark looks more like {whose}'s stencil "
                                 f"({best:.3f}) than like its own. A mark has landed on the "
                                 f"wrong station, and the page would look perfectly fine.")
                self.assertGreaterEqual(best - next_best, self.AHEAD_BY,
                                        f"{key}'s mark matches its own stencil {best:.3f} and "
                                        f"{runner}'s {next_best:.3f} -- too close to tell which "
                                        f"station it belongs to")

    #: A mark more than this share of whose pixels are half-transparent is a soft one.
    MOSTLY_SOFT = 0.80

    #: How many of the ten are allowed to be. See below.
    SOFT_ONES_ALLOWED = 2

    def test_the_marks_have_not_been_cut_out_of_an_animated_sheet_again(self):
        """Harry, 20 November 2026: "the old one was a gif and its animation was fuzzy".

        He was right, and he saw it on the glass before any measurement here did. His first
        coloured radio page had a colour running across the marks. The build tool takes the
        middle value of each pixel across the frames, which removes the sweep -- but it cannot
        sharpen a stroke whose edge the sweep moved, because an edge that is half-lit in every
        frame is half-lit in the middle one too. Cut from the still sheet he sent the next
        morning, the share of half-transparent pixels across the ten fell from 65% to 45%.

        THE OLD SHEET IS STILL ON DISK in a working folder, so re-cutting from it is one
        mistyped filename away, and the result would pass every other test in this class: the
        marks would land on the right stations, be cut to their drawings and be in colour. They
        would just be soft, and nobody would notice until Harry did.

        COUNTED, NOT AVERAGED, and not asked of each mark on its own. `mishary` is 93% soft and
        always has been -- it is drawn as a glow, and it was the only one of the ten the still
        sheet did not improve -- so a bar every mark had to clear would fail on honest artwork.
        An average would be dragged about by any single redraw. How MANY of the ten are mostly
        soft is the question that survives both: one is today, four were from the animated
        sheet, and the bar sits at two so that Harry can draw another glowing mark without
        being told it is a fault.
        """
        import numpy as np
        from PIL import Image
        soft = []
        for key, _, mark in self.pairs():
            with Image.open(mark) as im:
                alpha = np.asarray(im.convert("RGBA"))[:, :, 3].astype(int)
            drawn = alpha > 25
            self.assertTrue(drawn.any(), f"{mark.name} is blank")
            share = float(((alpha > 25) & (alpha < 230)).sum()) / float(drawn.sum())
            if share > self.MOSTLY_SOFT:
                soft.append(f"{key} {100 * share:.0f}%")
        self.assertLessEqual(len(soft), self.SOFT_ONES_ALLOWED,
                             f"{len(soft)} of the ten marks are mostly half-transparent "
                             f"({', '.join(soft)}), which is what cutting them out of an "
                             f"animated sheet does to them")


class NoColouredFilmIsTurnedOverTest(unittest.TestCase):
    """Every coloured film in the tree, asked whether the mat would invert it.

    THIS IS THE FAULT 2.46, 2.47 AND 2.49 EACH SHIPPED ONCE, in a different screen each time:
    the front door, the world globe, and now the knowledge menu. Colour is a dark palette, so
    anything that inverts for a dark page inverts Harry's paintings too unless it is told not
    to -- and the telling is done by measuring the film, in render.has_colour. A film the
    measurement does not recognise as coloured comes up as its own negative: his black sheet
    turns white, with black tile outlines, which is exactly what he reported on 20 November.

    ASKED OF THE DISK, NOT OF A LIST, and that is the whole point of the class. The screen-side
    test of the coloured menus walks one menu, because walking all five through the interface
    means knowing how each is reached; this one needs no interface at all, so it can take every
    `*-colour.gif` there is and will take the next one the day it is added. The knowledge menu
    had been wrong since 2.47 and the suite did not notice, because the suite was looking at the
    children's menu.

    WHY THE MEASUREMENT MISSED IT. The knowledge menu is one wu'du tile on a sheet of eighteen,
    seventeen of them empty spares waiting to be drawn, so a third of a per cent of that sheet
    carries colour where the other coloured films carry five to fifty. The bar was 2%. It is now
    0.1%, and render.COLOUR_ENOUGH carries the sweep that settled it.
    """

    def every_coloured_film(self):
        found = sorted(ASSETS.rglob("*-colour.gif"))
        found.append(ASSETS / "world" / "globe.gif")        # 3.00: the one film that is coloured for every theme
        self.assertGreaterEqual(len(found), 8,
                                "the coloured films have moved or gone; this test is looking at "
                                "nothing")
        return found

    def test_the_mat_can_see_that_every_coloured_film_is_coloured(self):
        """The question the screen asks, asked here of each file in turn.

        `filmsheet.how_it_turns` is what the screens call, and KEEP is the answer that means
        "draw this as it was painted". STAMP or LIFT both mean the film gets turned over on a
        dark page, which is what colour is.
        """
        from salaah.filmsheet import how_it_turns, KEEP
        from salaah.qt import QtGui
        for film in self.every_coloured_film():
            with self.subTest(film.relative_to(ASSETS)):
                pix = QtGui.QPixmap(str(film))
                self.assertFalse(pix.isNull(), f"{film.name} will not load")
                self.assertEqual(KEEP, how_it_turns(pix),
                                 f"{film.relative_to(ASSETS)} would be turned over on a dark "
                                 f"page, so the colour theme shows it as its own negative")

    def test_each_one_is_clear_of_the_bar_rather_than_sitting_on_it(self):
        """How much room there is, reported rather than merely passed.

        A film that cleared the bar by a hair would pass the test above and still be one redraw
        away from failing on Harry's machine instead of here. The thinnest margin in the tree is
        what this prints, and the knowledge menu is it: 0.0036 against a bar of 0.001.
        """
        from salaah.render import has_colour, COLOUR_ENOUGH
        from salaah.qt import QtGui
        thinnest, which = 1.0, ""
        for film in self.every_coloured_film():
            pix = QtGui.QPixmap(str(film))
            # The same walk render.has_colour does, so the number reported is the number it
            # judges on -- a figure measured over every pixel would not be the one that decides.
            image = pix.toImage()
            step = max(1, min(image.width(), image.height()) // 64)
            lit = seen = 0
            for y in range(0, image.height(), step):
                for x in range(0, image.width(), step):
                    c = image.pixelColor(x, y)
                    if c.alpha() < 8:
                        continue
                    if max(c.red(), c.green(), c.blue()) - \
                            min(c.red(), c.green(), c.blue()) > 40:
                        lit += 1
                    seen += 1
            share = lit / max(seen, 1)
            with self.subTest(film.relative_to(ASSETS)):
                self.assertTrue(has_colour(pix), f"{film.name} is not read as coloured")
            if share < thinnest:
                thinnest, which = share, str(film.relative_to(ASSETS))
        self.assertGreater(thinnest, COLOUR_ENOUGH,
                           f"{which} clears the bar by nothing: {thinnest:.5f} against "
                           f"{COLOUR_ENOUGH}")

    def test_a_line_drawing_is_still_turned_over_after_dark(self):
        """THE OTHER SIDE OF THE SAME BAR, and the reason it was not simply set to zero.

        Six pictures in the tree are white line art drawn ON black and must still invert for the
        light theme -- the muezzin's azaan film, the pillar-match board, the three mosque mazes
        and the inner arch. They are the files that kill the rule anybody reaches for first
        ("never invert something drawn on black"), and they are named here so that lowering the
        bar further has to answer to them.
        """
        from salaah.render import has_colour
        from salaah.qt import QtGui
        for name in ("azaan/muezzin.gif", "children/pillar-match-board.png",
                     "children/mosque-maze-beginner.png", "children/mosque-maze-medium.png",
                     "children/mosque-maze-expert.png", "mosque/arch-inner.png"):
            path = ASSETS / name
            with self.subTest(name):
                if not path.is_file():
                    continue
                pix = QtGui.QPixmap(str(path))
                self.assertFalse(pix.isNull(), f"{name} will not load")
                self.assertFalse(has_colour(pix),
                                 f"{name} is being read as coloured artwork, so it would stay "
                                 f"white-on-black on a white page")


class CountingWhatThePiHasOutstandingTest(unittest.TestCase):
    """salaah/packages.py: it counts apt's outstanding updates and writes one line about them.

    Harry, 27 November 2026: "could i have something in place that updates packages like sudo
    update. i am thinking that if the mat is being updated, should packages/software on pi be
    updated at same time?" -- and, when the answer was that it should not and that the mat
    could report instead, "do it".

    EVERY TEST HERE FEEDS IT CANNED apt OUTPUT. Running the real apt would make this suite's
    result depend on the machine it runs on, which is the one thing a suite must not do.
    """

    REAL = (
        "Reading package lists...\n"
        "Building dependency tree...\n"
        "The following packages have been kept back:\n"
        "  fonts-crosextra-caladea\n"
        "Inst libapt-pkg6.0t64 [2.8.3] (2.8.4 Debian:12/stable, Debian-Security:12/stable "
        "[arm64])\n"
        "Inst chromium [138.0] (139.0 Raspberry Pi Foundation:bookworm [arm64])\n"
        "Inst libfreetype6 [2.12] (2.13 Debian-Security:12/stable [arm64])\n"
        "Conf libapt-pkg6.0t64 (2.8.4 Debian:12/stable [arm64])\n"
        "3 upgraded, 0 newly installed, 0 to remove and 1 not upgraded.\n"
    )

    def answers(self, stdout="", code=0, blow_up=None):
        """A stand-in for subprocess.run that records how it was called."""
        calls = []

        def run(argv, **kw):
            calls.append((argv, kw))
            if blow_up is not None:
                raise blow_up
            return SimpleNamespace(returncode=code, stdout=stdout, stderr="")

        run.calls = calls
        return run

    # ------------------------------------------------------------------ what it reads

    def test_it_counts_the_updates_and_which_of_them_are_security(self):
        from salaah import packages
        out = packages.count(run=self.answers(self.REAL), lists=Path("/nonexistent-lists"))
        self.assertEqual(3, out.total)
        self.assertEqual(2, out.security, "the two from a security archive were not picked out")
        self.assertEqual(1, out.held)

    def test_the_security_count_does_not_depend_on_one_distribution_spelling_it(self):
        """Raspberry Pi OS, Debian and Ubuntu all name their security archive differently and
        the mat may yet be any of them, so this matches the word rather than an archive."""
        from salaah import packages
        for origin in ("Debian-Security:12/stable", "Raspbian-Security:11/oldstable",
                       "Ubuntu:24.04/noble-security", "Debian:12/stable-security"):
            with self.subTest(origin):
                canned = (f"Inst thing [1] (2 {origin} [arm64])\n"
                          "1 upgraded, 0 newly installed, 0 to remove and 0 not upgraded.\n")
                out = packages.count(run=self.answers(canned), lists=Path("/nonexistent-lists"))
                self.assertEqual(1, out.security, f"{origin} was not read as security")

    def test_an_upgrade_that_is_not_security_is_not_counted_as_one(self):
        from salaah import packages
        canned = ("Inst chromium [138] (139 Raspberry Pi Foundation:bookworm [arm64])\n"
                  "1 upgraded, 0 newly installed, 0 to remove and 0 not upgraded.\n")
        out = packages.count(run=self.answers(canned), lists=Path("/nonexistent-lists"))
        self.assertEqual(1, out.total)
        self.assertEqual(0, out.security)

    # ------------------------------------------------------------------ what it never does

    def test_it_only_ever_simulates_and_never_needs_root(self):
        """THE WHOLE POINT OF THE MODULE. -s simulates and Debug::NoLocking lets it run
        without the dpkg lock, which is what lets it run as the app's own user. A version of
        this that could install something would be a thing that installs something on a
        child's mat at two minutes past boot, unattended."""
        from salaah import packages
        run = self.answers(self.REAL)
        packages.count(run=run, lists=Path("/nonexistent-lists"))
        argv, _kw = run.calls[0]
        self.assertIn("-s", argv, "it is not simulating")
        self.assertIn("Debug::NoLocking=true", argv, "it would want the dpkg lock, so root")
        for dangerous in ("install", "upgrade -y", "-y", "--yes", "remove", "dist-upgrade",
                          "full-upgrade", "autoremove", "sudo"):
            self.assertNotIn(dangerous, argv, f"{dangerous!r} is in the command line")

    def test_nothing_in_the_module_can_install_anything(self):
        """Read on the source rather than on behaviour: the test above only proves what one
        call did, and the thing worth ruling out is a second code path nobody is calling yet.

        CODE ONLY, with the comments and docstrings taken out -- but NOT the string literals,
        which is the distinction that makes this worth having. The prose explains at length
        why the mat does not run `sudo apt update`, and quotes Harry asking for it, so a test
        that read the whole file would fire on the explanation. A test that dropped every
        string instead would be blind to `("sudo", "apt", "install")`, which is the one thing
        it exists to catch. ast.unparse drops the comments and keeps the strings.
        """
        import ast
        from salaah import packages
        tree = ast.parse(Path(packages.__file__).read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, (ast.Module, ast.ClassDef,
                                     ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            first = node.body[0] if node.body else None
            if (len(node.body) > 1 and isinstance(first, ast.Expr)
                    and isinstance(first.value, ast.Constant)
                    and isinstance(first.value.value, str)):
                node.body.pop(0)
        code = ast.unparse(tree)
        self.assertIn("apt-get", code, "the stripping took the command out too, so this "
                                       "test would pass on any file at all")
        # Whole words, because the parser legitimately contains "newly installed" -- apt's own
        # summary line, which this module reads. A substring test fires on that and the honest
        # fix is a tighter pattern, not a shorter list.
        for dangerous in (r"\bsudo\b", r"\bpkexec\b", r"\binstall\b", r"--yes\b", r"\b-y\b",
                          r"\bautoremove\b", r"\bdpkg\b", r"os\.system", r"shell\s*=\s*True",
                          r"dist-upgrade", r"full-upgrade", r"\bPopen\b"):
            self.assertIsNone(re.search(dangerous, code),
                              f"{dangerous} appears in the CODE of packages.py")

    def test_it_asks_apt_in_english_whatever_the_mat_is_set_to(self):
        """apt's summary line is translated. On an Urdu mat the English words this parses
        would simply not be there, every count would come back unknown, and the report would
        be a decoration. Forcing the locale is what makes it a report."""
        from salaah import packages
        run = self.answers(self.REAL)
        packages.count(run=run, lists=Path("/nonexistent-lists"))
        _argv, kw = run.calls[0]
        self.assertEqual("C", kw["env"]["LC_ALL"])
        self.assertEqual("C", kw["env"]["LANG"])

    def test_it_gives_up_rather_than_waits(self):
        from salaah import packages
        run = self.answers(self.REAL)
        packages.count(run=run, lists=Path("/nonexistent-lists"))
        _argv, kw = run.calls[0]
        self.assertTrue(0 < kw["timeout"] <= 300, f"timeout is {kw.get('timeout')!r}")

    # ------------------------------------------------------------------ when it cannot tell

    def test_not_knowing_is_not_the_same_as_nothing_outstanding(self):
        """Zero updates and "I could not ask" are opposite pieces of news. If a failure came
        back as 0 the journal would say the mat was up to date on the day apt stopped
        answering, which is the most misleading line this module could possibly print."""
        from salaah import packages
        for what, run in (
                ("no apt", self.answers(blow_up=FileNotFoundError())),
                ("apt failed", self.answers(code=100)),
                ("no summary", self.answers("Reading package lists...\n")),
                ("timed out", self.answers(
                    blow_up=subprocess.TimeoutExpired(cmd="apt-get", timeout=1))),
        ):
            with self.subTest(what):
                out = packages.count(run=run, lists=Path("/nonexistent-lists"))
                self.assertFalse(out.known, "a failure was reported as a real count")
                self.assertEqual(-1, out.total)
                self.assertTrue(out.trouble, "it failed without saying why")
                self.assertNotIn("nothing outstanding", packages.sentence(out))

    def test_a_failure_never_reaches_the_app(self):
        from salaah import packages
        said = []
        packages.report(log=said.append, run=self.answers(blow_up=RuntimeError("apt exploded")),
                        lists=Path("/nonexistent-lists"))
        self.assertEqual(1, len(said))
        self.assertIn("apt exploded", said[0])

    # ------------------------------------------------------------------ how old the answer is

    def test_it_says_how_stale_the_package_lists_are(self):
        """apt counts against whatever it last fetched, and fetching needs root, so this
        module can never refresh them. "0 outstanding" could mean "nothing new since a fetch
        a year ago", so the number is worthless without its age."""
        import tempfile
        from salaah import packages
        with tempfile.TemporaryDirectory() as folder:
            lists = Path(folder)
            (lists / "something_Packages").write_text("x")
            then = os.path.getmtime(lists / "something_Packages")
            out = packages.count(run=self.answers(self.REAL), lists=lists,
                                 now=lambda: then + 3 * 86400)
            self.assertAlmostEqual(3.0, out.lists_age, places=2)
            self.assertIn("3.0 days ago", packages.sentence(out))

    def test_an_age_it_cannot_work_out_is_said_rather_than_guessed(self):
        from salaah import packages
        out = packages.count(run=self.answers(self.REAL), lists=Path("/nonexistent-lists"))
        self.assertIsNone(out.lists_age)
        self.assertIn("age unknown", packages.sentence(out))

    # ------------------------------------------------------------------ the line itself

    def test_the_line_says_it_changed_nothing(self):
        """Read by Harry in a journal, possibly months later, possibly after something broke.
        The one thing it must never be is ambiguous about whether the mat did anything."""
        from salaah import packages
        line = packages.report(log=lambda s: None, run=self.answers(self.REAL),
                               lists=Path("/nonexistent-lists"))
        self.assertIn("Nothing has been changed.", line)

    def test_nothing_outstanding_reads_as_nothing_outstanding(self):
        from salaah import packages
        canned = "0 upgraded, 0 newly installed, 0 to remove and 0 not upgraded.\n"
        out = packages.count(run=self.answers(canned), lists=Path("/nonexistent-lists"))
        self.assertTrue(out.known)
        self.assertEqual(0, out.total)
        self.assertIn("nothing outstanding", packages.sentence(out))

    def test_one_update_is_not_called_one_updates(self):
        from salaah import packages
        canned = ("Inst thing [1] (2 Debian:12/stable [arm64])\n"
                  "1 upgraded, 0 newly installed, 0 to remove and 0 not upgraded.\n")
        out = packages.count(run=self.answers(canned), lists=Path("/nonexistent-lists"))
        self.assertIn("1 update outstanding", packages.sentence(out))


class TheSpeedRunClockTest(unittest.TestCase):
    """Journey to the Mosque, timed. Harry, 27 November 2026: "i am thinking of a good old
    fashioned speed run ;) as soon as your feet move the clock starts and stops when you get to
    mosque... the lowest time is the record and could be saved and then displayed for future
    time to beat. each map will keep track of its own scores."

    THE CLOCK IS TESTED WITHOUT WAITING FOR IT. Rules takes its `now` from outside, the same
    arrangement backlight.py and power.py use, so a run that takes forty seconds on a mat takes
    none at all here and the numbers are exact rather than nearly right.
    """

    def test_initials_are_cleaned_before_they_are_trusted(self):
        """Letters only, upper case, three at most, and "" for anything that is not.

        EVERYTHING COMING OFF THE DISK GOES THROUGH HERE TOO. settings.json is a plain file on
        a mat whose SSH password is still the default; whatever is in it is drawn on the side
        screen as it stands. A name field is the first thing in that file that a person types,
        so it is the first thing to be careful with.
        """
        from salaah.mosque_maze import clean_initials
        for raw, want in (("has", "HAS"), ("HAS", "HAS"), ("h a s", "HAS"),
                          ("HASSAN", "HAS"), ("H4S", "HS"), ("", ""), ("123", ""),
                          ("<b>x", "BX"), ("  ", ""), ("H-A-S", "HAS")):
            with self.subTest(raw=raw):
                self.assertEqual(want, clean_initials(raw))
        for junk in (None, 7, [], {}):
            with self.subTest(junk=junk):
                self.assertEqual("", clean_initials(junk))

    def test_the_blocked_list_holds_no_readable_words(self):
        """Harry, 29 November 2026: "also concerned about SEX & other crude words being
        entered, thoughts."

        The list is hashes, not words, and this is what keeps it that way. The repository is
        public and has his name on it; a list of slurs sitting in a prayer-mat project is not
        something to put there. Three letters is 17,576 combinations so anybody who wants them
        back can have them in a second -- this is not secrecy, it is not writing them down.
        """
        import re
        from salaah.mosque_maze import NOT_ON_THE_BOARD
        self.assertGreater(len(NOT_ON_THE_BOARD), 40, "the list has been gutted")
        for entry in NOT_ON_THE_BOARD:
            self.assertRegex(entry, r"^[0-9a-f]{12}$",
                             f"{entry!r} is not a hash, so a word has been written down")

    def test_the_obvious_ones_are_refused_and_ordinary_initials_are_not(self):
        """The filter is not the defence -- it is English-heavy and this family speaks Urdu,
        so something will get through, and `forget_one` is the real backstop. It should still
        catch the first thing a child tries, and must not catch a child."""
        from salaah.mosque_maze import allowed
        for no in ("SEX", "sex", "ASS", "FUK", "TIT"):
            with self.subTest(no=no):
                self.assertFalse(allowed(no), f"{no} would go on the board")
        for yes in ("HAS", "AMI", "ZZZ", "ABC", "MUM", "DAD", "ALI", "AYA", "IBR"):
            with self.subTest(yes=yes):
                self.assertTrue(allowed(yes), f"{yes} is somebody's initials and was refused")
        for short in ("", "H", "HA", "H4"):
            with self.subTest(short=short):
                self.assertFalse(allowed(short), "an unfinished name is not ready to accept")

    def test_a_new_record_does_not_take_somebody_elses_initials(self):
        """The one that would actually have shipped wrong.

        A new time pushes into the MIDDLE of the board and shunts everything below it down a
        place. Sorting the times while leaving the names where they sat would hand the new run
        the initials of whoever used to hold that position, and knock the slowest name onto a
        time that was never theirs. The pair is sorted, not the two lists.
        """
        from salaah.mosque_maze import remember, board, initials, name_the_run
        records = {}
        remember(records, "hedge", "abc", 90.0, 3)
        name_the_run(records, "hedge", "abc", 90.0, "AAA")
        remember(records, "hedge", "abc", 50.0, 3)
        name_the_run(records, "hedge", "abc", 50.0, "BBB")
        self.assertEqual([50.0, 90.0], board(records, "hedge", "abc"))
        self.assertEqual(["BBB", "AAA"], initials(records, "hedge", "abc"))
        # now one that lands between them
        self.assertTrue(remember(records, "hedge", "abc", 70.0, 3))
        self.assertEqual([50.0, 70.0, 90.0], board(records, "hedge", "abc"))
        self.assertEqual(["BBB", "", "AAA"], initials(records, "hedge", "abc"),
                         "the names did not move with their own times")
        name_the_run(records, "hedge", "abc", 70.0, "CCC")
        self.assertEqual(["BBB", "CCC", "AAA"], initials(records, "hedge", "abc"))

    def test_the_time_is_kept_even_if_nobody_says_who_they_are(self):
        """The record is the achievement; the initials are a label on it. A child who walks
        away from the box, or a mat that loses power while it is open, keeps the time."""
        from salaah.mosque_maze import remember, board, initials
        records = {}
        self.assertTrue(remember(records, "hedge", "abc", 41.6, 3))
        self.assertEqual([41.6], board(records, "hedge", "abc"))
        self.assertEqual([""], initials(records, "hedge", "abc"))

    def test_records_set_before_initials_existed_still_load(self):
        """Harry has three times on the mat right now, saved by 2.63, which wrote no names.
        They must come up with blank initials rather than disappearing."""
        from salaah.mosque_maze import board, initials
        old = {"hedge": {"maze": "abc", "times": [41.6, 58.2, 93.4]}}
        self.assertEqual([41.6, 58.2, 93.4], board(old, "hedge", "abc"))
        self.assertEqual(["", "", ""], initials(old, "hedge", "abc"))
        half = {"hedge": {"maze": "abc", "times": [41.6, 58.2], "names": ["HAS"]}}
        self.assertEqual(["HAS", ""], initials(half, "hedge", "abc"),
                         "a short names list dropped a time off the board")
        junk = {"hedge": {"maze": "abc", "times": [41.6], "names": "HAS"}}
        self.assertEqual([""], initials(junk, "hedge", "abc"))

    def test_the_times_stay_readable_to_a_mat_that_is_rolled_back(self):
        """`board` already reasons about rollback for a regenerated maze, and a name field is
        not worth breaking that for. The times are still a plain list of numbers under
        "times", so a mat taken back to 2.63 finds its records where it left them."""
        from salaah.mosque_maze import remember, name_the_run
        records = {}
        remember(records, "hedge", "abc", 41.6, 3)
        name_the_run(records, "hedge", "abc", 41.6, "HAS")
        kept = records["hedge"]
        self.assertEqual([41.6], kept["times"])
        self.assertTrue(all(isinstance(t, float) for t in kept["times"]),
                        "2.63 reads these as numbers and would choke")
        self.assertEqual(["HAS"], kept["names"])

    def test_initials_cannot_be_written_over_a_time_that_is_not_yours(self):
        """name_the_run fills the slot for the time that was just set, and only if it is still
        unnamed. The box is open while the game is still there to be pressed."""
        from salaah.mosque_maze import remember, name_the_run, initials
        records = {}
        remember(records, "hedge", "abc", 41.6, 3)
        remember(records, "hedge", "abc", 58.2, 3)
        self.assertTrue(name_the_run(records, "hedge", "abc", 41.6, "HAS"))
        self.assertFalse(name_the_run(records, "hedge", "abc", 41.6, "BAD"),
                         "a second answer overwrote initials that were already set")
        self.assertFalse(name_the_run(records, "hedge", "abc", 99.9, "BAD"),
                         "initials landed on a time that is not on the board")
        self.assertFalse(name_the_run(records, "hedge", "abc", 58.2, "SEX"),
                         "a blocked word was written straight into the records")
        self.assertEqual(["HAS", ""], initials(records, "hedge", "abc"))

    def game(self, ticks=None):
        from salaah.mosque_maze import Rules
        clock = iter(ticks) if ticks else None
        g = Rules(now=(lambda: next(clock)) if clock else (lambda: 0.0))
        return g

    def walk_to_the_mosque(self, g):
        """Collect everything and arrive, the way a child eventually does."""
        for _ in range(len(g.items) + 2):
            target = g.nearest_objective()
            if target is None or not g.walk_to(target):
                break
            while g.route:
                g.step()
            if g.finished:
                return True
        return g.finished

    # ------------------------------------------------------------------ when it runs

    def test_it_does_not_start_until_feet_move(self):
        """"As soon as your feet move" -- not when the board appears. A mat can sit on an
        untouched maze all day while somebody is at school, and a clock running through that
        is a lie told before the game began."""
        g = self.game([100.0] * 40)
        self.assertFalse(g.running)
        self.assertEqual(0.0, g.elapsed)
        g.walk_to(g.nearest_objective())
        self.assertFalse(g.running, "planning a route is not taking a step")
        g.step()
        self.assertTrue(g.running, "a step was taken and nothing started counting")

    def test_a_tap_that_moves_nobody_does_not_start_it(self):
        """A tap at a hedge. It never reaches _arrive, which is exactly why the clock lives
        there and not in the touch handler."""
        g = self.game([100.0] * 10)
        wall = next((x, y) for x in range(g.WIDTH) for y in range(g.HEIGHT)
                    if (x, y) not in g.active)
        g.touch_to(wall)
        self.assertFalse(g.running, "a tap at a wall started the clock")
        self.assertIsNone(g.began)

    def test_it_stops_on_arrival_and_the_figure_stops_moving(self):
        from itertools import count
        ticks = count(500.0, 0.25)
        g = self.game()
        g.now = lambda: next(ticks)
        self.assertTrue(self.walk_to_the_mosque(g), "the journey could not be walked")
        self.assertFalse(g.running, "it is still counting after arriving")
        stopped = g.elapsed
        for _ in range(20):
            next(ticks)
        self.assertEqual(stopped, g.elapsed, "the figure moved after the clock stopped")

    def test_arriving_already_means_everything_was_collected(self):
        """Harry asked that the ten count towards the record. They already do, and not because
        the speed run added a rule: the gate only opens when all ten are in, and arriving is
        being inside the mosque with the gate open. A sprint past the lot cannot end the game,
        so every time on the board is a time for the whole journey."""
        g = self.game([0.0] * 400)
        self.assertTrue(self.walk_to_the_mosque(g))
        self.assertEqual(len(g.items), len(g.collected))
        self.assertTrue(g.gate_open)

    # ------------------------------------------------------------------ interrupted runs

    def test_an_interrupted_run_still_finishes_but_cannot_take_a_record(self):
        """The azaan, a prayer-time notice, the sleep switch. A time with a gap in the middle
        is not one anybody can beat fairly -- but making a child walk the whole maze again
        because the call to prayer sounded would be a small cruelty on this of all devices."""
        from itertools import count
        ticks = count(0.0, 0.1)
        g = self.game()
        g.now = lambda: next(ticks)
        g.walk_to(g.nearest_objective())
        g.step()
        g.spoil()
        self.assertTrue(g.spoiled)
        self.assertTrue(self.walk_to_the_mosque(g), "a spoiled run could not be finished")
        self.assertGreater(g.elapsed, 0, "it finished without a time to show")

    def test_spoiling_a_run_nobody_has_started_marks_nothing(self):
        """Leaving the game before taking a step must not poison the next run: the screen is
        hidden and shown again every time the children's menu is opened."""
        g = self.game([0.0] * 10)
        g.spoil()
        self.assertFalse(g.spoiled, "a run that had not begun was marked")

    def test_starting_again_clears_the_clock_and_the_mark(self):
        g = self.game([0.0] * 400)
        g.walk_to(g.nearest_objective())
        g.step()
        g.spoil()
        g.restart()
        self.assertIsNone(g.began)
        self.assertIsNone(g.ended)
        self.assertFalse(g.spoiled)
        self.assertEqual(0.0, g.elapsed)

    # ------------------------------------------------------------------ the board

    def test_each_scenery_keeps_its_own_times(self):
        """"each map will keep track of its own scores"."""
        from salaah.mosque_maze import Rules, board, remember
        g = self.game([0.0] * 10)
        prints = {}
        for scene in range(len(Rules.BACKGROUNDS)):
            g.scene = scene
            g.restart()
            prints[g.level["name"]] = g.fingerprint
        self.assertEqual(len(prints), len(set(prints.values())),
                         f"two sceneries share a fingerprint: {prints}")
        records = {}
        remember(records, "hedge", prints["hedge"], 30.0, Rules.KEEPS)
        remember(records, "city", prints["city"], 90.0, Rules.KEEPS)
        self.assertEqual([30.0], board(records, "hedge", prints["hedge"]))
        self.assertEqual([90.0], board(records, "city", prints["city"]))

    def test_it_keeps_the_best_three_shortest_first(self):
        from salaah.mosque_maze import board, remember
        records = {}
        for seconds in (41.2, 38.9, 55.0, 39.4, 12.5):
            remember(records, "hedge", "abc", seconds, 3)
        self.assertEqual([12.5, 38.9, 39.4], board(records, "hedge", "abc"))

    def test_a_time_that_does_not_make_the_board_says_so(self):
        from salaah.mosque_maze import remember
        records = {}
        for seconds in (10.0, 11.0, 12.0):
            self.assertTrue(remember(records, "hedge", "abc", seconds, 3))
        self.assertFalse(remember(records, "hedge", "abc", 99.0, 3),
                         "a slower time than all three claimed a place")
        self.assertTrue(remember(records, "hedge", "abc", 10.5, 3),
                        "a time good enough for second did not get on")

    def test_a_record_does_not_outlive_the_maze_it_was_set_on(self):
        """THE ONE THAT IS CHEAP NOW AND EXPENSIVE LATER. The three mazes are generated at
        release time and frozen into BACKGROUNDS. Regenerate one and every time set on the old
        one is an unbeatable ghost with nothing on the screen to explain it."""
        from salaah.mosque_maze import board, remember
        records = {}
        remember(records, "hedge", "theoldmaze", 30.0, 3)
        self.assertEqual([30.0], board(records, "hedge", "theoldmaze"))
        self.assertEqual([], board(records, "hedge", "anewmaze"),
                         "a time set on a different maze is still being shown")
        remember(records, "hedge", "anewmaze", 80.0, 3)
        self.assertEqual([80.0], board(records, "hedge", "anewmaze"),
                         "the new maze's board was mixed with the old maze's times")

    def test_the_fingerprint_follows_the_walls_and_not_the_paint(self):
        """Redrawing the hedges without moving them is a new look at the same maze, and a good
        time should survive it. Moving a wall is a different maze and should not."""
        from salaah.mosque_maze import Rules
        g = self.game([0.0] * 10)
        before = g.fingerprint
        level = dict(Rules.BACKGROUNDS[0])
        level["asset"] = "something-else.png"
        painted = Rules(now=lambda: 0.0)
        painted.BACKGROUNDS = (level,) + Rules.BACKGROUNDS[1:]
        painted.scene = 0
        painted.restart()
        self.assertEqual(before, painted.fingerprint,
                         "repainting the board retired its records")
        moved = dict(level)
        moved["start"] = (level["start"][0] + 1, level["start"][1])
        shifted = Rules(now=lambda: 0.0)
        shifted.BACKGROUNDS = (moved,) + Rules.BACKGROUNDS[1:]
        shifted.scene = 0
        shifted.restart()
        self.assertNotEqual(before, shifted.fingerprint,
                            "moving the start kept the old maze's records")

    def test_rubbish_in_the_settings_file_is_ignored_rather_than_crashing(self):
        """settings.json is a file on a mat that a person can edit, and a game that will not
        open because somebody put a string where a number goes is worse than no records."""
        from salaah.mosque_maze import board
        cases = (
            ("nothing saved yet", {}, []),
            ("a string where the record goes", {"hedge": "nonsense"}, []),
            ("no times at all", {"hedge": {"maze": "abc"}}, []),
            ("times that are not a list", {"hedge": {"maze": "abc", "times": "fast"}}, []),
            ("one good time among rubbish",
             {"hedge": {"maze": "abc", "times": [None, -4, "x", 12.0]}}, [12.0]),
        )
        for what, records, want in cases:
            with self.subTest(what):
                self.assertEqual(want, board(records, "hedge", "abc"))

    # ------------------------------------------------------------------ how it is written

    def test_the_figure_is_wordless_and_reads_as_a_clock(self):
        from salaah.mosque_maze import as_clock
        self.assertEqual("0:00.0", as_clock(0))
        self.assertEqual("0:09.0", as_clock(9.04))
        self.assertEqual("1:05.5", as_clock(65.55))
        self.assertEqual("10:00.0", as_clock(600))
        self.assertEqual("0:00.0", as_clock(-5), "a negative time showed a minus sign")
        for seconds in (0, 9.04, 65.55, 600):
            self.assertFalse(any(c.isalpha() for c in as_clock(seconds)),
                             "there are letters in the clock, so there is something to translate")

    def test_a_board_survives_being_written_and_read_back(self):
        """The other half of the fault Harry found overnight. The screen's half -- that the
        save is actually called -- is in test_ui; this is whether what it writes comes back.

        A REAL FILE, because the thing being doubted is the file. settings.json is JSON with
        a dataclass either side of it, and a dict field is exactly the shape that quietly
        does not survive: load() keeps only keys it recognises, and a field added without a
        default, or one holding something json cannot write, would come back empty with no
        error anywhere. This is cheap and it is the test that says the records really do
        outlive a power cut.
        """
        import tempfile
        from salaah.settings import Settings
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "settings.json"
            before = Settings()
            before.maze_records["hedge"] = {"maze": "abc123", "times": [38.9, 39.4, 41.2]}
            before.maze_records["city"] = {"maze": "def456", "times": [61.0]}
            before.save(path)
            after = Settings.load(path)
            self.assertEqual(before.maze_records, after.maze_records,
                             "the boards did not survive the trip through the file")
            self.assertEqual([38.9, 39.4, 41.2], after.maze_records["hedge"]["times"])

    def test_two_settings_do_not_share_one_board(self):
        """A mutable default on a dataclass is shared by every instance ever made, so one
        mat's records would appear on another window's board and the suite would hand them
        between tests. field(default_factory=dict) is what stops that, and this is what says
        so."""
        from salaah.settings import Settings
        one, two = Settings(), Settings()
        one.maze_records["hedge"] = {"maze": "abc", "times": [10.0]}
        self.assertEqual({}, two.maze_records,
                         "two Settings are sharing one records dictionary")

    def test_an_older_settings_file_still_loads(self):
        """Every mat updating to 2.59 has a settings.json written before maze_records
        existed. It must open, not fall back to defaults and quietly lose the place name, the
        theme and everything else somebody set."""
        import json, tempfile
        from salaah.settings import Settings
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "settings.json"
            path.write_text(json.dumps({"place": "Bury", "theme": "colour",
                                        "brightness": 70, "recitation": True}))
            old = Settings.load(path)
            self.assertEqual("Bury", old.place, "an older file did not load")
            self.assertEqual("colour", old.theme)
            self.assertEqual({}, old.maze_records, "it invented records from nowhere")


class TheDownloadSaysItIsStillGoingTest(unittest.TestCase):
    """install() reports as bytes arrive, so the screen can show it. Harry, 28 November 2026:
    "could i have a spinning hourglass in the top right of the pop up box, this will give a
    visual indication that it is being downloaded and be patient."

    This half is update.py's: that the callback happens, carries the count, and can never be
    the reason an update fails. What the screen draws with it is in test_ui.
    """

    def served(self, body: bytes):
        """An opener handing the body back in small pieces, like a real connection."""
        import io

        class Answer(io.BytesIO):
            def __enter__(self): return self
            def __exit__(self, *_): return False

        return lambda url, timeout=None: Answer(body)

    def test_it_reports_as_the_bytes_arrive(self):
        from salaah import update
        got = []
        body = b"x" * (update.CHUNK * 3 + 17)
        with tempfile.TemporaryDirectory() as folder:
            update.fetch("http://example/x", into=Path(folder) / "f.zip",
                         opener=self.served(body),
                         tick=lambda done, whole=0: got.append(done))
        self.assertGreaterEqual(len(got), 3, f"only {len(got)} reports for four lumps")
        self.assertEqual(sorted(got), got, "the running total went backwards")
        self.assertEqual(len(body), got[-1], "the last report was not the whole file")

    def test_the_count_is_what_has_arrived_not_what_is_left(self):
        """The screen divides it by the release's byte count to fill the glass, so a count
        running the other way would drain it backwards."""
        from salaah import update
        got = []
        with tempfile.TemporaryDirectory() as folder:
            update.fetch("http://example/x", into=Path(folder) / "f.zip",
                         opener=self.served(b"y" * (update.CHUNK * 2)),
                         tick=lambda done, whole=0: got.append(done))
        self.assertEqual(update.CHUNK, got[0], "the first report was not one lump")

    def test_a_download_with_nobody_watching_still_works(self):
        from salaah import update
        with tempfile.TemporaryDirectory() as folder:
            where = update.fetch("http://example/x", into=Path(folder) / "f.zip",
                                 opener=self.served(b"z" * 40))
            self.assertEqual(b"z" * 40, Path(where).read_bytes())

    def test_a_broken_watcher_cannot_stop_an_update(self):
        """THE RULE THAT MATTERS MOST HERE. This callback paints on the UI thread, which is
        the richest possible source of surprises -- a deleted widget, a theme mid-change. An
        hourglass is not allowed to be the reason a mat fails to update."""
        from salaah import update
        tries = []

        def explode(_got, _whole=0):
            tries.append(1)
            raise RuntimeError("the hourglass fell over")

        with tempfile.TemporaryDirectory() as folder:
            where = update.fetch("http://example/x", into=Path(folder) / "f.zip",
                                 opener=self.served(b"q" * (update.CHUNK * 3)), tick=explode)
            self.assertEqual(update.CHUNK * 3, Path(where).stat().st_size,
                             "the download did not finish")
        self.assertEqual(1, len(tries),
                         "it kept calling a callback that had already thrown")

    def test_unpacking_reports_too_so_the_screen_does_not_freeze_halfway(self):
        """Unpacking 137MB onto an SD card is not quick either, and a screen that moved all
        through the download and then froze for the unpack would be worse than one that never
        moved: the freeze would land exactly where a person had started to trust it."""
        import zipfile
        from salaah.update import Installer, Release
        seen = []
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            zip_path = root / "r.zip"
            with zipfile.ZipFile(zip_path, "w") as z:
                # Both folders, because unpack refuses a release that is missing either.
                for n in range(3):
                    z.writestr(f"salaah/thing{n}.py", "x = 1\n")
                for n in range(2):
                    z.writestr(f"assets/thing{n}.json", "{}\n")
            import hashlib
            said = hashlib.sha256(zip_path.read_bytes()).hexdigest()
            (root / "app").mkdir()          # unpack stages inside the root, which must exist
            Installer(root / "app", tick=lambda _n, _w=0: seen.append(1)).unpack(
                zip_path, Release(version="9.9", url="u", sha256=said))
        self.assertGreaterEqual(len(seen), 5, f"only {len(seen)} reports for five files")

    def test_the_unpack_counts_bytes_rather_than_files(self):
        """New at 2.63, and the reason is what the release actually looks like.

        It is 2,154 members ranging from a 4KB pack to a 4MB recitation. "Files done out of
        files" would crawl through the audio and sprint through the packs -- an hourglass
        that is a true fraction of the wrong thing. The uncompressed sizes are in the zip's
        own directory, already read to get the member list, and cost nothing to total.

        Checked by building a zip with one member a hundred times the size of the others and
        asking where the halfway report lands: by files it would be the third of five, by
        bytes it is inside the big one.
        """
        import zipfile
        from salaah.update import Installer, Release
        seen = []
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            zip_path = root / "r.zip"
            with zipfile.ZipFile(zip_path, "w") as z:
                for n in range(4):
                    z.writestr(f"salaah/small{n}.py", "x = 1\n")
                z.writestr("assets/big.json", "{}" + " " * 200_000)
            import hashlib
            said = hashlib.sha256(zip_path.read_bytes()).hexdigest()
            (root / "app").mkdir()
            # SEGMENTED BY STAGE, because the checksum and the unpack report through the
            # same tick: unpack() checks the zip's sha256 first, ticking with the zip's own
            # size, and only then unpacks, ticking with the uncompressed total. Reading them
            # as one stream was this test's first mistake -- it saw two different totals and
            # called the code wrong when the code was right.
            part = {"name": "(none)"}
            Installer(root / "app",
                      tick=lambda done, whole=0: seen.append((part["name"], done, whole)),
                      stage=lambda name, _r, whole=0: part.__setitem__("name", name)).unpack(
                zip_path, Release(version="9.9", url="u", sha256=said))

        self.assertEqual(["checking", "unpacking"],
                         sorted({name for name, _d, _w in seen}),
                         "unpack no longer announces the two parts of what it does")
        seen = [(d, w) for name, d, w in seen if name == "unpacking"]
        wholes = {whole for _done, whole in seen}
        self.assertEqual(1, len(wholes), f"the total kept changing: {sorted(wholes)}")
        whole = wholes.pop()
        self.assertGreater(whole, 200_000,
                           f"the total is {whole}: that is a count of files, not of bytes")
        done = [d for d, _w in seen]
        self.assertEqual(done, sorted(done), "the count went backwards")
        self.assertEqual(whole, done[-1],
                         "the unpack finished without reporting all of the bytes")
        small = [d for d in done if d < 1000]
        self.assertLessEqual(
            len(small), 4,
            "most of the report is spent on the four tiny files, so this is counting files")


class TheTopicsOf283Test(unittest.TestCase):
    """2.83. Harry, 12 December 2026: five topics for the Knowledge menu -- the five pillars, the
    six articles of faith, Ramadan and fasting, the Prophet's life and the 99 names -- in the
    Hanafi school, in every language, with no new strings in the Arabic pack.

    The text is the app's own writing and unreviewed; what these hold down is its SHAPE, so that
    a language cannot go missing from one page, the 99 cannot become 98, and the scripture on a
    page cannot drift from the Qur'an the app already carries."""

    TOPICS = ("wudu", "pillars", "iman", "fasting", "seerah", "names", "umrah", "hajj", "friday", "isa", "nuh", "musa", "adam", "yusuf", "ibrahim", "ayub", "dawud", "yunus", "angels", "eidfitr", "eidadha")
    #: the boxes on the Knowledge sheet that hold a tile: the prophets are one tile, Prophets, since 3.06
    TILES = ("wudu", "pillars", "iman", "fasting", "prophets", "names", "umrah", "hajj", "friday")
    LANGS = ("en", "fr", "es", "pt", "ru", "ur", "hi", "bn", "zh")
    # The one exception to "a mat set to Arabic shows the English" (2.95): the wu'du steps were
    # explained in Arabic before they became a topic, and dropping that would have taken it away from
    # Arabic mats. The Arabic lives in the topic file, not the Arabic pack. Harry can remove it by
    # deleting the "ar" entries; the explanation of each page then falls back to English.
    ARABIC_KEPT = ("wudu",)

    @classmethod
    def topic(cls, name):
        return json.loads((ASSETS / "content" / "topics" / f"{name}.json").read_text(encoding="utf-8"))

    def test_there_are_nine_files_and_they_are_the_nine_the_screen_knows(self):
        from salaah.topics import TOPICS
        self.assertEqual(self.TOPICS, tuple(TOPICS))
        for name in self.TOPICS:
            data = self.topic(name)
            self.assertEqual(1, data["schema"])
            self.assertEqual(name, data["topic"])
            self.assertEqual("hanafi", data["school"], "the school is kept in the data")

    def test_every_title_note_heading_and_body_is_in_all_nine_languages(self):
        for name in self.TOPICS:
            data = self.topic(name)
            # Wu'du (2.95) keeps the Arabic the old steps had: see ARABIC_KEPT.
            langs = set(self.LANGS) | ({"ar"} if name in self.ARABIC_KEPT else set())
            self.assertEqual(set(self.LANGS), set(data["note"]), f"{name}.note")
            self.assertEqual(langs, set(data["title"]), f"{name}.title")
            for i, item in enumerate(data["items"]):
                for key in ("head", "body"):
                    if key not in item:
                        self.assertEqual("names", name, f"{name}[{i}] has no {key}")
                        continue
                    # 2.98: the introduction to the wu'du menu is new, so it has no Arabic (the Arabic
                    # pack gets no new strings and the page reads in English), as the pillars' has not.
                    here = set(self.LANGS) if (name == "wudu" and i == 0) else langs
                    self.assertEqual(here, set(item[key]), f"{name}[{i}].{key}")
                    for lang, said in item[key].items():
                        self.assertTrue(said.strip(), f"{name}[{i}].{key}.{lang} is empty")

    def test_the_arabic_pack_gets_no_new_strings(self):
        """No topic text in Arabic: the standing rule. A mat set to Arabic shows the English."""
        for name in self.TOPICS:
            if name in self.ARABIC_KEPT:
                continue
            self.assertNotIn('"ar"', json.dumps(self.topic(name), ensure_ascii=False))
        self.assertEqual(("wudu",), self.ARABIC_KEPT, "an Arabic exception was added without a decision")
        pack = json.loads((ASSETS / "packs" / "ar" / "pack.json").read_text(encoding="utf-8")) \
            if (ASSETS / "packs" / "ar" / "pack.json").is_file() else {}
        self.assertNotIn("topic", json.dumps(pack, ensure_ascii=False).lower())

    def test_the_99_names_are_ninety_nine_in_order_with_an_introduction(self):
        data = self.topic("names")
        intro, names = data["items"][0], data["items"][1:]
        self.assertTrue(intro.get("wide"))
        self.assertIn("Bukhari 2736", intro["ref"])
        self.assertEqual(list(range(1, 100)), [n["n"] for n in names])
        for n in names:
            self.assertTrue(n["arabic"].strip(), n)
            self.assertTrue(n["translit"].strip(), n)
            self.assertEqual(set(self.LANGS), set(n["body"]), n["translit"])
        # Al-Wali and Al-Majid are each on the list twice, as meanings that differ; nothing else
        self.assertGreaterEqual(len({n["translit"] for n in names}), 97)
        # 2.97: Harry's own list. Allah is the first, Al-Ahad is not on it, the last is as-Sabur
        self.assertEqual("Allah", names[0]["translit"])
        self.assertEqual("Ar-Rahman", names[1]["translit"])
        self.assertEqual("As-Sabur", names[-1]["translit"])
        self.assertNotIn("Al-Ahad", [n["translit"] for n in names])
        self.assertEqual("Dhul-Jalali wal-Ikram", names[84]["translit"])

    def test_the_pillars_are_five_and_the_articles_of_faith_are_six(self):
        pillars = self.topic("pillars")["items"]       # the hadith, then a page for each (2.96)
        iman = self.topic("iman")["items"]
        self.assertEqual(6, len(pillars))
        self.assertEqual(7, len(iman))
        self.assertEqual("Sahih al-Bukhari 8", pillars[0]["ref"])
        self.assertEqual("Sahih Muslim 8", iman[0]["ref"])

    def test_the_hanafi_particulars_are_where_a_scholar_will_look_for_them(self):
        said = " ".join(i["body"]["en"] for i in self.topic("fasting")["items"])
        self.assertIn("midday", said)
        self.assertIn("kaffarah", said)
        self.assertIn("fidyah", said)

    def test_every_page_with_a_quran_reference_gets_its_arabic_from_the_apps_own_text(self):
        from salaah.topics import scripture
        found = 0
        for name in self.TOPICS:
            for item in self.topic(name)["items"]:
                if "quran" not in item:
                    continue
                found += 1
                arabic, said = scripture(ASSETS, item["quran"])
                self.assertTrue(arabic.strip(), (name, item["quran"]))
                self.assertTrue(said.strip(), (name, item["quran"]))
        self.assertGreaterEqual(found, 4)
        # a verse is one and a run of verses is its verses, and it is the app's own text
        self.assertEqual(1, len(json.loads((ASSETS / "content" / "quran" / "ar" / "112.json")
                                           .read_text(encoding="utf-8"))[:1]))
        five = scripture(ASSETS, [96, 1, 5])[0]
        self.assertEqual(json.loads((ASSETS / "content" / "quran" / "ar" / "96.json")
                                    .read_text(encoding="utf-8"))[0]["text"], five.split(" ", 0)[0][:len(
            json.loads((ASSETS / "content" / "quran" / "ar" / "96.json").read_text(encoding="utf-8"))[0]["text"])])
        self.assertEqual("", scripture(ASSETS, [999, 1, 1])[0])
        self.assertEqual("", scripture(ASSETS, "nonsense")[0])

    def test_no_page_uses_the_ligature_glyph_for_peace_be_upon_him(self):
        """The salawat ligature (U+FDFA) is missing from some faces; the words are written out."""
        for name in self.TOPICS:
            self.assertNotIn("ﷺ", (ASSETS / "content" / "topics" / f"{name}.json").read_text(encoding="utf-8"))

    def test_the_prophet_is_never_named_without_the_blessing_in_english(self):
        import re as _re
        for name in self.TOPICS:
            for i, item in enumerate(self.topic(name)["items"]):
                for key in ("head", "body"):
                    said = item.get(key, {}).get("en", "")
                    for m in _re.finditer(r"Muhammad", said):
                        after = said[m.end():m.end() + 30]
                        before = said[max(0, m.start() - 4):m.start()]
                        if "peace be upon him" in after or "Messenger" in after or "Allah" in said:
                            continue
                        self.fail(f"{name}[{i}].{key}: Muhammad without the blessing: {said!r}")

    def test_the_pages_are_one_to_a_page_and_the_names_six(self):
        from salaah.topics import pages_of
        for name in ("pillars", "iman", "fasting", "seerah", "umrah", "hajj"):
            data = self.topic(name)
            self.assertEqual([1] * len(data["items"]), [len(p) for p in pages_of(data)])
        pages = pages_of(self.topic("names"))
        self.assertEqual([1] + [6] * 16 + [3], [len(p) for p in pages])

    def test_a_missing_or_broken_file_is_none_rather_than_a_crash(self):
        from salaah.topics import load as load_topic
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            self.assertIsNone(load_topic(root, "pillars"))
            (root / "content" / "topics").mkdir(parents=True)
            (root / "content" / "topics" / "pillars.json").write_text("{not json")
            self.assertIsNone(load_topic(root, "pillars"))
            (root / "content" / "topics" / "pillars.json").write_text('{"items": []}')
            self.assertIsNone(load_topic(root, "pillars"))

    def test_the_text_for_a_language_falls_back_to_english(self):
        from salaah.topics import said
        self.assertEqual("one", said({"en": "one"}, "ar"))
        self.assertEqual("deux", said({"en": "one", "fr": "deux"}, "fr"))

    def test_the_five_tiles_are_drawn_into_every_film_and_have_stills(self):
        from PIL import Image
        import numpy as np
        meta = json.loads((ASSETS / "knowledge-menu" / "menu.json").read_text())
        for name in self.TILES:
            self.assertIn(name, meta["tiles"])
            self.assertTrue((ASSETS / "knowledge-menu" / f"{name}.png").is_file(), name)
        for spare in ("spare2", "spare3", "spare4", "spare5", "spare6"):
            self.assertNotIn(spare, meta["tiles"], "the five boxes were renamed")
        for lang, film in sorted(meta["films"].items()):
            with Image.open(ASSETS / "knowledge-menu" / film) as f:
                f.seek(10)
                frame = np.array(f.convert("L"))
            for name in self.TILES:
                x0, y0, x1, y1 = meta["tiles"][name]
                art = frame[y0 + 40:y0 + 200, x0 + 30:x1 - 30]
                caption = frame[y0 + 200:y0 + 275, x0 + 40:x1 - 40]
                self.assertGreater((art < 100).sum(), 600, f"{film}: no art in {name}")
                if (lang, name) != ("ar", "prophets"):      # the Arabic mat gets no new words: the art says it
                    self.assertGreater((caption < 100).sum(), 150, f"{film}: no caption on {name}")
        with Image.open(ASSETS / "knowledge-menu" / "menu-colour.gif") as f:
            f.seek(10)
            colour = np.array(f.convert("L"))
        for name in self.TILES:
            x0, y0, x1, y1 = meta["tiles"][name]
            self.assertGreater((colour[y0 + 40:y0 + 200, x0 + 30:x1 - 30] > 60).sum(), 600, name)
        for lang in meta["films"]:
            words = np.array(Image.open(ASSETS / "knowledge-menu" / "words" / f"{lang}.png").convert("RGBA"))
            for name in self.TILES:
                x0, y0, x1, y1 = meta["tiles"][name]
                if (lang, name) != ("ar", "prophets"):
                    self.assertGreater((words[y0 + 200:y0 + 275, x0 + 40:x1 - 40, 3] > 0).sum(), 150,
                                       f"words/{lang}.png has no caption on {name}")


class TheTilesOf287Test(unittest.TestCase):
    """2.87. Harry, 12 December 2026: the 99 names scroll by themselves and every tile opens a
    full-size picture of itself; the six kalima are one picture with six touchable columns.

    What these hold down is that the DATA agrees with the PICTURES: tiles.json says where each of
    the ninety-nine tiles stands in each long picture, and a touch is turned into a name by
    those numbers alone, so if they drifted from the artwork a tap would open the wrong name and
    nothing else on the mat would notice."""

    THEMES = ("colour", "light", "dark")
    LANGS = ("en", "ar", "bn", "es", "fr", "hi", "pt", "ru", "ur", "zh")
    NAMES = ASSETS / "content" / "topics" / "names"

    @classmethod
    def index(cls):
        return json.loads((cls.NAMES / "tiles.json").read_text(encoding="utf-8"))

    @staticmethod
    def long_picture(theme="light", lang="en"):
        return TheTilesOf287Test.NAMES / "99-names.png"

    @staticmethod
    def rgb_at(im, x, y):
        """The colour at a point of a picture, without converting the whole picture."""
        value = im.getpixel((x, y))
        if isinstance(value, int):
            palette = im.getpalette()
            if palette is None:         # a grey picture
                return (value, value, value)
            return tuple(palette[3 * value:3 * value + 3])
        return tuple(value[:3])

    def test_there_is_one_grid_for_every_theme_and_language(self):
        """2.97: one long picture, English and one theme, so one entry. The old per-theme and
        per-language entries and pictures are gone, and the code falls back to this one."""
        from salaah.topics import tiles_index
        self.assertEqual({"all"}, set(self.index()))
        for theme in self.THEMES:
            for lang in self.LANGS:
                self.assertEqual(self.index()["all"], tiles_index(ASSETS, theme, lang), (theme, lang))
        self.assertFalse(any((self.NAMES / d).exists() for d in ("light", "dark", "colour", "tiles")))

    def test_the_grid_is_five_columns_and_twenty_rows_inside_the_picture(self):
        from PIL import Image
        grid = self.index()["all"]
        wide, high = Image.open(self.long_picture()).size
        self.assertEqual((2058, 5394), (wide, high))
        self.assertEqual([wide, high], grid["size"])
        self.assertEqual(5, len(grid["cols"]))
        self.assertEqual(20, len(grid["rows"]))
        self.assertFalse(grid["rtl"], "the picture is English and runs left to right")
        for line in (grid["cols"], grid["rows"]):
            for (a, size), (b, _) in zip(line, line[1:]):
                self.assertGreater(b, a + size, "two tiles overlap")
        self.assertGreaterEqual(grid["cols"][0][0], 0)
        self.assertLessEqual(sum(grid["cols"][-1]), wide)
        self.assertLessEqual(sum(grid["rows"][-1]), high)

    def test_a_touch_in_the_middle_of_each_tile_is_that_name(self):
        from salaah.topics import name_at
        grid = self.index()["all"]
        for n in range(1, 100):
            row, col = divmod(n - 1, 5)
            (x, w), (y, h) = grid["cols"][col], grid["rows"][row]
            self.assertEqual(n, name_at(grid, x + w / 2, y + h / 2), f"name {n}")

    def test_the_hundredth_place_the_gaps_and_the_heading_are_no_name(self):
        from salaah.topics import name_at
        grid = self.index()["all"]
        (x, w), (y, h) = grid["cols"][4], grid["rows"][19]
        self.assertIsNone(name_at(grid, x + w / 2, y + h / 2), "the last row has four tiles")
        self.assertIsNone(name_at(grid, 100, 60), "the heading")
        (x0, w0), (x1, _) = grid["cols"][0], grid["cols"][1]
        gap = x1 - (x0 + w0)
        self.assertIsNone(name_at(grid, x0 + w0 + gap / 2, y + 5), "between two columns")
        self.assertIsNone(name_at(grid, 100, grid["rows"][0][0] + grid["rows"][0][1] + 9), "between two rows")
        self.assertIsNone(name_at(None, 500, 500))
        self.assertGreater(gap, 16, "a tile's reach into the gap must stay under half of it")

    def test_every_tile_box_sits_on_the_borders_drawn_in_the_picture(self):
        """The box is the tile, not near it: ink on the four borders, the background in the gap
        outside each. This is what stops a tap opening the name beside the one touched."""
        from PIL import Image
        grid = self.index()["all"]
        im = Image.open(self.long_picture()).convert("RGB")
        bg = self.rgb_at(im, 2, 2)
        ink = lambda x, y: sum(abs(a - b) for a, b in zip(self.rgb_at(im, x, y), bg)) > 40
        for r, (y, h) in enumerate(grid["rows"]):
            for c, (x, w) in enumerate(grid["cols"]):
                if r == 19 and c == 4:
                    continue            # the hundredth place is empty
                mx, my = x + w // 2, y + h // 2
                span = lambda x0, y0, dx, dy: any(ink(x0 + dx * k, y0 + dy * k) for k in range(-4, 5))
                self.assertTrue(span(mx, y, 0, 1) and span(mx, y + h, 0, 1), f"r{r} c{c}: no top or bottom border")
                self.assertTrue(span(x, my, 1, 0) and span(x + w, my, 1, 0), f"r{r} c{c}: no side borders")

    def test_the_tile_numbers_are_where_the_artwork_puts_them(self):
        """Each tile's border colour in the long picture is the frame colour of that name's own
        card (teal, gold-brown, sage, red, blue in turn), so a grid shifted by a tile or read the
        wrong way round would pair a name with another name's card."""
        from PIL import Image
        grid = self.index()["all"]
        long = Image.open(self.long_picture()).convert("RGB")
        for n in range(1, 100):
            row, col = divmod(n - 1, 5)
            (x, w), (y, _) = grid["cols"][col], grid["rows"][row]
            seen = max((self.rgb_at(long, x + w // 2, yy) for yy in range(y - 4, y + 8)),
                       key=lambda c: 765 - sum(c))
            card = Image.open(self.NAMES / "cards" / f"{n:02d}.png").convert("RGB")
            frame = min((self.rgb_at(card, 600, yy) for yy in range(0, 140)), key=sum)
            self.assertLess(sum(abs(a - b) for a, b in zip(seen, frame)), 150,
                            f"name {n}: tile border {seen}, card frame {frame}")

    def test_every_name_has_a_card_for_the_small_screen(self):
        from PIL import Image
        folder = self.NAMES / "cards"
        self.assertEqual([f"{n:02d}.png" for n in range(1, 100)], sorted(p.name for p in folder.iterdir()))
        sizes = {Image.open(p).size for p in folder.glob("*.png")}
        self.assertEqual({(1200, 2048)}, sizes)

    def test_a_card_is_plain_where_the_meaning_is_written(self):
        """The band the app writes the meaning in has nothing drawn in it on any card."""
        from PIL import Image
        from salaah.topics import NameCard
        top, bottom = NameCard.BAND
        for n in range(1, 100):
            im = Image.open(self.NAMES / "cards" / f"{n:02d}.png").convert("RGB")
            band = im.crop((NameCard.SIDE, top, im.width - NameCard.SIDE, bottom))
            lo, hi = band.getextrema()[0], band.getextrema()[1]
            self.assertLess(max(lo[1] - lo[0], hi[1] - hi[0]), 14, f"card {n}: something drawn in the meaning's band")

    # The six kalima

    KALIMA = ASSETS / "content" / "topics" / "kalima"

    KALIMA_NAMES = ("tayyabah", "shahadat", "tamjeed", "tawheed", "istighfar", "radd-e-kufr")
    LANGS10 = ("en", "ar", "ur", "es", "fr", "pt", "ru", "hi", "bn", "zh")

    def test_the_old_one_english_picture_and_its_columns_are_gone(self):
        for theme in self.THEMES:
            self.assertFalse((self.KALIMA / theme).exists(), f"the {theme} picture is still here")
        self.assertFalse((self.KALIMA / "six-kalimas.json").exists())

    def test_the_menu_is_a_film_and_its_mirror_at_the_size_the_taps_are_drawn_for(self):
        """2.99. The pack: 1280x580, 72 frames, and the same film mirrored for Arabic and Urdu."""
        from PIL import Image
        for name in ("01.gif", "01-rtl.gif"):
            im = Image.open(self.KALIMA / "films" / name)
            self.assertEqual((1280, 580), im.size, name)
            self.assertEqual(72, im.n_frames, name)

    def test_the_six_taps_name_the_six_kalima_in_order_and_do_not_overlap(self):
        data = json.loads((self.KALIMA / "menu" / "taps.json").read_text(encoding="utf-8"))
        self.assertEqual(list(self.KALIMA_NAMES), data["order"])
        self.assertEqual([1280, 580], data["canvas"])
        for side in ("ltr", "rtl"):
            boxes = [data[side][k]["tap"] for k in data["order"]]
            for i, (x, y, w, h) in enumerate(boxes):
                self.assertLessEqual(x + w, 1280)
                self.assertLessEqual(y + h, 580)
                for j, (x2, y2, w2, h2) in enumerate(boxes[:i]):
                    self.assertTrue(x >= x2 + w2 or x2 >= x + w or y >= y2 + h2 or y2 >= y + h,
                                    f"{side}: taps {j + 1} and {i + 1} overlap")
        # the mirror: the first kalima is at the far right of the top row
        self.assertGreater(data["rtl"]["tayyabah"]["tap"][0], data["rtl"]["shahadat"]["tap"][0])
        self.assertLess(data["ltr"]["tayyabah"]["tap"][0], data["ltr"]["shahadat"]["tap"][0])

    def test_every_name_has_a_label_in_every_language_at_one_size(self):
        from PIL import Image
        for key in self.KALIMA_NAMES:
            for lang in self.LANGS10:
                with self.subTest((key, lang)):
                    path = self.KALIMA / "menu" / "labels" / f"{key}.{lang}.png"
                    self.assertTrue(path.is_file())
                    self.assertEqual((148, 130), Image.open(path).size)

    def test_the_menu_is_found_by_the_picture_menu_machinery_for_every_language(self):
        from salaah.topics import menu_film, menu_taps
        for lang in self.LANGS10:
            with self.subTest(lang):
                want = "01-rtl.gif" if lang in ("ar", "ur") else "01.gif"
                self.assertEqual(want, menu_film(ASSETS, "kalima", lang).name)
                taps, labels, canvas = menu_taps(ASSETS, "kalima", lang)
                self.assertEqual((6, 6, (1280, 580)), (len(taps), len(labels), canvas))
        with tempfile.TemporaryDirectory() as empty:
            self.assertIsNone(menu_film(Path(empty), "kalima", "en"))
            self.assertEqual([], menu_taps(Path(empty), "kalima", "en")[0])

    def test_each_kalima_has_a_frame_with_the_arabic_rubbed_out_and_the_band_plain(self):
        """The Arabic is drawn live, so it must not also be in the picture; and the band the words
        go in, under the divider, is plain."""
        from PIL import Image
        from salaah.passages import FRAME_ARABIC, FRAME_BAND, FRAME_SIZE, frame_picture
        for n in range(1, 7):
            with self.subTest(n):
                path = frame_picture(ASSETS, n)
                self.assertIsNotNone(path)
                im = Image.open(path).convert("RGB")
                self.assertEqual(FRAME_SIZE, im.size)
                ground = im.getpixel((640, 500))
                for name, (x, y, w, h) in (("arabic", FRAME_ARABIC), ("band", FRAME_BAND)):
                    box = im.crop((x, y, x + w, y + h))
                    self.assertEqual({ground}, set(box.getdata()), f"something is drawn in the {name} zone")
                # but the frame is not blank: the number and the divider are there
                self.assertNotEqual({ground}, set(im.crop((30, 30, 100, 100)).getdata()))
                self.assertNotEqual({ground}, set(im.crop((440, 410, 840, 426)).getdata()))
        self.assertIsNone(frame_picture(ASSETS, 7))

    def test_the_arabic_zone_is_the_top_three_quarters_and_the_band_is_under_the_divider(self):
        from salaah.passages import FRAME_ARABIC, FRAME_BAND
        self.assertLessEqual(FRAME_ARABIC[1] + FRAME_ARABIC[3], 405, "the Arabic runs onto the divider")
        self.assertGreater(FRAME_BAND[1], 432, "the words start above the divider")
        self.assertLessEqual(FRAME_BAND[1] + FRAME_BAND[3], 562, "the words run through the frame")
        self.assertGreaterEqual(FRAME_ARABIC[0], 110, "the Arabic runs into the number")

    def test_the_play_button_is_the_quran_recite_buttons_size(self):
        from salaah.passages import KALIMA_PLAY_SHARE
        from salaah.reading import RECITE_SHARE
        self.assertEqual(RECITE_SHARE, KALIMA_PLAY_SHARE)
        self.assertEqual(1.8, KALIMA_PLAY_SHARE)

    def test_the_wudu_title_is_in_every_language_but_arabic(self):
        from salaah.topics import banner_title
        for lang in ("en", "bn", "es", "fr", "hi", "pt", "ru", "ur", "zh"):
            self.assertTrue(banner_title(ASSETS, "wudu", lang), lang)
        self.assertEqual(banner_title(ASSETS, "wudu", "en"), banner_title(ASSETS, "wudu", "ar"),
                         "Arabic gets no new strings, so it reads the English")
        self.assertEqual("Wu'du", banner_title(ASSETS, "wudu", "en"))
        self.assertEqual("fallback", banner_title(ASSETS, "nonsense", "en", "fallback"))


class TheFilmsOf288Test(unittest.TestCase):
    """2.88. Harry, 13 December 2026: the life of the Prophet and Ramadan and fasting each get a
    little looping film a page, which the screen puts beside the words.

    The films arrive from another hand, as files, so what is held down here is the promise made
    to that hand in the brief: one to a page, numbered from 01, 1280x580 (880x660 until 2.90), five
    seconds or so, under 2.5MB, no transparency -- and that a page's file is found by the page's place in the
    topic, so a topic with 15 pages and 14 films shows the fifteenth in full width rather than
    the wrong film."""

    # Umrah (10) and Hajj (13): 2.92 shipped without their films (the release was over the cap a
    # mat on 2.91 will download); 2.93 brings the 23.
    TOPICS = {"pillars": 6, "iman": 7, "wudu": 9, "seerah": 15, "fasting": 11, "umrah": 10, "hajj": 13, "friday": 10, "isa": 12}
    FILMS = ASSETS / "content" / "topics"
    # 3.05: these five were swapped for full-colour WebP (the GIFs went); the rest are still GIFs
    # 3.32: the five pillars and Ramadan followed
    WEBP = ("seerah", "umrah", "hajj", "friday", "isa", "pillars", "fasting", "iman", "wudu")

    def ext(self, topic):
        return "webp" if topic in self.WEBP else "gif"

    def test_every_page_has_its_film_and_nothing_else_is_in_the_folder(self):
        for topic, pages in self.TOPICS.items():
            files = sorted(p.name for p in (self.FILMS / topic / "films").iterdir())
            data = json.loads((self.FILMS / f"{topic}.json").read_text(encoding="utf-8"))
            want = [f"{i:02d}.{self.ext(topic)}" for i in range(1, pages + 1)]
            if data.get("menu"):            # 2.96: the first page's picture, mirrored for ar and ur
                want.append(f"01-rtl.{self.ext(topic)}")
            self.assertEqual(sorted(want), files, topic)
            self.assertEqual(pages, len(data["items"]), f"{topic}: a film a page")

    def test_each_film_is_what_the_brief_asked_for(self):
        from PIL import Image, ImageSequence
        for topic, pages in self.TOPICS.items():
            for n in range(1, pages + 1):
                path = self.FILMS / topic / "films" / f"{n:02d}.{self.ext(topic)}"
                with self.subTest(f"{topic}/{n:02d}"):
                    if self.ext(topic) == "webp":
                        self.assertLessEqual(path.stat().st_size, 3_100_000, "WebP films are under 3 MB")
                        with Image.open(path) as im:
                            self.assertEqual((1280, 580), im.size)
                            self.assertEqual(72, im.n_frames)
                            self.assertEqual(0, im.info.get("loop"), "loops for ever")
                        continue
                    self.assertLessEqual(path.stat().st_size, int(2.5 * 1024 * 1024))
                    with Image.open(path) as im:
                        # 1280x580 since 2.90: made for a screen to themselves
                        self.assertEqual((1280, 580), im.size)
                        self.assertNotIn("transparency", im.info)
                        self.assertEqual(0, im.info.get("loop"), "loops for ever")
                        frames = [f.info.get("duration", 0) for f in ImageSequence.Iterator(im)]
                    self.assertGreater(len(frames), 24, "a film, not a picture")
                    self.assertTrue(3.0 <= sum(frames) / 1000 <= 7.0, sum(frames))

    def test_the_finder_goes_by_the_pages_place_and_says_none_when_there_is_no_file(self):
        from salaah.topics import story_film
        for topic, pages in self.TOPICS.items():
            for i in range(pages):
                found = story_film(ASSETS, topic, i)
                self.assertIsNotNone(found, (topic, i))
                self.assertEqual(f"{i + 1:02d}.{self.ext(topic)}", found.name)
            self.assertIsNone(story_film(ASSETS, topic, pages), "one past the last")
            self.assertIsNone(story_film(ASSETS, topic, -1))
        self.assertIsNone(story_film(ASSETS, "names", 0), "the names have no films")



class TheUmrahAndHajjOf292Test(unittest.TestCase):
    """2.92. Harry, 14 December 2026: two more Knowledge topics for children and new Muslims,
    Umrah (10 pages) and Hajj (13), each with a film a page, a tile in the Knowledge menu and a
    label under the tile in every language.

    What is held down: the tiles are drawn into every film and theme and MOVE; each label is on
    the same line as its neighbours' (the labels are pictures drawn by another hand and put in
    place here, so a slip of a few pixels is the failure to expect); the colour theme's white
    words carry them; and the text has the shape the brief promised, with the Talbiyah, and only
    the Talbiyah, in Arabic."""

    KNOW = ASSETS / "knowledge-menu"
    NEW = ("umrah", "hajj", "friday")   # the tiles (Friday 2.94; the prophets left for their own menu at 3.06)
    TEXT = ("umrah", "hajj")                  # the two topics whose text this class checks

    @classmethod
    def meta(cls):
        return json.loads((cls.KNOW / "menu.json").read_text(encoding="utf-8"))

    @staticmethod
    def rows_of_ink(frame, box):
        import numpy as np
        x0, y0, x1, y1 = box
        # from 210: the Friday mosque's ground line runs down to 206, which is art and not a label
        band = np.array(frame.convert("L"))[y0 + 210:y1 - 14, x0 + 20:x1 - 20]
        rows = np.where((band < 128).sum(axis=1) > 0)[0]
        return int(rows.min()), int(rows.max())

    def test_the_two_tiles_took_the_next_two_empty_boxes(self):
        meta = self.meta()
        self.assertEqual(["names", "umrah", "hajj", "friday", "angels", "eidfitr", "eidadha", "explorer", "umrahexplorer"], list(meta["tiles"])[6:15])
        names, umrah, hajj, friday = (meta["tiles"][n] for n in ("names", "umrah", "hajj", "friday"))
        self.assertEqual(umrah[1], names[1], "level with 99 Names")
        self.assertEqual(hajj[1], names[1])
        self.assertEqual(friday[1], names[1], "level with 99 Names: the second row has room for six")
        self.assertEqual([304, 294], [umrah[2] - umrah[0], umrah[3] - umrah[1]])
        for n in self.NEW:
            from PIL import Image
            with Image.open(self.KNOW / f"{n}.png") as still:
                self.assertEqual((304, 294), still.size)

    def test_each_label_sits_on_the_line_of_its_neighbours_in_every_language(self):
        from PIL import Image
        meta = self.meta()
        for lang, film in sorted(meta["films"].items()):
            with Image.open(self.KNOW / film) as f:
                f.seek(10)
                frame = f.convert("RGB")
            mids = [sum(self.rows_of_ink(frame, meta["tiles"][n])) / 2 for n in ("pillars", "iman", "fasting", "names")]
            wide = (sum(mids) / len(mids),) * 2        # 3.06: the neighbours' own line, now that Seerah's tile is gone
            for n in self.NEW:
                with self.subTest(f"{lang}/{n}"):
                    top, bottom = self.rows_of_ink(frame, meta["tiles"][n])
                    middle, theirs = (top + bottom) / 2, (wide[0] + wide[1]) / 2
                    self.assertLess(abs(middle - theirs), 14, f"{film}: {n}'s label is not level")

    def test_the_pictures_move_in_every_film(self):
        import numpy as np
        from PIL import Image
        meta = self.meta()
        for film in sorted(meta["films"].values()) + ["menu-colour.gif"]:
            with Image.open(self.KNOW / film) as f:
                shots = []
                # frames 0, 1, 2 and not 0, 12, 24: Umrah's twelve dots are 30 degrees apart and
                # a quarter of the lap is exactly three of them, so 12 frames on it looks the same
                for k in (0, 1, 2):
                    f.seek(k)
                    shots.append(np.array(f.convert("L"), dtype=int))
            for n in self.NEW:
                x0, y0, x1, y1 = meta["tiles"][n]
                art = [s[y0 + 14:y0 + 214, x0 + 12:x1 - 12] for s in shots]
                with self.subTest(f"{film}/{n}"):
                    self.assertGreater(int((abs(art[0] - art[1]) > 40).sum()), 20, "stands still")
                    self.assertGreater(int((abs(art[1] - art[2]) > 40).sum()), 20, "stands still")

    def test_the_border_of_each_slot_survived(self):
        """The picture is laid on with darker/lighter, not pasted: its ground must not rub out
        the rounded border at the corners."""
        import numpy as np
        from PIL import Image
        meta = self.meta()
        with Image.open(self.KNOW / "menu.gif") as f:
            f.seek(0)
            frame = np.array(f.convert("L"))
        for n in self.NEW:
            x0, y0, x1, y1 = meta["tiles"][n]
            self.assertGreater(int((frame[y0:y0 + 14, x0 + 40:x1 - 40] < 100).sum()), 100, "top edge")
            self.assertGreater(int((frame[y0 + 40:y1 - 40, x0:x0 + 14] < 100).sum()), 100, "left edge")
            self.assertGreater(int((frame[y0 + 40:y1 - 40, x1 - 14:x1] < 100).sum()), 100, "right edge")

    def test_the_colour_themes_white_words_carry_both_labels_and_nothing_beyond(self):
        import numpy as np
        from PIL import Image
        meta = self.meta()
        for lang in meta["films"]:
            with Image.open(self.KNOW / "words" / f"{lang}.png") as w:
                alpha = np.array(w.convert("RGBA"))[..., 3]
            for n in self.NEW:
                x0, y0, x1, y1 = meta["tiles"][n]
                with self.subTest(f"{lang}/{n}"):
                    self.assertGreater(int((alpha[y0 + 216:y0 + 280, x0 + 16:x1 - 16] > 0).sum()), 150)
                    self.assertEqual(0, int((alpha[y0:y0 + 200, x0:x1] > 0).sum()), "words over the art")
            x0, y0, x1, y1 = meta["tiles"]["spare16"]
            self.assertEqual(0, int((alpha[y0:y1, x0:x1] > 0).sum()), "ink in an empty box")

    def test_the_text_has_the_shape_the_brief_promised(self):
        from salaah.topics import said
        for name, pages in (("umrah", 10), ("hajj", 13)):
            data = json.loads((ASSETS / "content" / "topics" / f"{name}.json").read_text(encoding="utf-8"))
            self.assertEqual(pages, len(data["items"]), name)
            self.assertNotIn("ar", data["title"], "no new strings for the Arabic pack")
            for i, item in enumerate(data["items"]):
                for key in ("head", "body"):
                    for lang in ("en", "fr", "es", "pt", "ru", "ur", "hi", "bn", "zh"):
                        self.assertTrue(item[key].get(lang), f"{name}[{i}].{key}.{lang}")
                    self.assertNotIn("ar", item[key])
                self.assertNotIn("ﷺ", json.dumps(item, ensure_ascii=False),
                                 "the ligature is spelled out, as the other topics do")
                self.assertEqual(i == 2 and name == "umrah", "arabic" in item, f"{name}[{i}]")
        umrah = json.loads((ASSETS / "content" / "topics" / "umrah.json").read_text(encoding="utf-8"))
        talbiyah = umrah["items"][2]
        self.assertIn("لَبَّيْكَ", talbiyah["arabic"])
        self.assertTrue(talbiyah["said"].startswith("Labbayk"))
        self.assertEqual("Here I am", said(talbiyah["body"], "en").split(": ")[1][:9])

    def test_nothing_in_the_text_pictures_the_prophets_or_a_person(self):
        """The same rule as the films: the Prophet is named in words, never drawn, and the pages
        say nothing of a sacrifice beyond the animal and the sharing."""
        for name in self.TEXT:
            data = json.loads((ASSETS / "content" / "topics" / f"{name}.json").read_text(encoding="utf-8"))
            for i, item in enumerate(data["items"]):
                body = item["body"]["en"]
                for word in ("blood", "knife", "slaughter", "kill"):
                    self.assertNotIn(word, body.lower(), f"{name}[{i}]")


class TheFridayOf294Test(unittest.TestCase):
    """2.94. Harry, 14 December 2026: Friday (Jumu'ah) as the next Knowledge topic, ten pages with
    a film each, the third of the new topics after Umrah and Hajj. The tile, its label in every
    language and the colour words are held down with Umrah's and Hajj's (TheUmrahAndHajjOf292Test);
    this holds the text: ten pages, nine languages, a reference on every page but the last, and
    no Arabic and no new strings for the Arabic pack."""

    def data(self):
        return json.loads((ASSETS / "content" / "topics" / "friday.json").read_text(encoding="utf-8"))

    def test_ten_pages_in_nine_languages_and_no_arabic_pack_strings(self):
        data = self.data()
        self.assertEqual(10, len(data["items"]))
        self.assertEqual("friday", data["topic"])
        self.assertEqual("hanafi", data["school"])
        self.assertNotIn("ar", data["title"])
        self.assertEqual("Friday", data["title"]["en"])
        for i, item in enumerate(data["items"]):
            for key in ("head", "body"):
                for lang in ("en", "fr", "es", "pt", "ru", "ur", "hi", "bn", "zh"):
                    self.assertTrue(item[key].get(lang), f"[{i}].{key}.{lang}")
                self.assertNotIn("ar", item[key])
            self.assertNotIn("ﷺ", json.dumps(item, ensure_ascii=False))
            self.assertNotIn("arabic", item, "no page has Arabic of its own")

    def test_every_page_but_the_last_names_where_it_comes_from(self):
        items = self.data()["items"]
        for i, item in enumerate(items[:-1]):
            self.assertTrue(item.get("ref"), f"page {i + 1} has no reference")
        self.assertFalse(items[-1].get("ref"), "the last page is a summary, not a saying")
        self.assertEqual("Qur'an 62:9", items[3]["ref"])
        self.assertEqual("Sahih Muslim 854", items[0]["ref"])

    def test_the_pages_are_in_the_order_the_films_were_drawn(self):
        """Page 1 is what Friday is and page 10 the steps in order; the films are numbered to
        match, so a page moved in the text would sit beside the wrong picture."""
        heads = [item["head"]["en"] for item in self.data()["items"]]
        self.assertEqual("What Friday is", heads[0])
        self.assertEqual("Ghusl, the full wash", heads[1])
        self.assertEqual("Surah al-Kahf", heads[5])
        self.assertEqual("The Friday prayer", heads[7])
        self.assertEqual("The steps in order", heads[9])


class TheWuduTopicOf295Test(unittest.TestCase):
    """2.95. Harry, 14 December 2026: the wu'du section is replaced by a Knowledge topic of eight
    pages, one a film, on the same layout and in the same colours as the others. What the old
    section's tests held down is held down here: the counts a translation can get wrong without
    reading wrong (three washings, once for the head and the ears, right before left), the page
    for the intention and the name, and the head and the ears as two pages."""

    LANGS = ("en", "fr", "es", "pt", "ru", "ur", "hi", "bn", "zh", "ar")
    # Read off the shipped text, as the old table was (see git history, WuduContentTest). "три раза"
    # and "трижды" and not a bare "три": Russian "протрите" (wipe) contains "три".
    WORDS = {
        "three": {"en": ["three"], "fr": ["trois"], "es": ["tres"], "ur": ["تین"],
                  "hi": ["तीन"], "zh": ["三"], "ar": ["ثلاث"],
                  "ru": ["три раза", "трижды"], "pt": ["três"], "bn": ["তিন"]},
        "once": {"en": ["once"], "fr": ["une seule", "une fois"],
                 "es": ["una sola", "una vez"], "ur": ["ایک بار"], "hi": ["एक बार"],
                 "zh": ["一次", "只抹一次"], "ar": ["مرة واحدة"],
                 "ru": ["один раз"], "pt": ["uma vez", "uma só"], "bn": ["একবার"]},
        "right": {"en": ["right"], "fr": ["droit"], "es": ["derech"],
                  "ur": ["دائیں", "دایاں"], "hi": ["दाएँ", "दायाँ"], "zh": ["右"],
                  "ar": ["يمن"],
                  "ru": ["прав"], "pt": ["direit"], "bn": ["ডান"]},
        "left": {"en": ["left"], "fr": ["gauche"], "es": ["izquierd"],
                 "ur": ["بائیں", "بایاں"], "hi": ["बाएँ", "बायाँ"], "zh": ["左"],
                 "ar": ["يسر"],
                 "ru": ["лев"], "pt": ["esquerd"], "bn": ["বাঁ", "বাম"]},
    }
    KEYS = ("hands", "mouth", "nose", "face", "arms", "head", "ears", "feet")

    @classmethod
    def setUpClass(cls):
        cls.data = json.loads((ASSETS / "content" / "topics" / "wudu.json").read_text(encoding="utf-8"))
        cls.items = cls.data["items"][1:]        # 2.98: the first page is the introduction to the menu

    @staticmethod
    def has(said, words):
        low = said.lower()
        return any(w.lower() in low for w in words)

    def test_eight_pages_in_order_each_with_its_film_and_the_head_and_ears_apart(self):
        self.assertEqual(8, len(self.items))
        heads = [i["head"]["en"] for i in self.items]
        self.assertEqual(["Wash Hands", "Rinse Mouth", "Rinse Nose", "Wash Face", "Wash Arms",
                          "Wipe Head", "Wipe Ears", "Wash Feet"], heads)
        for n in range(2, 10):          # 2.98: the menu is film 1, so the steps are 2 to 9
            film = ASSETS / "content" / "topics" / "wudu" / "films" / f"{n:02d}.webp"
            self.assertTrue(film.is_file(), film.name)
            self.assertGreater(film.stat().st_size, 100_000)
        self.assertFalse((ASSETS / "content" / "topics" / "wudu" / "films" / "10.webp").exists())

    def test_every_page_is_written_in_all_ten_languages_and_the_old_section_is_gone(self):
        for i, item in enumerate(self.items):
            for key in ("head", "body"):
                for lang in self.LANGS:
                    self.assertTrue(item[key].get(lang, "").strip(), f"[{i}].{key}.{lang}")
        self.assertFalse((ASSETS / "wudu").exists(), "the old step drawings are still shipped")
        self.assertFalse((ASSETS / "content" / "wudu").exists())

    def test_the_first_page_has_the_intention_and_the_name(self):
        first = self.items[0]["body"]["en"].lower()
        self.assertIn("intention", first)
        self.assertIn("bismillah", first)

    def test_the_head_and_the_ears_are_wiped_once_and_the_rest_washed_three_times(self):
        for key, item in zip(self.KEYS, self.items):
            said = item["body"]["en"].lower()
            if key in ("head", "ears"):
                self.assertIn("once", said, key)
            else:
                self.assertIn("three", said, key)

    def test_the_counts_survived_being_translated(self):
        for key, item in zip(self.KEYS, self.items):
            english = item["body"]["en"]
            for what, table in self.WORDS.items():
                wanted = self.has(english, table["en"])
                for lang in self.LANGS:
                    with self.subTest(f"{key}.{lang}.{what}"):
                        self.assertEqual(wanted, self.has(item["body"][lang], table[lang]),
                                         f"{key}/{lang}: {item['body'][lang][:70]!r}")

    def test_it_is_the_topic_the_other_topics_are(self):
        self.assertEqual("wudu", self.data["topic"])
        self.assertEqual("hanafi", self.data["school"])
        self.assertEqual(1, self.data["per_page"])
        self.assertEqual("Wu'du", self.data["title"]["en"])

    def test_the_eight_films_are_small_enough_to_put_on_a_mat(self):
        films = sorted((ASSETS / "content" / "topics" / "wudu" / "films").glob("*.webp"))
        self.assertEqual(10, len(films), "the menu and its mirror, and the eight steps")
        self.assertLess(sum(f.stat().st_size for f in films), 29_500_000)


class TheWuduMenuOf298Test(unittest.TestCase):
    """2.98. Harry, 15 December 2026: a main menu page before the wu'du steps, an animated picture
    of the eight steps to touch, as the pillars have."""

    TOPIC = ASSETS / "content" / "topics"
    STEPS = ["wash-hands", "rinse-mouth", "rinse-nose", "wash-face", "wash-arms", "wipe-head", "wipe-ears", "wash-feet"]
    LANGS = ("en", "ar", "ur", "es", "fr", "pt", "ru", "hi", "bn", "zh")

    def taps(self):
        return json.loads((self.TOPIC / "wudu" / "menu" / "taps.json").read_text(encoding="utf-8"))

    def test_the_topic_opens_on_the_menu_and_an_introduction_comes_first(self):
        data = json.loads((self.TOPIC / "wudu.json").read_text(encoding="utf-8"))
        self.assertTrue(data["menu"])
        self.assertEqual(9, len(data["items"]))
        intro = data["items"][0]
        self.assertTrue(intro.get("wide"))
        for lang in self.LANGS:
            if lang == "ar":        # the Arabic pack gets no new words: English stands in
                self.assertNotIn(lang, intro["body"])
                continue
            self.assertTrue(intro["head"].get(lang, "").strip() and intro["body"].get(lang, "").strip(), lang)
        self.assertEqual("Wash Hands", data["items"][1]["head"]["en"], "the steps moved")
        self.assertEqual("Wash Feet", data["items"][8]["head"]["en"])

    def test_the_menu_and_its_mirror_are_1280_by_580_and_move(self):
        from PIL import Image
        for name in ("01.webp", "01-rtl.webp"):
            im = Image.open(self.TOPIC / "wudu" / "films" / name)
            self.assertEqual((1280, 580), im.size, name)
            self.assertGreater(im.n_frames, 30, name)

    def test_there_is_a_tap_for_each_step_in_order_inside_the_picture_and_mirrored_for_arabic(self):
        d = self.taps()
        self.assertEqual(self.STEPS, d["order"])
        self.assertEqual([1280, 580], d["canvas"])
        for side in ("ltr", "rtl"):
            self.assertEqual(set(self.STEPS), set(d[side]), side)
            for key, spot in d[side].items():
                x, y, w, h = spot["tap"]
                self.assertTrue(0 <= x and x + w <= 1280 and 0 <= y and y + h <= 580, (side, key))
        for key in self.STEPS:
            x, y, w, h = d["ltr"][key]["tap"]
            first = next(k for k in self.STEPS if d["ltr"][k]["tap"][1] == y)
            row = [k for k in self.STEPS if d["ltr"][k]["tap"][1] == y]
            mirrored = d["rtl"][key]["tap"]
            self.assertEqual(y, mirrored[1], key)
            here = row.index(key)
            twin = d["ltr"][row[len(row) - 1 - here]]["tap"]
            self.assertEqual(twin, mirrored, f"{key}: the Arabic menu is not the English one turned round")

    def test_every_step_has_its_name_in_every_language(self):
        d = self.taps()
        for key in self.STEPS:
            for lang in self.LANGS:
                path = self.TOPIC / "wudu" / "menu" / "labels" / f"{key}.{lang}.png"
                self.assertTrue(path.is_file(), path.name)
        from PIL import Image
        self.assertEqual((262, 56), Image.open(self.TOPIC / "wudu" / "menu" / "labels" / "wash-hands.en.png").size)
        self.assertEqual(80, len(list((self.TOPIC / "wudu" / "menu" / "labels").glob("*.png"))))


class ThePictureTopicsOf296Test(unittest.TestCase):
    """2.96. Harry, 14 December 2026: the five pillars and the six articles of faith are replaced by
    the artwork he supplied, an animated picture to touch and a film for each pillar or article."""

    TOPICS = ASSETS / "content" / "topics"
    KEYS = {"pillars": ["shahada", "salah", "zakat", "sawm", "hajj"],
            "iman": ["allah", "angels", "books", "prophets", "last_day", "qadar"]}
    LANGS = ("en", "ar", "ur", "es", "fr", "pt", "ru", "hi", "bn", "zh")

    def topic(self, name):
        return json.loads((self.TOPICS / f"{name}.json").read_text(encoding="utf-8"))

    def taps(self, name):
        return json.loads((self.TOPICS / name / "menu" / "taps.json").read_text(encoding="utf-8"))

    def test_the_old_board_and_the_old_stills_are_gone(self):
        for name in self.KEYS:
            data = self.topic(name)
            for gone in ("layout", "columns", "images", "picture"):
                self.assertNotIn(gone, data, f"{name} still says {gone}")
            self.assertTrue(data["menu"])
        for theme in ("light", "dark", "colour"):
            self.assertFalse((self.TOPICS / "iman" / theme).exists(), theme)
        import salaah.topics as topics
        self.assertFalse(hasattr(topics, "PillarsBoard"))

    def test_the_first_page_is_the_introduction_and_a_page_follows_for_each_name(self):
        for name, keys in self.KEYS.items():
            items = self.topic(name)["items"]
            self.assertEqual(len(keys) + 1, len(items), name)
            self.assertTrue(items[0].get("wide"), "the introduction is a page of its own")
            self.assertIn(self.topic(name)["items"][0]["ref"][:6], ("Sahih ",))
            self.assertEqual(keys, self.taps(name)["order"], "the taps go in the order of the pages")

    def test_the_pillars_pages_are_the_old_sentences_with_one_more_in_nine_languages(self):
        import sys
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
        import pillars_text as T
        items = self.topic("pillars")["items"][1:]
        for item, key in zip(items, self.KEYS["pillars"]):
            for lang in T.LANGS:
                with self.subTest(f"{key}.{lang}"):
                    self.assertTrue(item["body"][lang].endswith(T.EXTRA[key][lang]))
                    self.assertTrue(item["head"][lang].strip())
            self.assertNotIn("ar", item["body"], "the Arabic pack gets no new text")
        self.assertEqual("Shahada — Faith", items[0]["head"]["en"])
        self.assertIn("لَا إِلَٰهَ", items[0]["arabic"])
        self.assertIn("Muhammadur Rasulullah", items[0]["said"])
        self.assertEqual("Zakat — Charity", items[2]["head"]["en"], "the artwork's label says Charity")
        self.assertIn("2.5%", items[2]["body"]["en"])
        self.assertIn("Fajr, Dhuhr, Asr, Maghrib and Isha", items[1]["body"]["en"])

    def test_the_tap_areas_stand_on_the_picture_and_the_right_to_left_one_is_a_mirror(self):
        for name, keys in self.KEYS.items():
            data = self.taps(name)
            wide, high = data["canvas"]
            for side in ("ltr", "rtl"):
                spots = [data[side][k] for k in keys]
                for k, spot in zip(keys, spots):
                    x, y, w, h = spot["tap"]
                    self.assertTrue(0 <= x and x + w <= wide and 0 <= y and y + h <= high, (name, side, k))
            for k in keys:                  # every tap has its mirror image, to a few pixels
                x, _, w, _ = data["ltr"][k]["tap"]
                self.assertLessEqual(abs(data["rtl"][k]["tap"][0] - (wide - x - w)), 12, (name, k))
            if name == "pillars":
                ltr = [data["ltr"][k]["tap"][0] for k in keys]
                rtl = [data["rtl"][k]["tap"][0] for k in keys]
                self.assertEqual(ltr, sorted(ltr))
                self.assertEqual(rtl, sorted(rtl, reverse=True), "Shahada is on the right in Arabic and Urdu")

    def test_every_name_has_a_label_in_every_language(self):
        from PIL import Image
        for name, keys in self.KEYS.items():
            data = self.taps(name)
            for k in keys:
                for lang in self.LANGS:
                    path = self.TOPICS / name / "menu" / "labels" / f"{k}.{lang}.png"
                    with self.subTest(f"{name}.{k}.{lang}"):
                        self.assertTrue(path.is_file())
                        with Image.open(path) as im:
                            self.assertEqual(tuple(data["label_size"]), im.size)

    def test_the_picture_for_arabic_and_urdu_is_the_mirrored_one(self):
        from salaah.topics import menu_film
        for name in self.KEYS:
            for lang in ("en", "fr", "zh"):
                self.assertEqual("01.webp", menu_film(ASSETS, name, lang).name)
            for lang in ("ar", "ur"):
                self.assertEqual("01-rtl.webp", menu_film(ASSETS, name, lang).name)



class ThePropheIsaOf301Test(unittest.TestCase):
    """3.01. Harry, 16 December 2026: Prophet Isa (peace be upon him) in the Knowledge menu, with twelve
    pictures of his own (isa-gifs.zip). What is held down is the brief that came with them: twelve pages in
    the order of the pictures, each resting on the verses it names, nothing that pictures a person or says
    what the Qur'an does not, no Arabic strings, and the tile on the sheet with its label in every
    language."""

    TOPIC = ASSETS / "content" / "topics" / "isa.json"
    LANGS = ("en", "fr", "es", "pt", "ru", "ur", "hi", "bn", "zh")

    @classmethod
    def data(cls):
        return json.loads(cls.TOPIC.read_text(encoding="utf-8"))

    def test_twelve_pages_in_the_order_of_the_pictures_each_with_its_sources(self):
        data = self.data()
        self.assertEqual("isa", data["topic"])
        self.assertEqual(12, len(data["items"]))
        refs = [i["ref"] for i in data["items"]]
        self.assertIn("Al Imran 3:35-37", refs[0])
        self.assertIn("Maryam 19:22-26", refs[2])
        self.assertIn("Al Ma'idah 5:110", refs[4])
        self.assertIn("Al Ma'idah 5:112-115", refs[6])
        self.assertIn("An-Nisa 4:157-158", refs[9])
        self.assertEqual("Sahih al-Bukhari 3448; Sahih Muslim 2937; Az-Zukhruf 43:61", refs[10])
        self.assertIn("Maryam 19:36", refs[11])

    def test_every_language_is_on_every_page_and_the_arabic_pack_gets_nothing(self):
        data = self.data()
        self.assertEqual(set(self.LANGS), set(data["title"]))
        self.assertEqual(set(self.LANGS), set(data["note"]))
        for i, item in enumerate(data["items"]):
            for key in ("head", "body"):
                self.assertEqual(set(self.LANGS), set(item[key]), f"[{i}].{key}")
                for lang, said in item[key].items():
                    self.assertTrue(said.strip(), f"[{i}].{key}.{lang}")
        self.assertNotIn('"ar"', json.dumps(data, ensure_ascii=False))
        self.assertNotIn("ﷺ", self.TOPIC.read_text(encoding="utf-8"))

    def test_peace_be_upon_him_follows_every_prophet_in_English_and_Isa_is_introduced_in_full(self):
        data = self.data()
        for i, item in enumerate(data["items"]):
            body = item["body"]["en"]
            for m in re.finditer(r"Isa|Zakariyya|Muhammad", body):
                after = body[m.end():]
                if after.startswith(" son of Maryam"):
                    continue          # his name as the verse gives it, in the glad tidings
                self.assertTrue(re.match(r"(?: \(Jesus\))?(?:, | \()peace be upon him", after),
                                f"[{i}] {m.group()} -> {after[:40]!r}")
        self.assertIn("Isa (Jesus), peace be upon him", data["items"][0]["body"]["en"])

    def test_nothing_pictures_a_person_a_cross_or_what_the_quran_leaves_unsaid(self):
        items = self.data()["items"]
        english = " ".join(i["body"]["en"] + " " + i["head"]["en"] for i in items).lower()
        for word in ("cross", "church", "halo", "twelve", "bread", "bake", "years old", "age of"):
            self.assertIsNone(re.search(rf"\b{word}\b", english), word)
        every = " ".join(i["body"][l] for i in items for l in self.LANGS)
        for digit in re.findall(r"\d+", every):
            self.fail(f"a number on a page the Qur'an gives none for: {digit}")
        # He was not killed and not crucified: the page says it as the verse does
        ten = self.data()["items"][9]["body"]["en"]
        self.assertIn("did not kill", ten)
        self.assertIn("did not crucify", ten)
        self.assertIn("raised him up to Himself", ten)
        # and the return is a hadith: the minaret and the sign of the Hour, nothing more
        self.assertIn("white minaret", self.data()["items"][10]["body"]["en"])

    def test_the_films_are_the_twelve_that_were_sent(self):
        from PIL import Image
        folder = ASSETS / "content" / "topics" / "isa" / "films"
        self.assertEqual([f"{i:02d}.webp" for i in range(1, 13)], sorted(p.name for p in folder.iterdir()))
        for p in sorted(folder.iterdir()):      # 3.05: full-colour WebP, the GIFs went
            self.assertLessEqual(p.stat().st_size, 3_100_000, p.name)
            with Image.open(p) as film:
                self.assertEqual((1280, 580), film.size, p.name)
                self.assertEqual(72, film.n_frames, p.name)
                self.assertEqual(0, film.info.get("loop"), p.name)

    def test_the_tile_is_on_the_sheet_with_its_picture_and_its_label_in_every_language(self):
        """3.06: the prophets are not tiles of the Knowledge menu any more; their five boxes are empty again."""
        meta = json.loads((ASSETS / "knowledge-menu" / "menu.json").read_text(encoding="utf-8"))
        self.assertNotIn("isa", meta["tiles"])
        self.assertEqual("angels", list(meta["tiles"])[10])   # 3.23 took the first of them
        self.assertFalse((ASSETS / "knowledge-menu" / "isa.png").exists())
        self.assertEqual(set(self.LANGS) | {"ar"}, set(meta["films"]))

    def test_the_sleep_warning_has_its_words_in_every_pack_but_the_arabic(self):
        for lang in self.LANGS:
            pack = json.loads((ASSETS / "content" / "packs" / lang / "pack.json").read_text(encoding="utf-8"))
            self.assertTrue(pack["ui"].get("sleep.title", "").strip(), lang)
        arabic = json.loads((ASSETS / "content" / "packs" / "ar" / "pack.json").read_text(encoding="utf-8"))
        self.assertNotIn("sleep.title", arabic["ui"], "the Arabic pack gets no new strings")


class ThePropheNuhAndMusaOf302Test(unittest.TestCase):
    """3.02. Harry, 16 December 2026: Prophet Nuh (twelve pages) and Prophet Musa (fifteen) in the Knowledge
    menu, with the pictures he sent (nuh-gifs.zip, musa-gifs.zip). What is held down is the brief that came
    with them: the pages in the order of the pictures, each resting on the verses it names, no Arabic strings,
    peace be upon him after every prophet, nothing the briefs forbid, and the tiles on the sheet."""

    LANGS = ("en", "fr", "es", "pt", "ru", "ur", "hi", "bn", "zh")
    PAGES = {"nuh": 12, "musa": 15}
    BANNED = {"nuh": ("dove", "olive", "rainbow", "cross", "church", "halo", "forty", "fifty", "hundred", "thousand",
                      "cubits", "feet", "metres", "meters", "mount ararat", "ararat"),
              "musa": ("calf", "idol", "idols", "statue", "snake", "serpent", "cross", "plague", "plagues",
                       "years old", "age of", "khidr", "khadir", "al-khidr")}

    @classmethod
    def data(cls, name):
        return json.loads((ASSETS / "content" / "topics" / f"{name}.json").read_text(encoding="utf-8"))

    def test_the_pages_are_in_the_order_of_the_pictures_each_with_its_sources(self):
        nuh, musa = self.data("nuh")["items"], self.data("musa")["items"]
        self.assertEqual(12, len(nuh))
        self.assertEqual(15, len(musa))
        self.assertIn("Nuh 71:5-9", nuh[0]["ref"])
        self.assertIn("Al-Ankabut 29:14", nuh[0]["ref"])
        self.assertIn("Hud 11:40", nuh[4]["ref"])
        self.assertIn("Al-Qamar 54:11-12", nuh[6]["ref"])
        self.assertIn("Hud 11:48", nuh[10]["ref"])
        self.assertIn("Al-Isra 17:3", nuh[11]["ref"])
        self.assertIn("Al-Qasas 28:7", musa[0]["ref"])
        self.assertIn("Al-Qasas 28:20-28", musa[2]["ref"])
        self.assertIn("Ta-Ha 20:9-16", musa[3]["ref"])
        self.assertIn("Ash-Shu'ara 26:60-67", musa[8]["ref"])
        self.assertIn("Al-A'raf 7:142-145", musa[10]["ref"])
        self.assertIn("2:60", musa[12]["ref"])
        self.assertIn("Al-Kahf 18:60-82", musa[13]["ref"])
        self.assertIn("Sahih al-Bukhari 349", musa[14]["ref"])

    def test_every_language_is_on_every_page_and_the_arabic_pack_gets_nothing(self):
        for name, pages in self.PAGES.items():
            data = self.data(name)
            self.assertEqual(name, data["topic"])
            self.assertEqual(set(self.LANGS), set(data["title"]))
            self.assertEqual(set(self.LANGS), set(data["note"]))
            for i, item in enumerate(data["items"]):
                for key in ("head", "body"):
                    self.assertEqual(set(self.LANGS), set(item[key]), f"{name}[{i}].{key}")
                    for lang, said in item[key].items():
                        self.assertTrue(said.strip(), f"{name}[{i}].{key}.{lang}")
            text = (ASSETS / "content" / "topics" / f"{name}.json").read_text(encoding="utf-8")
            self.assertNotIn('"ar"', text)
            self.assertNotIn("ﷺ", text)

    def test_peace_be_upon_him_follows_every_prophet_and_each_is_introduced_in_full(self):
        for name, who, full in (("nuh", r"Nuh", "Nuh (Noah), peace be upon him"),
                                ("musa", r"Musa|Harun|Muhammad", "Musa (Moses), peace be upon him")):
            data = self.data(name)
            for i, item in enumerate(data["items"]):
                body = item["body"]["en"]
                seen = set()          # the blessing goes after a name where the page first uses it
                for m in re.finditer(who, body):
                    before, after = body[:m.start()], body[m.end():]
                    if m.group() in seen:
                        continue
                    if before.endswith("Lord of ") or before.endswith("Musa and ") and "Lord of" in before[-20:]:
                        continue          # "the Lord of Musa and Harun": the sorcerers' words, not a mention
                    if after.startswith("'s ") and not after.startswith("'s staff"):
                        continue          # "Musa's people" and the like
                    seen.add(m.group())
                    ok = re.match(r"(?: \((?:Noah|Moses)\))?, peace be upon (?:him|them)", after) \
                        or re.match(r" and Harun, peace be upon them", after)
                    self.assertTrue(ok, f"{name}[{i}] {m.group()} -> {after[:40]!r}")
            self.assertIn(full, data["items"][0]["body"]["en"])

    def test_nothing_pictures_a_person_or_says_what_the_quran_leaves_unsaid(self):
        for name, banned in self.BANNED.items():
            items = self.data(name)["items"]
            english = " ".join(i["body"]["en"] + " " + i["head"]["en"] for i in items).lower()
            for word in banned:
                self.assertIsNone(re.search(rf"\b{re.escape(word)}\b", english), f"{name}: {word}")
            every = " ".join(i["body"][l] + i["head"][l] for i in items for l in self.LANGS)
            allowed = {"950"} if name == "nuh" else set()      # Al-Ankabut 29:14, the one number the verse gives
            for digit in re.findall(r"\d+", every):
                if digit not in allowed:
                    self.fail(f"{name}: a number on a page: {digit}")

    def test_the_numbers_the_pages_may_give_are_the_ones_the_quran_and_hadith_give(self):
        nuh, musa = self.data("nuh")["items"], self.data("musa")["items"]
        self.assertIn("950 years", nuh[0]["body"]["en"])
        self.assertIn("a pair", nuh[5]["body"]["en"])
        self.assertIn("settled on al-Judi", nuh[9]["body"]["en"])
        # page 13: the picture shows four streams, the words say what the verses say
        self.assertIn("twelve springs", musa[12]["body"]["en"])
        self.assertNotIn("four", musa[12]["body"]["en"])
        # page 14: the servant is a servant of Allah and has no name here
        self.assertIn("a servant of Allah", musa[13]["body"]["en"])
        # page 5: the light is a shining hand, not fire
        self.assertNotIn("fire", musa[4]["body"]["en"].lower())
        self.assertNotIn("flame", musa[4]["body"]["en"].lower())
        # page 11: the tablets are not described; page 12: only gold
        self.assertIn("tablets", musa[10]["body"]["en"])
        self.assertIn("with gold", musa[11]["body"]["en"])

    def test_the_films_are_the_webp_files_that_were_sent(self):
        """Nuh and Musa came as GIFs at 3.02 and were swapped for full-colour WebP at 3.04 (the GIFs went)."""
        from PIL import Image
        for name, pages in self.PAGES.items():
            folder = ASSETS / "content" / "topics" / name / "films"
            self.assertEqual([f"{i:02d}.webp" for i in range(1, pages + 1)], sorted(p.name for p in folder.iterdir()))
            for p in sorted(folder.iterdir()):
                self.assertLessEqual(p.stat().st_size, 4_500_000, f"{name}/{p.name}")
                with Image.open(p) as film:
                    self.assertEqual((1280, 580), film.size, p.name)
                    self.assertEqual(72, film.n_frames, p.name)
                    self.assertEqual(0, film.info.get("loop"), p.name)

    def test_the_tiles_are_on_the_sheet_with_their_pictures_and_labels_and_they_move(self):
        """3.06: Nuh and Musa are no longer tiles of the Knowledge menu: their boxes are empty."""
        meta = json.loads((ASSETS / "knowledge-menu" / "menu.json").read_text(encoding="utf-8"))
        self.assertEqual(["angels", "eidfitr", "eidadha", "explorer"], list(meta["tiles"])[10:14])
        for name in ("nuh", "musa"):
            self.assertNotIn(name, meta["tiles"])
            self.assertFalse((ASSETS / "knowledge-menu" / f"{name}.png").exists())

    def test_the_topics_are_registered(self):
        from salaah.topics import PROPHETS, TOPICS
        self.assertTrue(set(("isa", "nuh", "musa", "adam", "yusuf", "ibrahim", "ayub", "dawud", "yunus", "seerah")) <= set(TOPICS))
        self.assertEqual(("adam", "nuh", "ibrahim", "yusuf", "ayub", "musa", "dawud", "yunus", "isa", "seerah"), PROPHETS)



class ThePropheAdamAndYusufOf303Test(unittest.TestCase):
    """3.03. Harry, 16 December 2026: Prophet Adam (fourteen pages) and Prophet Yusuf (eighteen) in the
    Knowledge menu, with the WebP films he sent (webp-films-adam-yusuf.zip). Held down is the brief that came
    with them: the pages in the order of the pictures, each on the verses it names, no Arabic strings, peace be
    upon him after every prophet, and what the brief's content notes say the words must not claim."""

    LANGS = ("en", "fr", "es", "pt", "ru", "ur", "hi", "bn", "zh")
    PAGES = {"adam": 14, "yusuf": 18}
    BANNED = {"adam": ("apple", "snake", "serpent", "eve", "hawwa", "rib", "fire", "cain", "abel", "qabil", "habil"),
              "yusuf": ("pharaoh", "zulaikha", "zulaykha", "potiphar", "seven", "twelve", "ten", "benjamin",
                        "cross", "church")}

    @classmethod
    def data(cls, name):
        return json.loads((ASSETS / "content" / "topics" / f"{name}.json").read_text(encoding="utf-8"))

    def test_the_pages_are_in_the_order_of_the_pictures_each_with_its_sources(self):
        adam, yusuf = self.data("adam")["items"], self.data("yusuf")["items"]
        self.assertEqual(14, len(adam))
        self.assertEqual(18, len(yusuf))
        for i, ref in ((0, "Al-Baqarah 2:30"), (1, "Abu Dawud 4693"), (2, "Sahih Muslim 854"), (4, "Al-A'raf 7:11-12"),
                       (6, "Al-A'raf 7:19-22"), (9, "Al-Baqarah 2:37"), (12, "Al-Ma'idah 5:27"), (13, "Al-Ma'idah 5:30-31")):
            self.assertIn(ref, adam[i]["ref"])
        for i, ref in ((0, "Yusuf 12:4-6"), (0, "Sahih al-Bukhari 3374"), (2, "Yusuf 12:15"), (7, "Sahih al-Bukhari 3372"),
                       (7, "Sahih Muslim 151"), (9, "Yusuf 12:43-44"), (13, "Yusuf 12:70-76"), (17, "Yusuf 12:101")):
            self.assertIn(ref, yusuf[i]["ref"])

    def test_every_language_is_on_every_page_and_the_arabic_pack_gets_nothing(self):
        for name in self.PAGES:
            data = self.data(name)
            self.assertEqual(name, data["topic"])
            self.assertEqual(set(self.LANGS), set(data["title"]))
            self.assertEqual(set(self.LANGS), set(data["note"]))
            for i, item in enumerate(data["items"]):
                for key in ("head", "body"):
                    self.assertEqual(set(self.LANGS), set(item[key]), f"{name}[{i}].{key}")
                    for lang, said in item[key].items():
                        self.assertTrue(said.strip(), f"{name}[{i}].{key}.{lang}")
            text = (ASSETS / "content" / "topics" / f"{name}.json").read_text(encoding="utf-8")
            self.assertNotIn('"ar"', text)
            self.assertNotIn("ﷺ", text)

    def test_peace_be_upon_him_follows_a_prophet_where_a_page_first_names_him(self):
        for name, who in (("adam", r"Adam"), ("yusuf", r"Yusuf|Yaqub")):
            for i, item in enumerate(self.data(name)["items"]):
                body, seen = item["body"]["en"], set()
                for m in re.finditer(who, body):
                    if m.group() in seen:
                        continue
                    after = body[m.end():]
                    if after.startswith("'s ") or after.startswith(" and his"):
                        continue          # "Yusuf's shirt", "Yusuf and his brother": not a mention of the man himself
                    if name == "yusuf" and m.group() == "Yusuf" and i == 14:
                        continue          # page 15 is Yaqub's own speech: Yaqub is the prophet it names
                    if re.match(r"(?: \(Joseph\))?, peace be upon him", after):
                        seen.add(m.group())
                        continue
                    self.fail(f"{name}[{i}] {m.group()} -> {after[:40]!r}")
        self.assertIn("Yusuf (Joseph), peace be upon him", self.data("yusuf")["items"][0]["body"]["en"])

    def test_nothing_says_what_the_briefs_content_notes_rule_out(self):
        for name, banned in self.BANNED.items():
            items = self.data(name)["items"]
            english = " ".join(i["body"]["en"] + " " + i["head"]["en"] for i in items).lower()
            for word in banned:
                self.assertIsNone(re.search(rf"\b{re.escape(word)}\b", english), f"{name}: {word}")
            for i, item in enumerate(items):
                for lang in self.LANGS:
                    for digit in re.findall(r"\d+", item["body"][lang] + item["head"][lang]):
                        self.fail(f"{name}[{i}].{lang}: a number on a page: {digit}")
        yusuf = self.data("yusuf")["items"]
        self.assertIn("eleven stars", yusuf[0]["body"]["en"])             # the verse's own number, page 1
        self.assertNotIn("eleven", yusuf[16]["body"]["en"])              # page 17: the window's stars are not counted
        for i in (9, 16):                                                # pages 10 and 17: no claim about the picture
            self.assertNotRegex(yusuf[i]["body"]["en"].lower(), r"picture|shows|pictured")
        self.assertIn("the king's measuring cup", yusuf[13]["body"]["en"])
        for word in ("grain", "coins", "gold"):                         # page 14: what is in the cup is not said
            self.assertNotIn(word, yusuf[13]["body"]["en"].lower())
        adam = self.data("adam")["items"]
        self.assertIn("this tree", adam[6]["body"]["en"])              # page 7: no fruit, no name
        self.assertNotIn("fruit", adam[6]["body"]["en"].lower())
        self.assertNotRegex(adam[12]["body"]["en"].lower(), r"fire|smoke|light")   # page 13: how it was accepted

    def test_the_films_are_the_webp_files_that_were_sent(self):
        from PIL import Image
        for name, pages in self.PAGES.items():
            folder = ASSETS / "content" / "topics" / name / "films"
            self.assertEqual([f"{i:02d}.webp" for i in range(1, pages + 1)], sorted(p.name for p in folder.iterdir()))
            for p in sorted(folder.iterdir()):
                self.assertLessEqual(p.stat().st_size, 4_500_000, f"{name}/{p.name}")
                with Image.open(p) as film:
                    self.assertEqual((1280, 580), film.size, p.name)
                    self.assertGreaterEqual(film.n_frames, 54, p.name)
                    self.assertEqual(0, film.info.get("loop"), p.name)

    def test_the_install_script_and_the_hint_name_the_qt6_webp_package(self):
        """3.05: the mat's app runs on Debian's Qt6, and the Qt5 package (the 3.03 hint) did nothing for it."""
        import inspect
        from salaah import topics
        root = Path(__file__).resolve().parent.parent
        self.assertIn("qt6-image-formats-plugins", (root / "install.sh").read_text(encoding="utf-8"))
        hint = inspect.getsource(topics.can_play_webp)
        self.assertIn("qt6-image-formats-plugins", hint)
        self.assertNotIn("apt install qt5-image-formats-plugins", hint)

    def test_a_page_film_is_found_as_webp_first_then_as_gif_and_webp_needs_the_plugin(self):
        import tempfile
        from unittest import mock
        from salaah import topics
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "content" / "topics" / "t" / "films"
            folder.mkdir(parents=True)
            (folder / "01.webp").write_bytes(b"x")
            (folder / "01.gif").write_bytes(b"x")
            (folder / "02.gif").write_bytes(b"x")
            (folder / "03.webp").write_bytes(b"x")
            with mock.patch.object(topics, "can_play_webp", return_value=True):
                self.assertEqual(folder / "01.webp", topics.story_film(Path(tmp), "t", 0))
                self.assertEqual(folder / "02.gif", topics.story_film(Path(tmp), "t", 1))
                self.assertEqual(folder / "03.webp", topics.story_film(Path(tmp), "t", 2))
                self.assertIsNone(topics.story_film(Path(tmp), "t", 3))
            with mock.patch.object(topics, "can_play_webp", return_value=False):
                self.assertEqual(folder / "01.gif", topics.story_film(Path(tmp), "t", 0))
                # no GIF to prefer: tried as WebP anyway, and the film's own first frame has the last word
                self.assertEqual(folder / "03.webp", topics.story_film(Path(tmp), "t", 2))

    def test_this_qt_reads_webp_and_says_so_once_when_it_cannot(self):
        import io
        from unittest import mock
        from salaah import topics
        self.assertTrue(topics.can_play_webp())
        with mock.patch.object(topics, "_WEBP", None), \
                mock.patch.object(topics.QtGui.QMovie, "supportedFormats", return_value=[b"gif"]), \
                mock.patch("sys.stderr", new_callable=io.StringIO) as err:
            self.assertFalse(topics.can_play_webp())
            self.assertFalse(topics.can_play_webp())
        self.assertEqual(1, err.getvalue().count("install the Qt WebP plugin"))
        topics._WEBP = None

    def test_webp_is_recognised_in_the_list_whichever_binding_made_it(self):
        """3.03 shipped with bytes(f) on each format name, which on PySide6 (the mat's binding) is not
        the name, so the mat believed it could not play WebP and showed Adam and Yusuf without pictures."""
        from unittest import mock
        from salaah import topics

        class PyQtLike:                      # bytes() of it is the name
            def __init__(self, n): self.n = n
            def data(self): return self.n
            def __bytes__(self): return self.n
            def __str__(self): return "QByteArray"

        class PySideLike:                    # bytes() of it is not the name; data() and str() are
            def __init__(self, n): self.n = n
            def data(self): return self.n
            def __bytes__(self): return b"QByteArray"
            def __str__(self): return "QByteArray"

        class OnlyStr:                       # nothing but its text form says it
            def __init__(self, n): self.n = n
            def __str__(self): return f"QByteArray(b'{self.n.decode()}')"

        for kind in (PyQtLike, PySideLike, OnlyStr):
            for formats, want in (([kind(b"gif"), kind(b"webp")], True), ([kind(b"gif"), kind(b"mng")], False)):
                with self.subTest(f"{kind.__name__} {want}"), mock.patch.object(topics, "_WEBP", None), \
                        mock.patch.object(topics.QtGui.QMovie, "supportedFormats", return_value=formats), \
                        mock.patch("sys.stderr"):
                    self.assertEqual(want, topics.can_play_webp())
        topics._WEBP = None

    def test_the_tiles_are_on_the_sheet_with_their_pictures_and_labels_and_they_move(self):
        """3.06: Adam and Yusuf are no longer tiles of the Knowledge menu: their boxes are empty."""
        meta = json.loads((ASSETS / "knowledge-menu" / "menu.json").read_text(encoding="utf-8"))
        self.assertEqual(["explorer", "umrahexplorer", "hajjexplorer"], list(meta["tiles"])[13:16])
        for name in ("adam", "yusuf"):
            self.assertNotIn(name, meta["tiles"])
            self.assertFalse((ASSETS / "knowledge-menu" / f"{name}.png").exists())


class TheProphetsMenuOf306Test(unittest.TestCase):
    """3.06. Harry, 17 December 2026: "consolidate all the prophets into its own menu ... a 10 grid menu, place
    all the prophets in here including Prophet Muhammed ... replace their individual gif icons with a nice Arabic
    font of their name in Arabic, the translation will sit underneath ... three themes ... the main prophet icon
    in knowledge could be Arabic for prophets ... Prophet Ibrahim to be included as well." Muhammad first, the
    others in the order of their stories, three empty places, and the Arabic pack gets no new strings."""

    LANGS = ("en", "fr", "es", "pt", "ru", "ur", "hi", "bn", "zh", "ar")
    ORDER = ("adam", "nuh", "ibrahim", "yusuf", "ayub", "musa", "dawud", "yunus", "isa", "seerah")
    MENU = ASSETS / "prophets-menu"

    @staticmethod
    def ink(path, box):
        import numpy as np
        from PIL import Image
        with Image.open(path) as im:
            grey = np.array(im.convert("L"))
        return int((grey[box[1]:box[3], box[0]:box[2]] != grey[box[1], box[0]]).sum())

    def test_the_prophets_are_in_the_order_of_the_menu(self):
        from salaah.topics import PROPHETS, TOPICS
        self.assertEqual(self.ORDER, PROPHETS)
        self.assertEqual(10, len(PROPHETS))
        self.assertLessEqual(len(PROPHETS), 10, "a ten-place grid")
        self.assertTrue(set(PROPHETS) <= set(TOPICS))

    def test_the_knowledge_menu_has_one_prophets_tile_and_no_prophet_tiles(self):
        from salaah.ui import KNOWLEDGE_TILES
        self.assertEqual(("wudu", "kalima", "pillars", "iman", "fasting", "prophets", "names", "umrah", "hajj", "friday",
                          "angels", "eidfitr", "eidadha", "explorer",
                          "umrahexplorer", "hajjexplorer"), KNOWLEDGE_TILES)
        meta = json.loads((ASSETS / "knowledge-menu" / "menu.json").read_text(encoding="utf-8"))
        for name in self.ORDER:
            self.assertNotIn(name, meta["tiles"])
            self.assertFalse((ASSETS / "knowledge-menu" / f"{name}.png").exists(), name)
        self.assertTrue((ASSETS / "knowledge-menu" / "prophets.png").is_file())

    def test_the_freed_boxes_are_the_empty_drawing_in_every_film(self):
        from PIL import Image, ImageChops
        meta = json.loads((ASSETS / "knowledge-menu" / "menu.json").read_text(encoding="utf-8"))
        for film in sorted(meta["films"].values()) + ["menu-colour.gif"]:
            with Image.open(ASSETS / "knowledge-menu" / film) as f:
                for k in (0, 20):
                    f.seek(k)
                    frame = f.convert("RGB")
                    ref = frame.crop(tuple(meta["tiles"]["spare16"]))
                    for n in ("spare17",):
                        with self.subTest(f"{film}/{k}/{n}"):
                            self.assertIsNone(ImageChops.difference(ref, frame.crop(tuple(meta["tiles"][n]))).getbbox())

    def test_every_prophet_has_a_still_in_every_language_and_both_looks(self):
        from PIL import Image
        for name in self.ORDER:
            for lang in self.LANGS:
                stem = name if lang == "en" else f"{name}.{lang}"
                for look in ("", "-colour"):
                    path = self.MENU / f"{stem}{look}.png"
                    with self.subTest(path.name):
                        self.assertTrue(path.is_file())
                        with Image.open(path) as im:
                            self.assertEqual((376, 430), im.size)

    def test_the_arabic_name_is_on_every_tile_and_the_translation_under_it_except_in_arabic(self):
        for name in self.ORDER:
            for lang in self.LANGS:
                stem = name if lang == "en" else f"{name}.{lang}"
                path = self.MENU / f"{stem}.png"
                with self.subTest(path.name):
                    self.assertGreater(self.ink(path, (60, 110, 316, 300)), 1500, "the Arabic name")
                    under = self.ink(path, (40, 372, 336, 405))
                    if lang == "ar":
                        self.assertEqual(0, under, "the Arabic pack gets no new words")
                    else:
                        self.assertGreater(under, 300, "the translation")

    def test_the_colour_look_is_in_colour_and_the_light_look_is_not(self):
        import numpy as np
        from PIL import Image
        for name in ("seerah", "isa"):
            light = np.array(Image.open(self.MENU / f"{name}.png").convert("RGB")).astype(int)
            gold = np.array(Image.open(self.MENU / f"{name}-colour.png").convert("RGB")).astype(int)
            self.assertEqual(0, int((abs(light[..., 0] - light[..., 2]) > 30).sum()), "black on white")
            self.assertGreater(int((abs(gold[..., 0] - gold[..., 2]) > 60).sum()), 2000, "gold on black")
            self.assertLess(int(gold.mean()), 60, "on black")

    def test_the_banner_title_is_in_nine_languages_and_not_in_the_arabic_pack(self):
        table = json.loads((ASSETS / "content" / "topics" / "banner-titles.json").read_text(encoding="utf-8"))["prophets"]
        self.assertEqual({"en", "fr", "es", "pt", "ru", "ur", "hi", "bn", "zh"}, set(table))
        self.assertNotIn("ar", table)

    def test_ibrahim_has_thirteen_pages_in_nine_languages_with_webp_films(self):
        from PIL import Image
        data = json.loads((ASSETS / "content" / "topics" / "ibrahim.json").read_text(encoding="utf-8"))
        self.assertEqual(13, len(data["items"]))
        for i, item in enumerate(data["items"], 1):
            for lang in ("en", "fr", "es", "pt", "ru", "ur", "hi", "bn", "zh"):
                self.assertTrue(item["body"][lang].strip() and item["head"][lang].strip(), f"{i}/{lang}")
            self.assertNotIn("ar", item["body"], "the Arabic pack gets no strings")
            self.assertLessEqual(len(item["body"]["en"]), 180, f"page {i} is too long for the side panel")
            if i != 9:        # page 9 is Hajar and the spring: Ibrahim is not in it
                self.assertIn("peace be upon him", item["body"]["en"], f"page {i}")
            for digit in re.findall(r"\d+", item["body"]["en"]):
                self.fail(f"page {i}: a number on a page: {digit}")
            path = ASSETS / "content" / "topics" / "ibrahim" / "films" / f"{i:02d}.webp"
            self.assertLessEqual(path.stat().st_size, 3_100_000)
            with Image.open(path) as film:
                self.assertEqual((1280, 580), film.size)
                self.assertEqual(72, film.n_frames)
        self.assertEqual(13, len(list((ASSETS / "content" / "topics" / "ibrahim" / "films").iterdir())))

    def test_ibrahim_follows_the_brief(self):
        items = json.loads((ASSETS / "content" / "topics" / "ibrahim.json").read_text(encoding="utf-8"))["items"]
        english = [i["body"]["en"].lower() for i in items]
        self.assertIn("his son", english[9])                       # page 10: the son is not named there, as the verse
        self.assertNotIn("ismail", english[9])
        self.assertIn("ismail", english[11])                       # page 12 names him, as that verse does
        for text in english[5:6]:                                  # page 6: the guests are not named
            self.assertNotRegex(text, r"jibril|gabriel|angel")
        self.assertNotRegex(" ".join(english), r"\bfire\b.*\blight\b")
        self.assertIn("be cool and safe", english[2])              # page 3: the fire made cool, in the verse's words

    def test_the_film_lookup_finds_ibrahims_webp(self):
        from salaah import topics
        found = topics.story_film(ASSETS, "ibrahim", 4)
        self.assertEqual("05.webp", found.name)


class TheProphetAyubAndTheCapOf307Test(unittest.TestCase):
    """3.07. Harry, 18 December 2026: Ayub, Yunus and Dawud join the Prophets menu, "may need to increase the
    download limit as well". A mat on 3.06 refuses a release over 512 MiB, and 3.06 was 480, so 3.07 raises the
    cap to 1 GiB and itself stays under 512 with Ayub; Yunus and Dawud come with 3.08, and the checker's own
    cap (FIELD_CAP) goes to 1 GiB with them, as Harry's mat is on 3.07 by then."""

    LANGS = ("en", "fr", "es", "pt", "ru", "ur", "hi", "bn", "zh")

    def data(self):
        return json.loads((ASSETS / "content" / "topics" / "ayub.json").read_text(encoding="utf-8"))

    def test_ayub_has_eight_pages_in_nine_languages_with_webp_films(self):
        from PIL import Image
        data = self.data()
        self.assertEqual(8, len(data["items"]))
        for lang in self.LANGS:
            self.assertTrue(data["title"][lang].strip(), lang)
        for i, item in enumerate(data["items"], 1):
            for lang in self.LANGS:
                self.assertTrue(item["body"][lang].strip() and item["head"][lang].strip(), f"{i}/{lang}")
            self.assertNotIn("ar", item["body"], "the Arabic pack gets no strings")
            self.assertLessEqual(len(item["body"]["en"]), 180, f"page {i} is too long for the side panel")
            self.assertIn("peace be upon him", item["body"]["en"], f"page {i}")
            self.assertFalse(re.findall(r"\d+", item["body"]["en"]), f"page {i}: a number on a page")
            path = ASSETS / "content" / "topics" / "ayub" / "films" / f"{i:02d}.webp"
            self.assertLessEqual(path.stat().st_size, 3_100_000)
            with Image.open(path) as film:
                self.assertEqual((1280, 580), film.size)
                self.assertEqual(72, film.n_frames)
        self.assertEqual(8, len(list((ASSETS / "content" / "topics" / "ayub" / "films").iterdir())))

    def test_ayub_follows_the_brief(self):
        items = self.data()["items"]
        english = " ".join(i["body"]["en"].lower() for i in items)
        self.assertNotRegex(english, r"\b(ill|illness|disease|sick|sore|worm|body|bones)\b", "no illness is shown or named")
        self.assertIn("golden locusts", items[6]["body"]["en"].lower())
        self.assertEqual("Sahih al-Bukhari 279", items[6]["ref"])
        self.assertIn("strike the ground", items[4]["body"]["en"].lower())

    def test_the_film_lookup_finds_ayubs_webp(self):
        from salaah import topics
        self.assertEqual("03.webp", topics.story_film(ASSETS, "ayub", 2).name)

    def test_ayub_sits_between_yusuf_and_musa_in_the_menu(self):
        from salaah.topics import PROPHETS, TOPICS
        self.assertIn("ayub", TOPICS, "a menu tile that is not a topic opens nothing")
        self.assertTrue(set(PROPHETS) <= set(TOPICS))
        self.assertEqual(PROPHETS.index("yusuf") + 1, PROPHETS.index("ayub"))
        self.assertEqual(PROPHETS.index("ayub") + 1, PROPHETS.index("musa"))

    def test_a_mat_can_download_a_gigabyte_and_a_release_is_held_to_what_a_3_07_mat_accepts(self):
        from salaah import update
        mib = 1024 * 1024
        self.assertGreaterEqual(update.MOST, 1024 * mib)
        self.assertEqual(1024 * mib, update.FIELD_CAP, "3.07 and later refuse more than this")
        self.assertLessEqual(update.FIELD_CAP, update.MOST)

    def test_the_release_checker_refuses_a_release_over_the_field_cap(self):
        text = (Path(__file__).resolve().parent.parent / "tools" / "check_release.py").read_text(encoding="utf-8")
        self.assertIn("FIELD_CAP", text.split("def check", 1)[0], "it must import the cap")
        self.assertRegex(text, r"if got > FIELD_CAP:\s+raise Refused")


class TheProphetsYunusAndDawudOf308Test(unittest.TestCase):
    """3.08. Harry, 18 December 2026: Yunus (13 pages) and Dawud (14) fill the last two places of the Prophets
    menu, which now has all ten. 3.07 raised the download cap, so this release (about 570 MiB) fits a mat on 3.07."""

    LANGS = ("en", "fr", "es", "pt", "ru", "ur", "hi", "bn", "zh")
    TOPICS = (("yunus", 13), ("dawud", 14))

    def data(self, name):
        return json.loads((ASSETS / "content" / "topics" / f"{name}.json").read_text(encoding="utf-8"))

    def test_the_menu_is_full_with_muhammad_first_and_isa_last_in_the_order_of_the_stories(self):
        from salaah.topics import PROPHETS
        self.assertEqual(("adam", "nuh", "ibrahim", "yusuf", "ayub", "musa", "dawud", "yunus", "isa", "seerah"), PROPHETS)

    def test_each_has_its_pages_in_nine_languages_with_webp_films(self):
        from PIL import Image
        for name, pages in self.TOPICS:
            data = self.data(name)
            self.assertEqual(pages, len(data["items"]), name)
            for lang in self.LANGS:
                self.assertTrue(data["title"][lang].strip(), f"{name}/{lang}")
            for i, item in enumerate(data["items"], 1):
                for lang in self.LANGS:
                    self.assertTrue(item["body"][lang].strip() and item["head"][lang].strip(), f"{name} {i}/{lang}")
                self.assertNotIn("ar", item["body"], "the Arabic pack gets no strings")
                self.assertLessEqual(len(item["body"]["en"]), 180, f"{name} page {i} is too long for the side panel")
                self.assertFalse(re.findall(r"\d+", item["body"]["en"]), f"{name} page {i}: a number on a page")
                path = ASSETS / "content" / "topics" / name / "films" / f"{i:02d}.webp"
                self.assertLessEqual(path.stat().st_size, 3_100_000, path.name)
                with Image.open(path) as film:
                    self.assertEqual((1280, 580), film.size, f"{name} {i}")
                    self.assertEqual(72, film.n_frames, f"{name} {i}")
            self.assertEqual(pages, len(list((ASSETS / "content" / "topics" / name / "films").iterdir())), name)

    def test_the_blessing_follows_every_name(self):
        for name, _ in self.TOPICS:
            for i, item in enumerate(self.data(name)["items"], 1):
                text = item["body"]["en"]
                named = re.search(r"Yunus|Dawud|Sulayman|The Prophet", text)
                if named:
                    self.assertRegex(text, r"peace be upon (him|them)", f"{name} page {i}")
        # page 14 names two prophets, so it blesses both
        self.assertIn("peace be upon them", self.data("dawud")["items"][13]["body"]["en"])
        self.assertIn("peace be upon him", self.data("yunus")["items"][0]["body"]["en"])

    def test_yunus_follows_the_brief(self):
        items = self.data("yunus")["items"]
        english = " ".join(i["body"]["en"].lower() for i in items)
        self.assertNotRegex(english, r"\b(ill|sick|sickness|bones|body)\b", "he is weak, not ill")
        self.assertIn("weak", items[8]["body"]["en"])
        self.assertIn("gourd", items[9]["body"]["en"])
        self.assertIn("hundred thousand", items[12]["body"]["en"])
        self.assertNotIn("nineveh", english, "the verses do not name the city")

    def test_dawud_follows_the_brief(self):
        items = self.data("dawud")["items"]
        english = " ".join(i["body"]["en"].lower() for i in items)
        self.assertNotRegex(english, r"\b(soldier|soldiers|blood|sling)\b", "the battle is not shown")
        self.assertNotIn("Dawud", items[0]["body"]["en"], "page 1 is the people and their king, before Dawud")
        self.assertEqual("Sahih al-Bukhari 2073", items[8]["ref"])
        self.assertIn("Sahih al-Bukhari 1131", items[9]["ref"])
        self.assertIn("Sahih al-Bukhari 5048", items[12]["ref"])
        self.assertIn("Jalut", items[3]["body"]["en"])
        self.assertIn("Sulayman", items[13]["body"]["en"])

    def test_the_film_lookup_finds_the_webps(self):
        from salaah import topics
        self.assertEqual("13.webp", topics.story_film(ASSETS, "yunus", 12).name)
        self.assertEqual("14.webp", topics.story_film(ASSETS, "dawud", 13).name)


    def test_every_chinese_character_of_every_topic_is_in_the_bundled_face(self):
        """Read out of the font file's cmap, which cannot fall back on a system font as Qt does. The Pi has no
        CJK font at all: 3.08's Yunus and Dawud used eight characters the face did not have and only
        tools/subset_fonts.py --check-only said so."""
        from fontTools.ttLib import TTFont
        cmap = TTFont(str(ASSETS / "fonts" / "NotoSansSC-Subset.ttf")).getBestCmap()
        used = set()

        def walk(x):
            if isinstance(x, str):
                if re.search(r"[\u4e00-\u9fff]", x):
                    used.update(x)
            elif isinstance(x, dict):
                for v in x.values():
                    walk(v)
            elif isinstance(x, list):
                for v in x:
                    walk(v)

        for path in (ASSETS / "content" / "topics").glob("*.json"):
            walk(json.loads(path.read_text(encoding="utf-8")))
        self.assertGreater(len(used), 500)
        missing = sorted(c for c in used if ord(c) not in cmap and not c.isspace())
        self.assertEqual([], missing, "empty boxes on a mat with no CJK font: " + "".join(missing))


class TheStarRallyOf324Test(unittest.TestCase):
    """3.24: the rules of the two-player game, without a screen."""

    def rules(self, level=0, players=2, seed=1):
        import random
        from salaah.star_rally import Rules
        return Rules(random.Random(seed), level, players)

    def run_for(self, g, seconds, follow=()):
        happened = []
        for _ in range(int(seconds / 0.016)):
            for side in follow:
                g.move(side, g.y)
            happened += g.step(0.016)
        return happened

    def test_nothing_is_served_until_somebody_is_ready(self):
        g = self.rules()
        self.run_for(g, 5)
        self.assertTrue(g.serving)
        g.ready()
        self.run_for(g, 1.5)
        self.assertFalse(g.serving)

    def test_two_paddles_that_keep_up_keep_the_star_in_play(self):
        g = self.rules(level=2)
        g.ready()
        happened = self.run_for(g, 30, follow=(0, 1))
        self.assertEqual([0, 0], g.score)
        self.assertGreater(g.rally, 10)
        self.assertEqual(g.rally, g.longest)
        self.assertTrue(any(e[0] == "hit" for e in happened))

    def test_each_hit_is_quicker_but_only_so_far(self):
        import math
        from salaah import star_rally as sr
        g = self.rules()
        g.serve()
        first = g.speed
        self.run_for(g, 1.5, follow=(0, 1))
        self.assertGreater(g.speed, first)
        self.run_for(g, 90, follow=(0, 1))
        self.assertAlmostEqual(sr.LEVELS[0][2] * sr.FASTEST, math.hypot(g.vx, g.vy), delta=1)

    def test_a_miss_is_a_point_to_the_other_side_and_is_served_to_the_loser(self):
        from salaah import star_rally as sr
        g = self.rules()
        g.serve()
        g.x, g.y, g.vx, g.vy, g.rally = 200.0, 100.0, -900.0, 0.0, 4
        g.move(0, 900)
        happened = self.run_for(g, 0.5)
        self.assertIn(("point", 1), happened)
        self.assertEqual([0, 1], g.score)
        self.assertEqual(0, g.rally)
        self.assertEqual(-1, g.toward)
        self.assertEqual((sr.WIDE / 2, sr.TALL / 2), (g.x, g.y))

    def test_the_tip_of_a_paddle_sends_the_star_steeper_than_its_middle(self):
        angles = []
        for off in (0.0, 0.9):
            g = self.rules()
            g.serve()
            g.x, g.y, g.vx, g.vy = 200.0, 500.0, -900.0, 0.0
            g.move(0, 500 - off * g.paddle / 2)
            self.run_for(g, 0.2)
            self.assertGreater(g.vx, 0)
            angles.append(g.vy / g.vx)
        self.assertAlmostEqual(0.0, angles[0], delta=0.01)
        self.assertGreater(angles[1], 0.8)

    def test_the_star_bounces_off_top_and_bottom(self):
        from salaah import star_rally as sr
        g = self.rules()
        g.serve()
        g.x, g.y, g.vx, g.vy = 900.0, 40.0, 100.0, -600.0
        self.run_for(g, 0.1)
        self.assertGreater(g.vy, 0)
        g.y, g.vy = sr.TALL - 40.0, 600.0
        self.run_for(g, 0.1)
        self.assertLess(g.vy, 0)

    def test_a_fast_star_does_not_pass_through_a_paddle_on_a_slow_frame(self):
        g = self.rules()
        g.serve()
        # On a slow frame the star is well past the paddle's end by the end of it, though it met
        # the paddle on the way: judged in small steps, it is a hit.
        g.x, g.y, g.vx, g.vy, g.speed = 200.0, 500.0, -900.0, 900.0, 1270.0
        g.move(0, 415)
        g.step(0.1)
        self.assertGreater(g.vx, 0)

    def test_seven_wins_and_nothing_moves_after(self):
        from salaah import star_rally as sr
        g = self.rules()
        g.score = [sr.TO_WIN - 1, 0]
        g.serve()
        g.x, g.y, g.vx, g.vy = 1700.0, 100.0, 900.0, 0.0
        g.move(1, 900)
        happened = self.run_for(g, 0.5)
        self.assertIn(("won", 0), happened)
        self.assertEqual(0, g.winner)
        self.assertEqual([], g.step(1.0))

    def test_the_paddles_stay_on_the_pitch(self):
        from salaah import star_rally as sr
        g = self.rules()
        g.move(0, -500)
        g.move(1, 5000)
        self.assertEqual(g.paddle / 2 + sr.CAP, g.paddles[0])
        self.assertEqual(sr.TALL - g.paddle / 2 - sr.CAP, g.paddles[1])

    def test_the_computer_takes_the_right_only_with_one_player_and_can_be_beaten(self):
        g = self.rules(players=2)
        g.serve()
        g.move(1, 900)
        self.run_for(g, 1.0, follow=(0,))
        self.assertEqual(900, g.paddles[1])              # a second child's paddle is left alone
        for level in range(3):
            missed = hit = 0
            for seed in range(12):
                g = self.rules(level=level, players=1, seed=seed)
                g.ready()
                for event in self.run_for(g, 60, follow=(0,)):
                    hit += event[:2] == ("hit", 1)
                    missed += event == ("point", 0)
            self.assertGreater(hit, 3 * missed, level)
            self.assertGreater(missed, 0, level)

    def test_every_language_but_arabic_has_the_words(self):
        import json
        packs = Path(__file__).resolve().parent.parent / "assets" / "content" / "packs"
        keys = {k for k in json.loads((packs / "en" / "pack.json").read_text(encoding="utf-8"))["ui"]
                if k.startswith("starrally.")}
        self.assertEqual(14, len(keys))
        for lang in ("fr", "es", "pt", "ru", "ur", "hi", "bn", "zh"):
            ui = json.loads((packs / lang / "pack.json").read_text(encoding="utf-8"))["ui"]
            self.assertEqual(keys, {k for k in ui if k.startswith("starrally.")}, lang)
        ui = json.loads((packs / "ar" / "pack.json").read_text(encoding="utf-8"))["ui"]
        self.assertFalse([k for k in ui if k.startswith("starrally.")])


class TheLightLettersOf323Test(unittest.TestCase):
    """3.23: the rules of the seventh children's game, without a screen."""

    def rules(self, level=0, seed=1):
        import random
        from salaah.light_letters import Rules
        return Rules(random.Random(seed), level)

    def run_for(self, g, seconds):
        happened = []
        for _ in range(int(seconds / 0.02)):
            happened += g.step(0.02)
        return happened

    def shoot(self, g, plate):
        g.move(g.centre(plate)[0])
        g.reload = 0.0
        self.assertTrue(g.fire())
        return self.run_for(g, 0.8)

    def test_every_script_names_all_twenty_eight_letters_and_never_with_the_letter(self):
        from salaah.light_letters import LETTERS, NAMES
        self.assertEqual(28, len(set(LETTERS)))
        for script, names in NAMES.items():
            with self.subTest(script):
                self.assertEqual(28, len(names))
                self.assertEqual(28, len(set(names)), "two letters are called the same")
                self.assertFalse([n for n in names if set(n) & set(LETTERS)])

    def test_each_level_meets_the_whole_alphabet_in_order(self):
        from salaah.light_letters import LETTERS
        for level, size, waves in ((0, 6, 5), (1, 7, 4), (2, 8, 4)):
            with self.subTest(level):
                g = self.rules(level)
                self.assertEqual((size, waves), (g.per_wave, g.waves))
                self.assertEqual(sorted(LETTERS[:size]), sorted(p.letter for p in g.plates))
                self.assertEqual(set(LETTERS), {c for w in range(waves) for c in g.letters_of(w)})

    def test_only_a_letter_that_can_be_reached_is_ever_asked_for(self):
        for seed in range(30):
            g = self.rules(2, seed)
            while g.plates and not g.boss and g.wave == 0:
                self.assertIn(g.target, [p.letter for p in g.lowest()])
                self.shoot(g, next(p for p in g.lowest() if p.letter == g.target))

    def test_a_wrong_letter_shakes_and_stays(self):
        g = self.rules()
        wrong = next(p for p in g.lowest() if p.letter != g.target)
        happened = self.shoot(g, wrong)
        self.assertIn("wrong", [e[0] for e in happened])
        self.assertIn(wrong, g.plates)
        self.assertEqual((0, 3), (g.score, g.flames))

    def test_every_level_is_one_row_of_plates(self):
        """3.26: a harder level is a wider row, never a second one."""
        for level, size in ((0, 6), (1, 7), (2, 8)):
            with self.subTest(level):
                g = self.rules(level)
                self.assertEqual([0] * size, [p.row for p in g.plates])
                self.assertEqual(list(range(size)), sorted(p.col for p in g.plates))
                self.assertEqual(size, len(g.lowest()))

    def test_light_cannot_be_sent_faster_than_twice_a_second(self):
        g = self.rules()
        g.move(100)
        self.assertTrue(g.fire())
        self.assertFalse(g.fire())
        self.run_for(g, 0.5)
        self.assertTrue(g.fire())

    def test_the_plates_step_down_at_the_side_and_turn(self):
        g = self.rules()
        y, way = g.y, g.way
        while g.way == way:
            g.step(0.02)
        self.assertEqual(y + 40, g.y)

    def test_three_flames_and_the_lit_letters_stay_lit(self):
        g = self.rules()
        self.shoot(g, next(p for p in g.lowest() if p.letter == g.target))
        for flames in (2, 1):
            g.y = 900.0
            self.assertIn(("flame",), g.step(0.001))
            self.assertEqual(flames, g.flames)
            self.assertEqual(5, len(g.plates))
            self.assertEqual(185.0, g.y)
        g.y = 900.0
        g.step(0.001)
        self.assertTrue(g.lost and g.finished)
        self.assertFalse(g.fire())

    def test_the_last_wave_brings_the_big_lantern_and_three_right_lights_win(self):
        from salaah.light_letters import BOSS_HELD
        g = self.rules()
        while not g.boss:
            self.shoot(g, next(p for p in g.lowest() if p.letter == g.target))
        self.assertEqual(30, g.score)
        for hits in (1, 2, 3):
            self.assertIn(g.target, g.boss_letters)
            self.assertEqual(4, len(set(g.boss_letters)))
            wrong = next(i for i, c in enumerate(g.boss_letters) if c != g.target)
            g.boss_clock = wrong * BOSS_HELD
            g.move(g.boss_x + g.way * 30)
            g.reload = 0.0
            g.fire()
            self.run_for(g, 0.6)
            self.assertEqual(hits - 1, g.boss_hits, "a wrong letter counted")
            g.boss_clock = g.boss_letters.index(g.target) * BOSS_HELD
            g.move(g.boss_x + g.way * 30)
            g.reload = 0.0
            g.fire()
            self.run_for(g, 0.6)
            self.assertEqual(hits, g.boss_hits)
        self.assertTrue(g.won)

    def test_the_ring_steps_from_column_to_column_and_stays_under_it(self):
        g = self.rules()
        seen = []
        for _ in range(7):
            g.hop()
            seen.append(g.locked)
        self.assertEqual([0, 1, 2, 3, 4, 5, 0], seen)
        self.run_for(g, 1.0)
        self.assertAlmostEqual(g.centre(g.lowest()[0])[0], g.lamp, places=6)
        g.move(500)
        self.assertIsNone(g.locked)

    def test_every_strip_of_the_artwork_is_the_size_it_says(self):
        from PIL import Image
        for theme in ("colour", "light", "dark"):
            folder = ASSETS / "children" / "lightletters" / theme
            sheets = json.loads((folder / "sprites.json").read_text(encoding="utf-8"))
            for name, m in sheets.items():
                with self.subTest(f"{theme}/{name}"):
                    with Image.open(folder / m["file"]) as im:
                        self.assertEqual((m["frame_width"] * m["frames"], m["frame_height"]), im.size)

    def test_nine_packs_have_the_words_and_the_arabic_pack_none(self):
        def ui(lang):
            return json.loads((ASSETS / "content" / "packs" / lang / "pack.json")
                              .read_text(encoding="utf-8"))["ui"]
        keys = {k for k in ui("en") if k.startswith("lightletters.")}
        self.assertEqual(13, len(keys))
        for lang in ("fr", "es", "pt", "ru", "ur", "hi", "bn", "zh"):
            with self.subTest(lang):
                self.assertEqual(keys, {k for k in ui(lang) if k.startswith("lightletters.")})
                for k in ("wave", "boss"):
                    self.assertIn("{at}", ui(lang)["lightletters." + k])
                    self.assertIn("{of}", ui(lang)["lightletters." + k])
        self.assertFalse([k for k in ui("ar") if k.startswith("lightletters.")])


class TheAngelsOf323Test(unittest.TestCase):
    """3.23: the Angels section, and the two new tiles on their menus."""

    def data(self):
        return json.loads((ASSETS / "content" / "topics" / "angels.json").read_text(encoding="utf-8"))

    def test_ten_pages_with_sources_and_no_arabic_strings(self):
        data = self.data()
        self.assertEqual(10, len(data["items"]))
        for i, item in enumerate(data["items"]):
            with self.subTest(i):
                self.assertTrue(item["ref"])
                for key in ("head", "body"):
                    self.assertEqual(set("en fr es pt ru ur hi bn zh".split()), set(item[key]))
        self.assertNotIn("page about comfort", data["items"][5]["body"]["en"])

    def test_ten_films_the_size_of_the_other_topics(self):
        from PIL import Image
        films = sorted((ASSETS / "content" / "topics" / "angels" / "films").glob("*.webp"))
        self.assertEqual([f"{n:02d}.webp" for n in range(1, 11)], [f.name for f in films])
        for path in films:
            with self.subTest(path.name):
                with Image.open(path) as im:
                    self.assertEqual(((1280, 580), 72), (im.size, im.n_frames))

    def test_both_new_tiles_are_drawn_in_their_boxes_on_every_whole_menu_picture(self):
        from PIL import Image
        for menu, name in (("knowledge-menu", "angels"), ("children", "lightletters")):
            where = ASSETS / menu
            box = json.loads((where / "menu.json").read_text(encoding="utf-8"))["tiles"][name]
            for sheet in sorted(where.glob("menu-transparent*.webp")):
                k = 1848 / 1980 if "1848" in sheet.name else 1.0
                with self.subTest(f"{menu}/{sheet.name}"):
                    with Image.open(sheet) as im:
                        alpha = im.convert("RGBA").crop(tuple(round(v * k) for v in box)).getchannel("A")
                    self.assertGreater(sum(1 for v in alpha.getdata() if v > 200), 5000)
            for words in sorted((where / "words").glob("*.png")):
                with self.subTest(f"{menu}/words/{words.name}"):
                    with Image.open(words) as im:
                        ink = im.convert("RGBA").crop(tuple(box)).getchannel("A")
                    self.assertGreater(sum(1 for v in ink.getdata() if v > 100), 200)
            for suffix in ("", "-black", "-mono", "-mono-white"):
                with self.subTest(f"{menu}/tiles/{name}{suffix}"):
                    with Image.open(where / "tiles" / f"{name}{suffix}.webp") as im:
                        self.assertEqual(36, im.n_frames)

    def test_the_sources_page_counts_the_angels_among_the_explanations(self):
        self.assertIn("the angels", (ASSETS / "content" / "sources.json").read_text(encoding="utf-8"))


class TheParchmentOf309Test(unittest.TestCase):
    """3.09. Harry, 18 December 2026: the coloured theme on cream parchment, dark ink, a torn
    frame round the wide films; light and dark untouched."""

    ROOT = Path(__file__).resolve().parent.parent / "assets"

    def setUp(self):
        from salaah import parchment
        self.p = parchment
        parchment.use(self.ROOT)
        self.addCleanup(parchment.clear)

    def test_the_backdrops_cover_without_stretching(self):
        from salaah.qt import QtGui
        QtGui.QGuiApplication.instance() or QtGui.QGuiApplication([])
        for kind, (w, h) in ((self.p.MAIN, (1920, 1080)), (self.p.SIDE, (600, 1024)),
                             (self.p.MAIN, (1920, 1200)), (self.p.SIDE, (640, 480))):
            with self.subTest(kind, w=w, h=h):
                pix = self.p.covered(kind, w, h)
                self.assertIsNotNone(pix)
                self.assertEqual((w, h), (pix.width(), pix.height()))

    def test_the_backdrop_is_cropped_not_squeezed(self):
        from PIL import Image
        from salaah.qt import QtGui
        QtGui.QGuiApplication.instance() or QtGui.QGuiApplication([])
        w, h = 640, 480
        got = self.p.covered(self.p.MAIN, w, h).toImage().convertToFormat(QtGui.QImage.Format.Format_RGB888)
        with Image.open(self.ROOT / self.p.MAIN) as im:
            im = im.convert("RGB")
            k = max(w / im.width, h / im.height)
            big = im.resize((round(im.width * k), round(im.height * k)), Image.LANCZOS)
            left, top = (big.width - w) // 2, (big.height - h) // 2
            want = big.crop((left, top, left + w, top + h))
        # Compare coarse blocks: an independent cover-and-crop, against what the module made.
        total = 0
        for gy in range(8):
            for gx in range(8):
                px, py = gx * w // 8 + w // 16, gy * h // 8 + h // 16
                c = QtGui.QColor(got.pixel(px, py))
                r, g, b = want.getpixel((px, py))
                total += abs(c.red() - r) + abs(c.green() - g) + abs(c.blue() - b)
        self.assertLess(total / 64, 14, "the parchment is not the centre-cropped picture")

    def test_the_backdrop_is_cropped_from_the_middle_not_squeezed(self):
        import tempfile
        from PIL import Image
        from salaah.qt import QtGui
        QtGui.QGuiApplication.instance() or QtGui.QGuiApplication([])
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "backgrounds").mkdir()
            im = Image.new("RGB", (200, 100))
            for i in range(10):                      # ten stripes, each its own red
                for x in range(i * 20, i * 20 + 20):
                    for y in range(100):
                        im.putpixel((x, y), (i * 25, 0, 0))
            im.save(Path(d) / self.p.MAIN, "PNG")
            was = self.p._root
            self.addCleanup(lambda: self.p.use(was) if was else None)
            self.p._root = None
            self.p.use(Path(d))
            self.p.clear()
            got = self.p.covered(self.p.MAIN, 100, 100).toImage()
            # Scaled by height (x1) and cropped 50 off each side: x=10 is source x=60, stripe 3.
            self.assertAlmostEqual(75, QtGui.QColor(got.pixel(10, 50)).red(), delta=6)
            self.assertAlmostEqual(175, QtGui.QColor(got.pixel(90, 50)).red(), delta=6)
            self.p.clear()

    def test_the_frame_keeps_its_shape_at_every_size(self):
        from salaah.qt import QtGui
        QtGui.QGuiApplication.instance() or QtGui.QGuiApplication([])
        for film in (1280, 640, 960):
            f = self.p.frame_for(film)
            self.assertEqual(round(film * 1320 / 1280), f.width())
            self.assertLessEqual(abs(f.height() - film * 620 / 1280), 1.5)

    def test_it_is_scaled_once_and_kept(self):
        a = self.p.covered(self.p.MAIN, 1920, 1080)
        self.assertIs(a, self.p.covered(self.p.MAIN, 1920, 1080))
        self.assertIs(self.p.frame_for(1280), self.p.frame_for(1280))

    def test_a_missing_picture_is_cream_never_black(self):
        from salaah.qt import QtGui
        QtGui.QGuiApplication.instance() or QtGui.QGuiApplication([])
        self.p.use(Path("/nonexistent"))
        self.assertIsNone(self.p.covered(self.p.MAIN, 100, 100))
        img = QtGui.QImage(10, 10, QtGui.QImage.Format.Format_RGB32)
        img.fill(QtGui.QColor("black"))
        painter = QtGui.QPainter(img)
        self.p.paint(painter, img.rect(), self.p.MAIN)
        painter.end()
        self.assertEqual("#fdf8ec", QtGui.QColor(img.pixel(5, 5)).name())

    def test_the_frame_is_the_size_the_brief_says(self):
        from PIL import Image
        with Image.open(self.ROOT / self.p.FRAME) as im:
            self.assertEqual((1320, 620), im.size)
        self.assertEqual((20, 20), self.p.FILM_AT)

    def test_fill_does_nothing_in_colour_and_fills_otherwise(self):
        from salaah import theme
        from salaah.qt import QtGui
        QtGui.QGuiApplication.instance() or QtGui.QGuiApplication([])
        was = theme.palette()
        self.addCleanup(lambda: setattr(theme._Current, "palette", was))
        for mode, want in (("light", "#ffffff"), ("dark", "#000000"), ("colour", "#123456")):
            with self.subTest(mode):
                theme.set_mode(mode)
                img = QtGui.QImage(4, 4, QtGui.QImage.Format.Format_RGB32)
                img.fill(QtGui.QColor("#123456"))
                painter = QtGui.QPainter(img)
                self.p.fill(painter, img.rect(), theme.palette().paper)
                painter.end()
                self.assertEqual(want, QtGui.QColor(img.pixel(1, 1)).name())

    def test_the_parchment_films_are_found_first_in_colour_only(self):
        from salaah import theme
        from salaah.filmsheet import film_now
        was = theme.palette()
        self.addCleanup(lambda: setattr(theme._Current, "palette", was))
        front = self.ROOT / "welcome" / "front.gif"
        theme.set_mode("colour")
        self.assertEqual("front-parchment.webp", film_now(front).name)
        for mode in ("light", "dark"):
            theme.set_mode(mode)
            self.assertEqual("front.gif", film_now(front).name)

    def test_the_prophet_cards_are_rounded_and_see_through_at_the_corners(self):
        from PIL import Image
        files = sorted((self.ROOT / "prophets-menu").glob("*-colour.png"))
        self.assertGreaterEqual(len(files), 100)
        for f in files:
            with Image.open(f) as im:
                self.assertEqual("RGBA", im.mode, f.name)
                self.assertEqual(0, im.getpixel((1, 1))[3], f.name)
                self.assertEqual(255, im.getpixel((im.width // 2, im.height // 2))[3], f.name)


class TheTransparentMenusOf310Test(unittest.TestCase):
    """3.10. Harry, 19 December 2026: every menu is ONE see-through film for all three backdrops --
    white, black and parchment -- with the mat's own words drawn over it in the theme's ink. The
    black screen has its own film, with cream ink, because dark ink vanishes on black."""

    ROOT = ASSETS
    MENUS = ("knowledge-menu", "duas-menu", "hadith-menu", "children", "knowledge")

    def test_every_menu_has_a_light_film_and_a_black_film_of_the_same_shape(self):
        from PIL import Image
        for menu in self.MENUS:
            with self.subTest(menu):
                with Image.open(self.ROOT / menu / "menu-transparent.webp") as light, \
                        Image.open(self.ROOT / menu / "menu-transparent-black.webp") as black:
                    want = (600, 1024) if menu == "knowledge" else (1980, 1080)
                    self.assertEqual(want, light.size)
                    self.assertEqual(want, black.size)
                    self.assertEqual(light.n_frames, black.n_frames)
                    self.assertGreaterEqual(light.n_frames, 24)
                    for film in (light, black):
                        film.seek(0)
                        px = film.convert("RGBA")
                        self.assertEqual(0, px.getpixel((1, 1))[3], "the corner is not see-through")
                        alpha = px.getchannel("A")
                        opaque = sum(1 for v in alpha.getdata() if v > 200)
                        self.assertGreater(opaque, alpha.width * alpha.height * 0.03, "no art")

    def test_the_words_zone_is_clear_under_the_art_in_every_film(self):
        import json
        from PIL import Image
        import numpy as np
        for menu in self.MENUS:
            tiles = json.loads((self.ROOT / menu / "menu.json").read_text())["tiles"]
            words = {lang: np.array(Image.open(self.ROOT / menu / "words" / f"{lang}.png")
                                    .convert("RGBA"))[..., 3] for lang in ("en", "ar")}
            for name in ("menu-transparent.webp", "menu-transparent-black.webp"):
                with Image.open(self.ROOT / menu / name) as film:
                    film.seek(0)
                    art = np.array(film.convert("RGBA"))[..., 3]
                for tile, (l, t, r, b) in tiles.items():
                    ring = 14
                    inside = art[t + ring:b - ring, l + ring:r - ring] > 40
                    for lang, w in words.items():
                        spelled = w[t + ring:b - ring, l + ring:r - ring] > 60
                        with self.subTest(menu=menu, film=name, tile=tile, lang=lang):
                            self.assertLess(int((inside & spelled).sum()), 40,
                                            "the art runs into the words")

    def test_a_missing_black_film_is_a_missing_file_not_a_black_screen(self):
        from salaah.filmsheet import transparent_twin
        self.assertEqual("menu-transparent.webp", transparent_twin(Path("x/menu.gif")).name)
        self.assertEqual("menu-transparent-black.webp",
                         transparent_twin(Path("x/menu.gif"), black=True).name)

    def test_the_words_are_tinted_and_keep_their_shape(self):
        from salaah.filmsheet import tinted
        from salaah.qt import QtGui, QtCore
        QtGui.QGuiApplication.instance() or QtGui.QGuiApplication([])
        src = QtGui.QPixmap(4, 4)
        src.fill(QtCore.Qt.GlobalColor.transparent)
        p = QtGui.QPainter(src)
        p.fillRect(0, 0, 2, 4, QtGui.QColor("white"))
        p.end()
        out = tinted(src, "#20463F").toImage()
        self.assertEqual("#20463f", QtGui.QColor.fromRgba(out.pixel(0, 0)).name())
        self.assertEqual(255, QtGui.QColor.fromRgba(out.pixel(0, 0)).alpha())
        self.assertEqual(0, QtGui.QColor.fromRgba(out.pixel(3, 0)).alpha())
        self.assertTrue(tinted(QtGui.QPixmap(), "red").isNull())


class TheExactSizeMenusOf310Test(unittest.TestCase):
    def test_the_exact_size_twin_is_named_after_the_menu_film(self):
        from salaah.filmsheet import exact_twin
        self.assertEqual("menu-transparent-1848x1008.webp", exact_twin(Path("x/menu.gif")).name)
        self.assertEqual("menu-transparent-1848x1008-black.webp",
                         exact_twin(Path("x/menu.gif"), black=True).name)

    def test_the_exact_size_films_are_exactly_the_size_they_are_shown_at_and_keep_the_words_clear(self):
        import json
        from PIL import Image
        import numpy as np
        k = 1848 / 1980
        for menu in ("knowledge-menu", "duas-menu", "hadith-menu", "children"):
            tiles = json.loads((ASSETS / menu / "menu.json").read_text())["tiles"]
            words = {lang: np.array(Image.open(ASSETS / menu / "words" / f"{lang}.png")
                                    .convert("RGBA").resize((1848, 1008)))[..., 3] for lang in ("en", "ar")}
            for name in ("menu-transparent-1848x1008.webp", "menu-transparent-1848x1008-black.webp"):
                with Image.open(ASSETS / menu / name) as film:
                    self.assertEqual((1848, 1008), film.size, name)
                    self.assertEqual(36, film.n_frames)
                    film.seek(0)
                    art = np.array(film.convert("RGBA"))[..., 3]
                for tile, (l, t, r, b) in tiles.items():
                    if tile.startswith("spare"):
                        continue
                    l, t, r, b = (round(v * k) for v in (l, t, r, b))
                    ring = 14
                    inside = art[t + ring:b - ring, l + ring:r - ring] > 40
                    for lang, w in words.items():
                        spelled = w[t + ring:b - ring, l + ring:r - ring] > 60
                        with self.subTest(menu=menu, film=name, tile=tile, lang=lang):
                            self.assertLess(int((inside & spelled).sum()), 60, "art runs into the words")


class TheTileFilmsOf311Test(unittest.TestCase):
    """3.11: every menu tile has a small film of its own, in a light set and a black set."""

    MENUS = ("knowledge-menu", "duas-menu", "hadith-menu", "children", "knowledge")

    def tiles(self, menu):
        import json
        described = json.loads((ASSETS / menu / "menu.json").read_text())
        k = 1.0 if menu == "knowledge" else 1848 / 1980
        out = {}
        for name, (l, t, r, b) in described["tiles"].items():
            if name.startswith("spare"):
                continue
            out[name] = (max(1, int((r - l) * k)), max(1, int((b - t) * k)))
        return out

    def test_every_tile_has_both_films_the_size_of_its_box_with_clear_corners(self):
        from PIL import Image
        from salaah.filmsheet import tile_path
        for menu in self.MENUS:
            for name, (w, h) in self.tiles(menu).items():
                for black in (False, True):
                    path = tile_path(ASSETS / menu, name, black)
                    self.assertTrue(path.is_file(), path)
                    with Image.open(path) as film:
                        self.assertLessEqual(abs(film.size[0] - w), 2, f"{path} {film.size} vs {(w, h)}")
                        self.assertLessEqual(abs(film.size[1] - h), 2, f"{path} {film.size} vs {(w, h)}")
                        self.assertGreaterEqual(film.n_frames, 2, path)
                        film.seek(0)
                        self.assertEqual(0, film.convert("RGBA").getpixel((0, 0))[3], f"{path}: corner")

    def test_a_tile_film_is_named_after_its_tile(self):
        from salaah.filmsheet import tile_path
        self.assertEqual("quran.webp", tile_path(Path("m"), "quran").name)
        self.assertEqual("quran-black.webp", tile_path(Path("m"), "quran", True).name)
        self.assertEqual("tiles", tile_path(Path("m"), "quran").parent.name)

    def test_the_tile_films_do_not_blow_the_update_budget(self):
        total = sum(f.stat().st_size for m in self.MENUS for f in (ASSETS / m / "tiles").glob("*.webp"))
        # 3.17: 32MB, up from 20. The line-art sets (-mono, -mono-white) are 6.1MB of the 21MB;
        # the whole release is about 650MB against a 1GiB cap, so this still guards a runaway.
        self.assertLess(total, 32 * 1024 * 1024, total)

