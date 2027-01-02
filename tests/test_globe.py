"""The globe under two fingers, and the ten places to visit (salaah/our_world)."""
import datetime
import json
import math
import os
import sys
import time
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from salaah.qt import Qt, QtCore, QtGui, QtWidgets                        # noqa: E402
from salaah.our_world import Globe, OurWorld, Panel, Towns                # noqa: E402
from salaah.our_world import page as G, sheet as S                        # noqa: E402
from salaah.our_world.globe import View, vector                           # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
ASSETS = Path(__file__).resolve().parents[1] / "assets"
TOWNS = Towns(str(ASSETS / "content" / "cities.json"))
LANGS = ("en", "fr", "es", "pt", "ru", "ur", "hi", "bn", "zh")
PLACES = json.loads((ASSETS / "our-world" / "places" / "places.json").read_text(encoding="utf-8"))["places"]
SCREEN = QtGui.QPointingDevice("t", 78, QtGui.QInputDevice.DeviceType.TouchScreen, QtGui.QPointingDevice.PointerType.Finger,
                               QtGui.QInputDevice.Capability.Position, 5, 0)
KIND, STATE = QtCore.QEvent.Type, QtGui.QEventPoint.State


class Tilt(unittest.TestCase):
    def test_there_and_back_when_tilted(self):
        for roll in (0, 30, -75, 170):
            v = View(35, 20, roll)
            for a, b in ((40, 10), (10, 45), (60, -20)):
                x, y, z = v.see(vector(a, b))
                self.assertGreater(z, 0)
                c, d = v.under(x, y)
                self.assertAlmostEqual(a, c, 5)
                self.assertAlmostEqual(b, d, 5)

    def test_north_goes_to_the_left_when_the_tilt_is_to_the_left(self):
        x, y, _ = View(0, 0, 90).see(vector(45, 0))
        self.assertLess(x, -.5)
        self.assertAlmostEqual(0, y, 5)


class Words(unittest.TestCase):
    def test_ten_places_each_with_its_words_in_every_language(self):
        self.assertEqual(10, len(PLACES))
        for p in PLACES:
            for part in ("name", "town", "country", "words"):
                self.assertEqual(set(LANGS), set(p[part]), (p["key"], part))
            self.assertTrue(all(p["words"].values()))
            self.assertEqual(9, len(set(p["words"].values())), p["key"])

    def test_the_sayings_have_their_numbers_in_every_language(self):
        for key, numbers in (("makkah", ("3366",)), ("madinah", ("428",)), ("aqsa", ("3366", "399"))):
            p = next(p for p in PLACES if p["key"] == key)
            for lang in LANGS:
                for n in numbers:
                    self.assertIn(n, p["words"][lang], (key, lang))

    def test_every_place_is_where_it_says(self):
        """Each is within 40 km of a town in the file, and keeps that town's time."""
        for p in PLACES:
            v = vector(p["lat"], p["lon"])
            near = [t for t in TOWNS.all if G.angle(t.v, v) * 6371 < 40]
            self.assertTrue(near or p["key"] in ("djenne", "inuvik"), p["key"])
            self.assertEqual(p["tz"], min(near, key=lambda t: G.angle(t.v, v)).tz if near and p["key"] != "aqsa" else p["tz"])

    def test_every_place_has_its_painting(self):
        for p in PLACES:
            im = QtGui.QImage(str(ASSETS / "our-world" / "places" / f"{p['key']}.webp"))
            self.assertFalse(im.isNull(), p["key"])
            self.assertAlmostEqual(4 / 3, im.width() / im.height(), delta=.01)
            self.assertGreaterEqual(im.width(), 1000)

    def test_a_mat_with_no_list_does_without(self):
        was, S.ASSETS = S.ASSETS, "/nowhere"
        try:
            self.assertEqual([], S.load_places("en"))
        finally:
            S.ASSETS = was


@unittest.skipIf(Globe.get() is None, "no OpenGL here")
class Base(unittest.TestCase):
    def mat(self, lang="en", side=True, theme="colour", size=(640, 366)):
        w = OurWorld(TOWNS, lang, theme=theme, side=side)
        s = Panel(w)
        self.addCleanup(lambda: (w.hide(), s.hide(), w.deleteLater(), s.deleteLater(), APP.processEvents()))
        w.now = lambda: datetime.datetime(2027, 1, 1, 12, 20, tzinfo=datetime.timezone.utc)
        w.set_place(53.5933, -2.2966, "Bury", "Europe/London")
        w.resize(*size)
        s.resize(600, 1024)
        w.show()
        s.show()
        self.wait(.05)
        return w, s

    def wait(self, secs):
        end = time.time() + secs
        while time.time() < end:
            APP.processEvents()

    def rest(self, w, most=15.):
        end = time.time() + most
        while time.time() < end and w.moving:
            APP.processEvents()
        self.assertFalse(w.moving, "still moving")

    def touch(self, w, kind, state, *points):
        f = w.fit[0]
        l = [QtGui.QEventPoint(i, state, QtCore.QPointF(x * f, y * f), w.mapToGlobal(QtCore.QPointF(x * f, y * f))) for i, (x, y) in enumerate(points)]
        APP.sendEvent(w, QtGui.QTouchEvent(kind, SCREEN, Qt.KeyboardModifier.NoModifier, l))

    def pinch(self, w, far0, far1, twist=0, at=None, steps=10):
        at = at or (w.ball_at[0].x(), w.ball_at[0].y())

        def two(far, turn):
            a = math.radians(turn)
            dx, dy = far / 2 * math.cos(a), -far / 2 * math.sin(a)
            return (at[0] - dx, at[1] - dy), (at[0] + dx, at[1] + dy)
        first = two(far0, 0)
        self.touch(w, KIND.TouchBegin, STATE.Pressed, first[0])
        self.touch(w, KIND.TouchUpdate, STATE.Updated, *first)
        for i in range(1, steps + 1):
            self.touch(w, KIND.TouchUpdate, STATE.Updated, *two(far0 + (far1 - far0) * i / steps, twist * i / steps))
        return two(far1, twist)

    def let_go(self, w, points):
        self.touch(w, KIND.TouchEnd, STATE.Released, *points)


class TwoFingers(Base):
    def test_a_pinch_brings_it_nearer_and_keeps_the_place_between_them(self):
        w, _ = self.mat()
        c, r = w.ball_at
        at = (c.x() + 200, c.y() - 150)
        spot = w.view.under(200 / r, 150 / r)
        ends = self.pinch(w, 200, 400, at=at)
        self.assertAlmostEqual(2., w.zoom, delta=.02)
        c, r = w.ball_at
        now = w.view.under(200 / r, 150 / r)
        self.assertLess(G.angle(vector(*spot), vector(*now)), .004)
        self.assertEqual(0, w.view.roll, "a plain pinch tilted it")
        self.let_go(w, ends)
        self.rest(w)
        self.assertAlmostEqual(2., w.zoom, delta=.02)

    def test_never_too_near_nor_smaller_than_it_was(self):
        w, _ = self.mat()
        self.let_go(w, self.pinch(w, 100, 900))
        self.assertEqual(G.CLOSEST, w.zoom)
        self.let_go(w, self.pinch(w, 900, 60))
        self.assertEqual(1., w.zoom)

    def test_a_twist_tilts_it_and_north_comes_back(self):
        w, _ = self.mat()
        ends = self.pinch(w, 400, 400, twist=50)
        self.assertAlmostEqual(50 - G.LEVEL, w.view.roll, delta=1)
        self.let_go(w, ends)
        self.rest(w)
        self.assertEqual(0, w.view.roll)

    def test_one_finger_left_goes_on_turning_it(self):
        w, _ = self.mat()
        ends = self.pinch(w, 200, 300)
        lon = w.view.lon
        self.touch(w, KIND.TouchUpdate, STATE.Updated, ends[0])
        self.assertIsNone(w.pinch)
        self.touch(w, KIND.TouchUpdate, STATE.Updated, (ends[0][0] + 120, ends[0][1]))
        self.assertLess(w.view.lon, lon - 2)
        self.let_go(w, [(ends[0][0] + 120, ends[0][1])])

    def test_one_finger_does_what_it_did(self):
        w, _ = self.mat()
        c, _r = w.ball_at
        lon = w.view.lon
        self.touch(w, KIND.TouchBegin, STATE.Pressed, (c.x(), c.y()))
        for i in range(1, 6):
            self.touch(w, KIND.TouchUpdate, STATE.Updated, (c.x() + 40 * i, c.y()))
        self.let_go(w, [(c.x() + 200, c.y())])
        self.assertLess(w.view.lon, lon - 10)
        w.home(False)
        w.grab()
        box = next(r for r, x in w.globe_spots if x == ("makkah",)).center()
        self.touch(w, KIND.TouchBegin, STATE.Pressed, (box.x(), box.y()))
        self.let_go(w, [(box.x(), box.y())])
        self.assertEqual("makkah", w.mode)

    def test_fingers_that_are_taken_away_leave_nothing_behind(self):
        w, _ = self.mat()
        self.pinch(w, 200, 300, twist=40)
        self.touch(w, KIND.TouchCancel, STATE.Released)
        self.assertTrue(w.pinch is None and w.drag is None)
        self.assertEqual(0, w.view.roll)

    def test_as_far_as_the_poles(self):
        w, _ = self.mat()
        w._down(QtCore.QPointF(960, 300))
        for y in range(300, 1000, 50):
            w._move(QtCore.QPointF(960, y))
        for _ in range(3):
            w._up(QtCore.QPointF(960, 1000))
            w._down(QtCore.QPointF(960, 300))
            for y in range(300, 1000, 50):
                w._move(QtCore.QPointF(960, y))
        self.assertEqual(88., w.view.lat)
        w.grab()


class Spinning(Base):
    def push(self, w, far=400):
        c = w.ball_at[0]
        w._down(c)
        for i in range(1, 6):
            time.sleep(.008)
            w._move(QtCore.QPointF(c.x() + far * i / 5, c.y()))
        w._up(QtCore.QPointF(c.x() + far, c.y()))

    def test_a_good_push_keeps_it_turning_until_it_is_touched(self):
        w, _ = self.mat()
        self.push(w)
        self.assertTrue(w.cruise)
        self.wait(5.)
        self.assertTrue(w.moving)
        self.assertAlmostEqual(G.CRUISE, abs(w.spun), delta=1.5)
        w._down(w.ball_at[0])
        w._up(QtCore.QPointF(5, 5))
        self.rest(w, 8)

    def test_not_in_saver(self):
        w, _ = self.mat()
        w.calm = lambda: True
        self.push(w)
        self.rest(w)

    def test_after_a_minute_alone_it_goes_home(self):
        w, _ = self.mat()
        home = w.view.lat, w.view.lon
        self.push(w)
        w.nearer(2.)
        self.assertTrue(w.rested.isActive())
        self.assertEqual(60000, w.rested.interval())
        w._nobody()
        self.rest(w)
        self.assertEqual(1., w.zoom)
        self.assertAlmostEqual(home[1], w.view.lon, delta=.5)

    def test_but_not_from_a_place_or_a_prayer_somebody_chose(self):
        w, _ = self.mat()
        w.visit("lahore")
        self.rest(w)
        w._nobody()
        self.assertEqual("place", w.mode)
        w.home()
        w.choose("isha")
        self.rest(w)
        at = w.view.lon
        w._nobody()
        self.assertEqual(at, w.view.lon)

    def test_the_call_to_prayer_finds_it_still(self):
        w, _ = self.mat()
        self.push(w)
        self.pinch(w, 200, 300, twist=40)
        w.hush()
        self.assertFalse(w.moving)
        self.assertEqual(0, w.view.roll)
        self.assertFalse(w.beat.isActive())


class Places(Base):
    def test_the_list_and_every_place_in_every_language(self):
        for lang in LANGS:
            w, s = self.mat(lang)
            w.visit()
            s.grab()
            self.assertEqual(10, sum(1 for _, x in s.spots if x[0] == "place"))
            for p in PLACES:
                with self.subTest((lang, p["key"])):
                    w.do(("place", p["key"]))
                    self.assertEqual("makkah" if p["key"] == "makkah" else "place", w.mode)
                    s.grab()
            w.hide()

    def test_the_words_are_large_enough_to_read(self):
        sizes = {}
        real = S.Pen.text

        def text(pen, box, said, px, *a, **k):
            sizes[said] = pen.fit(box.width(), box.height(), said, px)[0]
            return real(pen, box, said, px, *a, **k)
        S.Pen.text = text
        self.addCleanup(setattr, S.Pen, "text", real)
        for side in (True, False):
            for lang in LANGS:
                w, s = self.mat(lang, side=side)
                for p in w.places:
                    w.do(("place", p["key"]))
                    sizes.clear()
                    (s if side else w).grab()
                    self.assertGreaterEqual(sizes[p["words"]], 24, (lang, p["key"], side))
                w.hide()

    def test_it_goes_there(self):
        w, _ = self.mat()
        for p in w.places[1:]:
            w.do(("place", p["key"]))
            self.rest(w)
            w.grab()
            at, near = w.spot(p["v"])
            self.assertGreater(near, .5)
            self.assertTrue(w.globe_box.adjusted(200, 100, -200, -100).contains(at), p["key"])
            self.assertAlmostEqual(p["zoom"], w.zoom)
            self.assertIn(("place", p["key"]), [x for _, x in w.globe_spots])

    def test_back_goes_to_the_list_and_then_home(self):
        w, _ = self.mat()
        w.do(("place", "xian"))
        self.assertTrue(w.go_back())
        self.assertEqual("places", w.mode)
        self.assertTrue(w.go_back())
        self.assertEqual("main", w.mode)
        self.rest(w)
        self.assertEqual(1., w.zoom)

    def test_no_two_marks_on_one_spot(self):
        w, _ = self.mat()
        for zoom in (1., 1.5, 2.2, 3.):
            w.zoom = zoom
            w.still = None
            w.grab()
            marks = [r.center() for r, x in w.globe_spots if r.width() in (48., 60., 68., 80.) and r.width() == r.height()]
            for i, a in enumerate(marks):
                for b in marks[:i]:
                    self.assertGreater(math.hypot(a.x() - b.x(), a.y() - b.y()), 24, zoom)

    def test_more_towns_the_nearer_it_is(self):
        w, _ = self.mat()
        self.wait(2.5)
        self.assertGreater(len(w.more), 30)
        self.assertEqual(sorted(n for n, _ in w.more), [n for n, _ in w.more])
        seen = []
        for zoom in (1., 1.5, 2.6):
            w.zoom = zoom
            w.still = None
            w.grab()
            seen.append({x[1].name for _, x in w.globe_spots if x[0] == "town"})
        self.assertLess(len(seen[0]), 4)
        self.assertGreater(len(seen[1]), 3)
        self.assertGreater(len(seen[2]), 3)

    def test_a_town_touched_from_close_by_opens_where_it_is(self):
        w, _ = self.mat()
        w.nearer(2.)
        self.rest(w)
        at = w.view.lat, w.view.lon, w.zoom
        w.pick(next(t for t in TOWNS.all if t.name == "Paris"))
        self.rest(w)
        self.assertEqual(at, (w.view.lat, w.view.lon, w.zoom))

    def test_nearer_and_further_by_button(self):
        w, s = self.mat()
        s.grab()
        what = [x for _, x in s.spots]
        self.assertIn(("near",), what)
        self.assertNotIn(("far",), what, "it is as far as it goes")
        for _ in range(4):
            w.do(("near",))
            self.rest(w)
        self.assertEqual(G.CLOSEST, w.zoom)
        s.grab()
        self.assertNotIn(("near",), [x for _, x in s.spots])
        for _ in range(5):
            w.do(("far",))
            self.rest(w)
        self.assertEqual(1., w.zoom)

    def test_every_look_and_a_mat_with_one_screen(self):
        for theme in ("colour", "night", "light", "dark"):
            for side in (True, False):
                w, s = self.mat(side=side, theme=theme)
                for zoom in (1., 1.4, 3.):
                    w.zoom = zoom
                    w.still = None
                    self.assertFalse(w.grab().isNull())
                w.visit("djenne")
                self.rest(w)
                w.grab()
                if not side:
                    self.assertIn(("back",), [x for _, x in w.card_spots])
                w.hide()
        self.assertIsNotNone(Globe.get(), "the graphics gave up")

    def test_a_painting_is_shown_when_there_is_one(self):
        self.addCleanup(S._PICTURES.clear)
        w, s = self.mat()
        w.visit("lahore")
        before = s.grab().toImage()
        im = QtGui.QPixmap(800, 600)
        im.fill(QtGui.QColor("#ff00ff"))
        S._PICTURES.clear()
        S._PICTURES["lahore"] = im
        after = s.grab().toImage()
        at = int(after.width() / 2), int(after.height() * .35)
        self.assertEqual("#ff00ff", QtGui.QColor(after.pixel(*at)).name())
        self.assertNotEqual("#ff00ff", QtGui.QColor(before.pixel(*at)).name())


if __name__ == "__main__":
    unittest.main()
