"""The family: who is here, "Who prayed?", a child's own page, and the parents' page. salaah/family.py, salaah/family_ui.py"""
import json
import os
import sys
import tempfile
import time
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6 import QtTest                                                  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from salaah import family as F, family_ui as U, pin, theme                # noqa: E402
from salaah.buttons import LOUDER, NEXT, QUIETER                          # noqa: E402
from salaah.challenge_ui import seal                                      # noqa: E402
from salaah.content import available_packs, load                          # noqa: E402
from salaah.main import ASSETS                                            # noqa: E402
from salaah.qt import QtCore, QtGui, QtWidgets, Qt                # noqa: E402
from salaah.settings import Settings                                      # noqa: E402
from salaah.ui import MainWindow                                          # noqa: E402
from test_settings_tidied import shut                                     # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
PACKS = ASSETS / "content" / "packs"
DAY = "2027-01-02"


class Kept(unittest.TestCase):
    def setUp(self): self.s = Settings(); self.f = F.Family(self.s)

    def four(self): return [self.f.add(n, p, F.COLOURS[k]) for k, (n, p) in enumerate((("Dad", "dad"), ("Mum", "mum"), ("Ahmad", "boy"), ("Maryam", "girl")))]

    def test_the_picture_says_what_kind_of_account_it_is(self):
        self.four(); self.assertEqual(["Ahmad", "Maryam"], [p["name"] for p in self.f.children]); self.assertEqual(["Dad", "Mum"], [p["name"] for p in self.f.adults])

    def test_six_and_no_more_and_each_has_a_ring_of_its_own(self):
        for n in range(6): self.assertIsNotNone(self.f.add(str(n), "boy", self.f.next_colour()))
        self.assertIsNone(self.f.add("7", "boy", self.f.next_colour())); self.assertEqual(6, len({p["colour"] for p in self.f.people}))

    def test_nobody_is_ever_given_what_was_somebody_elses(self):
        *_, girl = self.four(); self.f.mark(girl["id"], "fajr", DAY); self.f.remove(girl["id"]); self.assertEqual(set(), self.f.prayed(girl["id"], DAY))
        again = F.Family(Settings(family=json.loads(json.dumps(self.s.family)))); self.assertNotEqual(girl["id"], again.add("New", "girl", F.COLOURS[0])["id"])

    def test_lamps_are_lit_and_put_out(self):
        _, _, boy, _ = self.four(); self.f.mark(boy["id"], "isha", DAY); self.f.mark(boy["id"], "fajr", DAY); self.f.mark(boy["id"], "nonsense", DAY); self.assertEqual({"fajr", "isha"}, self.f.prayed(boy["id"], DAY))
        self.f.mark(boy["id"], "isha", DAY, False); self.assertEqual({"fajr"}, self.f.prayed(boy["id"], DAY)); self.f.mark("p99", "fajr", DAY); self.assertNotIn("p99", self.s.family["prayed"])

    def test_time_adds_up_for_a_child_and_is_not_kept_for_an_adult(self):
        dad, _, boy, _ = self.four(); self.f.spend(boy["id"], 90, DAY); self.f.spend(boy["id"], 30, "2027-01-01"); self.f.spend(dad["id"], 90, DAY)
        w = self.f.week(DAY); self.assertEqual((90, 120, 120), (self.f.spent(boy["id"], w[:1]), self.f.spent(boy["id"], w), self.f.total(boy["id"]))); self.assertEqual((0, 0), (self.f.spent(dad["id"], w), self.f.total(dad["id"])))

    def test_a_week_is_kept_for_a_child_and_today_for_an_adult_and_the_total_stays(self):
        dad, _, boy, _ = self.four(); days = [(datetime(2027, 1, 2) - timedelta(days=n)).strftime("%Y-%m-%d") for n in range(10)]
        for d in days: [self.f.mark(p["id"], "asr", d) for p in (dad, boy)]; self.f.spend(boy["id"], 60, d)
        self.f.mark(boy["id"], "asr", "2027-01-05"); self.f.let_go_of_old_days(DAY)          # a clock that starts behind the time
        self.assertEqual(set(days[:7]) | {"2027-01-05"}, set(self.s.family["prayed"][boy["id"]])); self.assertEqual({DAY}, set(self.s.family["prayed"][dad["id"]])); self.assertEqual(600, self.f.total(boy["id"]))

    def test_a_child_made_an_adult_leaves_nothing_behind(self):
        _, _, boy, _ = self.four(); self.f.mark(boy["id"], "asr", DAY); self.f.spend(boy["id"], 60, DAY); self.f.change(boy["id"], "Ahmad", "dad", F.COLOURS[0]); self.assertEqual((set(), 0.), (self.f.prayed(boy["id"], DAY), self.f.total(boy["id"])))

    def test_it_comes_back_as_it_was_after_the_mat_is_switched_off(self):
        _, _, boy, _ = self.four(); self.f.mark(boy["id"], "asr", DAY); self.f.spend(boy["id"], 61, DAY)
        with tempfile.TemporaryDirectory() as d:
            at = Path(d) / "s.json"; self.s.save(at); again = F.Family(Settings.load(at))
        self.assertEqual([p["name"] for p in self.f.people], [p["name"] for p in again.people]); self.assertEqual({"asr"}, again.prayed(boy["id"], DAY)); self.assertEqual(61, again.total(boy["id"]))

    def test_a_file_that_is_wrong_never_stops_the_mat(self):
        good = {"id": "p1", "name": "A", "picture": "boy", "colour": F.COLOURS[0]}
        for bad in (None, [], "x", {"people": 3}, {"people": [1, {}, {"id": "p1"}, good, good, {**good, "id": "p2", "picture": "cat"}], "prayed": 4, "spent": {"p1": {"not a day": 3, DAY: -4}}, "total": {"p1": "lots"}},
                    {"people": [good], "prayed": {"p1": {DAY: 7, "2027-13-40": ["asr"], "2027-01-01": ["asr", "lunch", None]}}, "last": "x"}):
            with self.subTest(bad=bad):
                f = F.Family(Settings(family=bad)); self.assertLessEqual(len(f.people), 1); f.let_go_of_old_days(DAY); f.prayed("p1", DAY); self.assertEqual(0., f.total("p1")); self.assertIsNotNone(f.add("B", "girl", F.COLOURS[1]))

    def test_when_the_pin_goes_the_records_go_and_the_people_stay(self):
        _, _, boy, _ = self.four(); self.s.parent_pin = seal("1234"); self.f.mark(boy["id"], "asr", DAY); self.f.spend(boy["id"], 60, DAY); pin.forget(self.s)
        self.assertEqual(4, len(self.f.people)); self.assertEqual((set(), 0.), (self.f.prayed(boy["id"], DAY), self.f.total(boy["id"]))); self.f.mark(boy["id"], "asr", DAY); self.assertEqual({"asr"}, self.f.prayed(boy["id"], DAY))


class Words(unittest.TestCase):
    def test_every_language_has_them_all_and_none_says_missed(self):
        pack = {p.parent.name: {k: v for k, v in json.loads(p.read_text(encoding="utf-8"))["ui"].items() if k.startswith("family.")} for p in PACKS.glob("*/pack.json")}
        self.assertEqual({}, pack.pop("ar")); self.assertGreater(len(pack["en"]), 20)
        for lang, words in pack.items():
            self.assertEqual(set(pack["en"]), set(words), lang)
            for k, v in words.items():
                self.assertTrue(v.strip(), k)
                for hole in ("{name}", "{prayer}"): self.assertEqual(hole in pack["en"][k], hole in v, (lang, k))
        for v in pack["en"].values(): self.assertNotRegex(v.lower(), r"\b(miss|missed|late|fail|point|streak|score|reward)")

    def test_the_four_pictures(self):
        for n in F.PICTURES:
            i = QtGui.QImage(str(ASSETS / "family" / f"{n}.png")); self.assertEqual((480, 480), (i.width(), i.height())); self.assertTrue(i.hasAlphaChannel())
            self.assertLess(i.pixelColor(240, 200).alpha(), 8, f"{n}: something is drawn where the face is")


class Mat(unittest.TestCase):
    NOW = datetime(2027, 1, 2, 15, 0)           # Asr in Bury

    def setUp(self):
        self.addCleanup(theme.set_mode, theme.mode()); outer = self

        class Clock(datetime):
            @classmethod
            def now(cls, tz=None): return outer.NOW
        patch = mock.patch.object(U, "datetime", Clock); patch.start(); self.addCleanup(patch.stop)

    def mat(self, family=True, side=True, size=(1920, 1200), pin="1234", **s):
        w = MainWindow(load(ASSETS), available_packs(ASSETS), Settings(**{"theme": "colour", "place": "Bury", "parent_pin": seal(pin) if pin else "", **s}), scale=1.0, save_settings=False, aspect=None, side=side)
        self.addCleanup(shut, w); w.resize(*size); w.show(); self.wait()
        if family:
            for k, (n, p) in enumerate((("Dad", "dad"), ("Mum", "mum"), ("Ahmad", "boy"), ("Maryam", "girl"))): w.family.family.add(n, p, F.COLOURS[k])
            w.family.refresh(); self.wait()
        return w

    def wait(self, n=6): [APP.processEvents() for _ in range(n)]
    def lamps(self, w, who): return w.family.family.prayed(who, w.family.today())

    # ---- the home page ----
    def test_a_mat_with_no_family_looks_as_it_did(self):
        w = self.mat(family=False); self.assertFalse(w.family.faces.isVisible()); self.assertFalse(w.family.ask_who(("dhuhr", "farz")))

    def test_touching_a_picture_says_who_is_here_and_again_says_nobody(self):
        w = self.mat(); faces = w.family.faces; self.assertTrue(faces.isVisible()); faces.grab(); box = next(s[0] for s in faces.spots if s[2] == "p3")
        for want in ("p3", None, "p3"): QtTest.QTest.mouseClick(faces, Qt.MouseButton.LeftButton, pos=box.center().toPoint()); self.assertEqual(want, w.family.here); self.assertIs(w.welcome, w.stack.currentWidget())
        faces.grab(); self.assertIn("mine", [s[2] for s in faces.spots])

    def test_a_touch_beside_the_pictures_still_goes_in(self):
        w = self.mat(); w.family.faces.grab(); went = []; w.welcome.chosen.connect(went.append); QtTest.QTest.mouseClick(w.family.faces, Qt.MouseButton.LeftButton, pos=QtCore.QPoint(3, 3)); self.assertEqual(1, len(went))

    def test_they_keep_clear_of_the_kaaba_the_times_and_the_foot(self):
        for size in ((1920, 1200), (1920, 1080), (1280, 800)):
            with self.subTest(size=size):
                w = self.mat(size=size); d, box = w.welcome, w.family.faces.geometry(); film = d.film_box(); self.assertGreater(box.left(), film.left() + film.width() * .68); self.assertLess(box.right(), d.width()); self.assertFalse(QtCore.QRectF(box).intersects(d.times_box())); self.assertGreater(box.top(), d.strip_height())

    # ---- "Who prayed?" ----
    def test_it_is_asked_after_the_fardh_and_not_after_a_sunnah_or_before_its_time(self):
        w = self.mat()
        for done in (None, ("dhuhr", "sunnah"), ("isha", "farz"), ("taraweeh", "farz")): self.assertFalse(w.family.ask_who(done), done)
        self.assertTrue(w.family.ask_who(("dhuhr", "farz"))); self.assertIs(w.end_box, w.notice); w.notice.accept()

    def test_everybody_touched_gets_their_lamp(self):
        w = self.mat(); w.family.ask_who(("dhuhr", "farz")); [w.family.row.press(p) for p in ("p1", "p3", "p4", "p4")]; self.assertEqual(set(), self.lamps(w, "p3")); w.notice.accept(); self.wait()
        self.assertEqual([{"dhuhr"}, set(), {"dhuhr"}, set()], [self.lamps(w, f"p{n}") for n in (1, 2, 3, 4)]); self.assertIsNone(w.notice); self.assertIsNone(w.family.box)
        w.family.ask_who(("dhuhr", "farz")); self.assertEqual({"p1", "p3"}, w.family.row.ticked); w.family.row.press("p3"); w.notice.reject(); self.assertEqual(set(), self.lamps(w, "p3"))

    def test_whoever_is_here_is_ticked_in_that_prayers_own_time_and_not_out_of_it(self):
        w = self.mat(); w.family.choose("p3")
        for prayer, want in (("asr", {"p3"}), ("fajr", set())): w.family.ask_who((prayer, "farz")); self.assertEqual(want, w.family.row.ticked); w.notice.accept(); self.wait()
        self.assertEqual({"asr"}, self.lamps(w, "p3"))

    def test_the_ring_answers_it(self):
        w = self.mat(); v = w.settings.volume; w.family.ask_who(("dhuhr", "farz")); [w.on_button(a) for a in (LOUDER, LOUDER, LOUDER, NEXT, QUIETER, NEXT, LOUDER, LOUDER)]; self.assertEqual({"p3", "p2"}, w.family.row.ticked); self.assertEqual(v, w.settings.volume)
        w.on_button(LOUDER); w.on_button(NEXT); self.wait(); self.assertIsNone(w.notice); self.assertEqual({"dhuhr"}, self.lamps(w, "p2")); self.assertFalse(w.family.ring(LOUDER))

    def test_left_alone_it_goes_by_itself_so_the_mat_can_sleep(self):
        with mock.patch.object(U, "ASK_FOR", 60): w = self.mat(); w.family.ask_who(("dhuhr", "farz")); w.family.row.press("p3"); QtTest.QTest.qWait(200)
        self.assertIsNone(w.notice); self.assertEqual({"dhuhr"}, self.lamps(w, "p3"))

    def test_a_whole_prayer_ends_on_it_and_then_on_the_prayers_own_page(self):
        w = self.mat(); w.open_prayer("asr"); farz = next(e for e in w.school.prayers["asr"] if e.kind == "farz"); w.rooms.began("asr", farz); w.session = mock.Mock(finished=True, position=0)
        with mock.patch.object(w, "stop") as stop: w.end_of_salaah(); self.assertIsNotNone(w.family.row); w.family.row.press("p4"); w.end_box.accept(); self.wait(); self.assertEqual(1, stop.call_count)
        w.session = None; self.assertEqual({"asr"}, self.lamps(w, "p4"))

    def begun(self, w, prayer, kind="farz"): w.settings.recitation = False; w.start(prayer, next(e for e in w.school.prayers[prayer] if e.kind == kind)); return w.session

    def at(self, w, step): s = w.session; s.position = next(i for i, p in enumerate(s.pages) if p.ref.step_id == step); w.refresh()

    def test_leaving_after_the_salaam_has_still_prayed_and_before_it_has_not(self):
        w = self.mat(); self.begun(w, "asr"); w.session.position = len(w.session.pages) // 2; w.stop(); self.wait(); self.assertIsNone(w.notice)
        self.begun(w, "asr"); self.at(w, "ayat_kursi"); w.stop(); self.wait(); self.assertIsNotNone(w.family.row); self.assertIs(w.pick, w.stack.currentWidget()); w.family.row.press("p3"); w.notice.accept(); self.wait(); self.assertEqual({"asr"}, self.lamps(w, "p3")); self.assertIs(w.pick, w.stack.currentWidget())
        self.begun(w, "asr"); w.session.position = len(w.session.pages) - 1; w.session.next(); w.refresh(); w.go_home(); self.wait(); self.assertIsNotNone(w.notice); w.notice.accept()
        self.begun(w, "asr", "sunnah"); w.session.position = len(w.session.pages) - 1; w.stop(); self.wait(); self.assertIsNone(w.notice)

    def test_walking_away_from_the_beads_is_marked_for_whoever_is_here(self):
        w = self.mat(); w.family.choose("p3"); self.begun(w, "asr"); self.at(w, "ayat_kursi"); w.sleep(); self.wait(); self.assertEqual({"asr"}, self.lamps(w, "p3")); self.assertIsNone(w.notice); w.wake()
        w = self.mat(); w.family.choose("p4"); self.begun(w, "asr"); w.sleep(); self.wait(); self.assertEqual(set(), self.lamps(w, "p4")); w.wake()

    def test_all_the_beads_and_the_tahlil_and_then_it_is_asked(self):
        w = self.mat(); self.begun(w, "asr"); s = w.session; s.position = len(s.pages) - 1; s.next(); w.refresh(); n = 0
        while w.notice is None and n < 200: n += 1; w.count_dhikr(); self.wait(2)
        QtTest.QTest.qWait(100); self.assertIsNotNone(w.family.row); self.assertEqual(w.end_box, w.notice); w.notice.accept(); self.wait(); self.assertIsNone(w.session)

    def test_the_box_is_on_the_screen_with_six(self):
        w = self.mat(); [w.family.family.add(n, "boy", F.COLOURS[5]) for n in ("Yusuf", "Abdurrahmaan")]; w.family.ask_who(("dhuhr", "farz")); self.wait(); self.assertLessEqual(w.family.row.geometry().right(), w.notice.width()); self.assertLess(w.notice.width(), 1920); w.notice.accept()

    # ---- the time ----
    def spend(self, w, seconds, quiet=0.):
        now = time.monotonic(); w.stirred = now - quiet; w.family.last = now - seconds; w.family.count()

    def test_time_runs_for_the_child_who_is_here_and_for_nobody_else(self):
        w = self.mat(); f = w.family.family; self.spend(w, 20); self.assertEqual(0, f.total("p3")); w.family.choose("p3"); self.spend(w, 20); self.assertAlmostEqual(20, f.total("p3"), delta=1)
        w.family.choose("p4"); self.spend(w, 20); self.assertAlmostEqual(20, f.total("p4"), delta=1); self.assertAlmostEqual(20, f.total("p3"), delta=1); self.spend(w, 9000); self.assertLess(f.total("p4"), 90)

    def test_it_stops_when_nobody_is_there_and_goes_on_while_they_listen(self):
        w = self.mat(); w.family.choose("p3"); self.spend(w, 20, quiet=400); self.assertLess(w.family.family.total("p3"), 1)
        with mock.patch.object(w, "something_is_sounding", return_value=True): self.spend(w, 20, quiet=400)
        self.assertAlmostEqual(20, w.family.family.total("p3"), delta=1)

    def test_asleep_it_is_everybodys_again(self):
        w = self.mat(); w.family.choose("p3"); w.sleep(); self.assertIsNone(w.family.here); self.assertFalse(w.family.timer.isActive()); w.wake(); self.assertIsNone(w.family.here)
        w.family.choose("p3"); w.go_back_to_the_front_door(); self.assertIsNone(w.family.here)

    def test_it_is_kept_when_the_mat_is_switched_off(self):
        w = self.mat(); w.family.choose("p3"); w.stirred = time.monotonic(); w.family.last -= 20
        with mock.patch.object(w, "persist") as save: w.shutdown(); self.assertTrue(save.called)
        self.assertAlmostEqual(20, w.family.family.total("p3"), delta=1)

    def test_the_plain_end_of_salaah_goes_by_itself_too(self):
        from salaah import ui
        with mock.patch.object(ui, "ASK_FOR", 60): w = self.mat(family=False); w.session = mock.Mock(finished=True, position=0); w.end_of_salaah(); self.assertIsNotNone(w.notice); w.session = None; QtTest.QTest.qWait(200)
        self.assertIsNone(w.notice)

    def test_the_card_is_not_written_to_at_every_look(self):
        w = self.mat(); w.family.choose("p3")
        with mock.patch.object(w, "persist") as save: [self.spend(w, 20) for _ in range(10)]; self.assertEqual(0, save.call_count); [self.spend(w, 20) for _ in range(6)]; self.assertEqual(1, save.call_count)

    # ---- the pages ----
    def test_a_child_lights_todays_and_yesterdays_lamps_and_no_others(self):
        w = self.mat(); w.family.choose("p3"); w.family.show("mine"); s = w.family.sheet; s.grab(); names = {x[2] for x in s.spots}; self.assertIn("isha 1", names); self.assertIn("asr 0", names); self.assertNotIn("maghrib 0", names); self.assertNotIn("asr 2", names)
        s.press("fajr 0"); self.assertEqual({"fajr"}, self.lamps(w, "p3")); s.press("fajr 0"); self.assertEqual(set(), self.lamps(w, "p3")); s.press("isha 1"); self.assertEqual({"isha"}, w.family.family.prayed("p3", "2027-01-01"))

    def test_an_adults_page_is_today_and_nothing_else(self):
        w = self.mat(); w.family.choose("p2"); w.family.show("mine"); s = w.family.sheet; s.grab(); self.assertEqual({"fajr 0", "dhuhr 0", "asr 0", "back"}, {x[2] for x in s.spots})

    def test_the_parents_page_has_the_children_and_nothing_about_the_grown_ups(self):
        w = self.mat(); w.family.show("board"); s = w.family.sheet; carded = []
        with mock.patch.object(s, "card", side_effect=lambda p, x, y, a, b, person, **k: carded.append(person["name"])): s.grab()
        self.assertEqual({"Ahmad", "Maryam"}, set(carded))

    def test_it_is_behind_the_pin_and_a_mat_without_one_chooses_it_first(self):
        w = self.mat(); w.family.open_board(); self.assertIsNone(w.family.page); w.online_box.pin("9999"); self.assertIsNone(w.family.page); w.online_box.pin("1234"); self.assertIs(w.family.page, w.stack.currentWidget())
        w.go_home(); w.family.open_board(); self.assertEqual("enter", w.online_box.page); w.online_box.reject()
        w = self.mat(pin=""); w.family.open_board(); b = w.online_box; self.assertEqual("new", b.page); self.assertIn("parents", b.said.text()); b.pin("1111"); self.assertIsNone(w.family.page); b.pin("1111"); self.assertTrue(w.settings.parent_pin); self.assertIs(w.family.page, w.stack.currentWidget())

    def test_turning_the_pin_off_says_what_goes_with_it(self):
        from salaah.challenge_ui import GrownUps
        w = self.mat(); w.family.touch("p3", "asr", w.family.today(), True); b = GrownUps(w, w.px, manage=True); b.pin("1234"); b.turn_to("off"); self.assertIn("lamps", b.said.text()); b.turn_off(); self.assertEqual(set(), self.lamps(w, "p3")); b.reject()
        w = self.mat(family=False); b = GrownUps(w, w.px, manage=True); b.pin("1234"); b.turn_to("off"); self.assertNotIn("lamps", b.said.text()); b.reject()

    def test_somebody_is_added_changed_and_removed(self):
        w = self.mat(family=False); h = w.family; h.edit(None); self.assertTrue(h.keys.shifted); [h.keys.typed.emit(c) for c in " Zaynab"]; h.sheet.press("girl"); h.sheet.press(F.COLOURS[4]); h.sheet.press("save")
        self.assertEqual([("Zaynab", "girl", F.COLOURS[4])], [(p["name"], p["picture"], p["colour"]) for p in h.family.people]); self.assertEqual("board", h.sheet.kind); self.assertTrue(h.faces.isVisibleTo(w.welcome))
        h.sheet.press("edit p1"); h.keys.rubbed_out.emit(); h.sheet.press("cancel"); self.assertEqual("Zaynab", h.family.people[0]["name"]); h.sheet.press("edit p1"); h.sheet.press("remove"); w.notice.reject(); self.assertEqual(1, len(h.family.people)); self.wait(); h.sheet.press("remove"); w.notice.accept(); self.wait(); self.assertEqual([], h.family.people)
        h.edit(None); h.sheet.press("mum"); h.sheet.press("save"); self.assertEqual("Mum", h.family.people[0]["name"])

    def test_a_name_as_long_as_it_may_be_fits_everywhere(self):
        w = self.mat(family=False); [w.family.family.add("W" * 12, p, c) for p, c in zip(("boy", "girl", "boy", "girl", "boy", "dad"), F.COLOURS)]; w.family.refresh(); w.family.choose("p1")
        for kind in ("mine", "board"): w.family.show(kind); self.wait(); w.family.sheet.grab(); self.assertTrue(w.family.sheet.spots)

    def test_every_page_in_every_language_theme_and_shape(self):
        for lang, look, size, side in (("ur", "night", (1920, 1200), True), ("ar", "colour", (1920, 1080), False), ("bn", "colour", (1280, 800), True), ("zh", "night", (1920, 1200), True)):
            with self.subTest(lang=lang):
                w = self.mat(lang=lang, theme=look, size=size, side=side); w.family.choose("p3"); w.welcome.grab()
                for kind in ("mine", "board"):
                    w.family.show(kind); self.wait(); s = w.family.sheet; s.grab(); boxes = [b for b, _, n in s.spots]; self.assertTrue(all(s.rect().adjusted(-1, -1, 1, 1).contains(b.toAlignedRect()) for b in boxes))
                w.family.edit("p3"); self.wait(); w.family.sheet.grab(); self.assertEqual(w.height(), w.family.page.height())

    def test_settings_still_fits_without_scrolling(self):
        for lang in ("en", "ru", "pt", "ur", "bn"):
            w = self.mat(family=False, lang=lang); w.open_settings(); self.wait(); self.assertEqual(0, w.settings_scroll.verticalScrollBar().maximum(), lang)
            for b in (w.about_button, w.family_button, w.pin_button): self.assertGreaterEqual(b.width(), b.fontMetrics().horizontalAdvance(b.text()) + 8, (lang, b.text()))

    def test_the_screens_made_again_have_it_again(self):
        w = self.mat(); w.family.show("board"); w.rebuild(); self.wait(); self.assertIsNone(w.family.page); self.assertTrue(w.family.faces.isVisibleTo(w.welcome)); w.family.show("board"); w.family.sheet.grab()

    def test_on_a_day_of_its_own_they_leave_the_mark_alone(self):
        w = self.mat(); door = w.welcome
        with mock.patch.object(type(door), "special", new_callable=mock.PropertyMock, return_value=True):
            for who in (None, "p3"):
                w.family.here = who; w.family.faces.place(); box = w.family.faces.geometry(); self.assertLess(box.right(), door.width() * .36); self.assertGreater(box.top(), door.height() * .7); w.family.faces.grab(); self.assertEqual(bool(who), "mine" in [s[2] for s in w.family.faces.spots])
        w.family.here = None


if __name__ == "__main__":
    unittest.main()
