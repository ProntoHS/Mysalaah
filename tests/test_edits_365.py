"""3.65, Harry: the signs in the order ring, Bluetooth, Wi-Fi, battery; the town, its pin and the clock twice as big
where the name is short and smaller where it is long; and the five times moved up so that Isha sits on the line of
the foot of the Kaaba."""
import re
import unittest

from tests.test_banner_364 import APP, Case, MORNING, NIGHT, settle
from salaah import theme
from salaah.battery import Reading
from salaah.qt import QtCore, QtGui, QtWidgets
from salaah.ui import GearButton


def size_of(banner) -> int:
    return int(re.search(r"font-size:(\d+)px", banner.place_label.text()).group(1))


class Strip(Case):
    def mat(self, **s):
        w = self.window(**s)
        w.battery.now = Reading(62, True, 900, 0, (3700,) * 4)
        w.battery.redraw()
        settle()
        return w

    def parts(self, w):
        b = self.banner(w)
        signs = {i.kind: i for i in b.icons}
        mark = next(m for m in w.battery.marks if m.parentWidget() is b)
        return b, signs, mark


class TheOrderOfTheSigns(Strip):
    def test_ring_bluetooth_wifi_battery_then_the_keys(self):
        w = self.mat()
        b, signs, mark = self.parts(w)
        self.assertTrue(mark.isVisible())
        order = [signs["ring"], signs["bluetooth"], signs["wifi"], mark]
        for a, c in zip(order, order[1:]):
            self.assertLess(a.geometry().right(), c.geometry().left() + 1)
        gear = b.findChild(GearButton)
        self.assertTrue(gear.isVisible())
        self.assertLess(mark.geometry().right(), gear.geometry().left() - w.px(20))
        self.assertGreater(signs["ring"].x(), b.now_label.geometry().right())

    def test_arabic_and_urdu_are_the_mirror_of_it(self):
        for lang in ("ur", "ar"):
            with self.subTest(lang):
                w = self.mat(lang=lang)
                b, signs, mark = self.parts(w)
                order = [mark, signs["wifi"], signs["bluetooth"], signs["ring"]]
                for a, c in zip(order, order[1:]):
                    self.assertLess(a.geometry().right(), c.geometry().left() + 1)
                gear = b.findChild(GearButton)
                self.assertGreater(mark.geometry().left(), gear.geometry().right() + w.px(20))
                self.assertLess(signs["ring"].geometry().right(), b.now_label.geometry().left())

    def test_without_a_battery_the_wifi_sign_closes_up_to_the_keys(self):
        with_one = self.mat()
        without = self.window()
        gap = lambda w: (min(k.x() for k in w.banner_powers if k.parentWidget() is self.banner(w))
                         - {i.kind: i for i in self.banner(w).icons}["wifi"].geometry().right())
        self.assertLess(gap(without), gap(with_one) - without.px(80))


class TheTownFitsItself(Strip):
    def fits(self, w, b):
        self.assertFalse(b.place_label.geometry().intersects(b.now_label.geometry()))
        self.assertLessEqual(b.place_label.sizeHint().height(), b.height())

    def test_a_short_name_is_twice_the_size_it_was(self):
        w = self.mat()
        b = self.banner(w)
        self.assertEqual(w.px(72), size_of(b))
        self.fits(w, b)

    def test_the_longer_the_name_the_smaller_and_still_whole(self):
        sizes = []
        for town in ("Bury", "Ashton-under-Lyne", "Newton-le-Willows and Earlestown"):
            for lang in ("en", "ur", "ru"):
                with self.subTest(town=town, lang=lang):
                    w = self.mat(place=town, lang=lang)
                    b = self.banner(w)
                    self.assertNotIn("…", b.place_label.text())
                    self.fits(w, b)
                    if lang == "en":
                        sizes.append(size_of(b))
        self.assertEqual(sorted(sizes, reverse=True), sizes)
        self.assertEqual(3, len(set(sizes)))

    def test_it_is_as_big_as_the_room_allows(self):
        w = self.mat(place="Ashton-under-Lyne")
        b = self.banner(w)
        room_left = b.now_label.x() - b.place_label.geometry().right()
        self.assertLess(room_left, w.px(70))

    def test_a_name_too_long_even_small_is_cut_and_never_tiny(self):
        w = self.mat(place="Llanfairpwllgwyngyllgogerychwyrndrobwllllantysiliogogogoch and district")
        b = self.banner(w)
        self.assertIn("…", b.place_label.text())
        self.assertEqual(w.px(30), size_of(b))
        self.fits(w, b)

    def test_the_pin_goes_with_it(self):
        big, small = self.mat(), self.mat(place="Newton-le-Willows and Earlestown")
        tall = lambda w: self.banner(w).pin.pixmap().height()
        self.assertGreaterEqual(tall(big), big.px(52))
        self.assertAlmostEqual(tall(small) / tall(big), size_of(self.banner(small)) / size_of(self.banner(big)), delta=.08)

    def test_a_change_of_theme_keeps_the_pins_size(self):
        w = self.mat()
        before = self.banner(w).pin.pixmap().size()
        w.redraw_the_pins()
        self.assertEqual(before, self.banner(w).pin.pixmap().size())

    def where(self, label, colour):
        image = label.grab().toImage()
        want = QtGui.QColor(colour)
        xs = [x for x in range(image.width()) for y in range(0, image.height(), 2)
              if sum(abs(a - c) for a, c in zip(image.pixelColor(x, y).getRgb()[:3], want.getRgb()[:3])) < 40]
        self.assertTrue(xs, colour)
        return sum(xs) / len(xs)

    def test_the_pin_stands_beside_the_name_and_not_beside_the_clock(self):
        for lang in ("en", "ur", "ar"):
            for town in ("Bury", "بری"):
                with self.subTest(lang=lang, town=town):
                    w = self.mat(lang=lang, place=town)
                    b = self.banner(w)
                    name = self.where(b.place_label, theme.place_blue())
                    clock = self.where(b.place_label, "white" if theme.palette().dark else theme.palette().ink)
                    pin = b.pin.geometry().center().x() - b.place_label.x()
                    self.assertLess(abs(name - pin), abs(clock - pin))


class TheTimesSitOnTheKaabasLine(Case):
    def kaaba_foot(self, door) -> float:
        """Measured from the picture itself: the lowest row of the Kaaba, above the name."""
        frame = door.now().toImage()
        colour = frame.hasAlphaChannel() and frame.pixelColor(2, 2).alpha() == 0
        inked = lambda c: c.alpha() > 200 if colour else c.lightness() < 120
        h = frame.height()
        low = max(y for y in range(int(h * .35), int(h * .68))
                  if sum(inked(frame.pixelColor(x, y)) for x in range(int(frame.width() * .40), int(frame.width() * .60), 3)) > 10)
        film = door.film_box()
        return film.top() + (low + 1) * film.height() / h

    def test_ishas_figures_stand_on_it(self):
        for mode in ("colour", "light"):
            for lang in ("en", "ur"):
                for tall in (1200, 1080):
                    with self.subTest(mode=mode, lang=lang, tall=tall):
                        w = self.window(theme=mode, lang=lang)
                        w.resize(1920, tall)
                        settle()
                        w.write_the_times(MORNING)          # no green box round any of them
                        door = w.welcome
                        if door.film is not None:
                            door.film.setPaused(True)
                        box = door.times_box()
                        row = box.height() / 5
                        # Isha's figures: at the far end from its name.
                        x = box.x() if lang == "ur" else box.x() + box.width() * .60
                        area = QtCore.QRect(int(x), int(box.bottom() - row), int(box.width() * .40), int(row))
                        with_them = door.grab(area).toImage()
                        rows = door.times_rows
                        door.show_times([])
                        without = door.grab(area).toImage()
                        door.show_times(rows)
                        low = max(y for y in range(with_them.height()) for x in range(with_them.width())
                                  if sum(abs(a - c) for a, c in zip(with_them.pixelColor(x, y).getRgb()[:3],
                                                          without.pixelColor(x, y).getRgb()[:3])) > 150)
                        self.assertAlmostEqual(area.y() + low + 1, self.kaaba_foot(door), delta=door.height() * .005)


if __name__ == "__main__":
    unittest.main()
