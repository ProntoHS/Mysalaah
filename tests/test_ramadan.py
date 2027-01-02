"""The Islamic date, Ramadan and the Eids, and the Prayer times page (3.47).     python3 -m unittest tests.test_ramadan"""
import datetime as dt, json, os, sys, tempfile, unittest
from pathlib import Path
from unittest import mock
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
sys.path[:0] = [os.path.dirname(os.path.dirname(os.path.abspath(__file__))), os.path.dirname(os.path.abspath(__file__))]
from test_settings_tidied import APP, CONTENT, PACKS, settle, shut
from salaah import challenge_ui as C, hijri as H, homeday as HD, prayer_times as P, special as S, theme, timetable as T, ui as U
from salaah.main import ASSETS
from salaah.qt import QtCore, QtGui, QtWidgets, Qt
from salaah.settings import Settings
LANGS = ('en', 'ur', 'bn', 'es', 'fr', 'hi', 'pt', 'ru', 'zh')
D, DAY = dt.date, dt.timedelta(1)
def on(y, m, d, h=12, mi=0): return dt.datetime(y, m, d, h, mi)
BURY = P.Place(53.5933, -2.2966)
def special(**s): s = Settings(**s); return S.Special(s, lambda when: P.times_for(when.date(), BURY, 'hanafi', 0.))

class TheCalendar(unittest.TestCase):
    def test_days_that_are_known(self):
        c = H.Calendar()
        for day, said in ((D(2026, 2, 18), (1447, 9, 1)), (D(2026, 3, 20), (1447, 10, 1)), (D(2026, 5, 27), (1447, 12, 10)), (D(2026, 12, 27), (1448, 7, 18)), (D(2027, 2, 8), (1448, 9, 1)), (D(2027, 3, 9), (1448, 10, 1)), (D(2027, 5, 16), (1448, 12, 10))): self.assertEqual(said, c.on(day))
    def test_the_same_as_the_package_every_day_to_2077(self):
        try: from hijridate import Gregorian
        except ImportError: self.skipTest('hijridate is only for this test')
        c, d = H.Calendar(), H.BEGINS
        while d < H.STARTS[-1]: h = Gregorian(d.year, d.month, d.day).to_hijri(); self.assertEqual((h.year, h.month, h.day), c.on(d)); d += 3*DAY
    def test_months_are_29_or_30_and_the_table_ends(self): self.assertEqual({29, 30}, {(b-a).days for a, b in zip(H.STARTS, H.STARTS[1:])}); self.assertEqual(54*12, len(H.STARTS)-1); self.assertIsNone(H.Calendar().on(D(2090, 1, 1))); self.assertIsNone(H.Calendar().on(D(2020, 1, 1)))
    def test_the_day_begins_at_maghrib(self): c = H.Calendar(); self.assertEqual((1448, 8, 30), c.at(on(2027, 2, 7, 17, 2), dt.time(17, 3))); self.assertEqual((1448, 9, 1), c.at(on(2027, 2, 7, 17, 3), dt.time(17, 3)))
    def test_moved_a_day(self): self.assertEqual((1448, 9, 1), H.Calendar(1).on(D(2027, 2, 9))); self.assertEqual((1448, 9, 2), H.Calendar(-1).on(D(2027, 2, 8))); self.assertEqual(2, H.Calendar(9).shift)
    def test_seen_a_day_later_and_the_month_after_has_29_or_30(self):
        c = H.Calendar(0, {'1448-09': '2027-02-09'}); self.assertEqual((1448, 8, 30), c.on(D(2027, 2, 8))); self.assertEqual((1448, 9, 1), c.on(D(2027, 2, 9))); self.assertIn((c.start(1448, 10)-c.start(1448, 9)).days, (29, 30))
        for d in range(200): self.assertLessEqual(c.on(D(2027, 1, 1)+d*DAY)[2], 30)
    def test_nonsense_in_the_settings(self): self.assertEqual((1448, 9, 1), H.Calendar(0, {'x': 'y', '1448-09': 'nonsense', '1448-10': None}).on(D(2027, 2, 8)))

class Asking(unittest.TestCase):
    def test_from_maghrib_to_maghrib_and_no_other_time(self):
        s = special(); asked = [w for w in (on(2027, 2, 6, 20)+dt.timedelta(minutes=30*n) for n in range(140)) if s.question(w)]; self.assertEqual((on(2027, 2, 7, 17, 30), on(2027, 2, 8, 17)), (asked[0], asked[-1])); self.assertEqual(('ramadan', 1448, 9), s.question(asked[0]))
        n = {s.question(on(2027, 1, 1, h)+d*DAY) for d in range(365) for h in (3, 12, 23)}-{None}; self.assertEqual({'ramadan', 'eid', 'hijjah'}, {q[0] for q in n})
    def test_yes(self): s = special(); self.assertTrue(s.answer(on(2027, 2, 7, 19), True)); self.assertEqual({'1448-09': '2027-02-08'}, s.settings.hijri_seen); self.assertIsNone(s.question(on(2027, 2, 7, 19))); self.assertEqual('ramadan', s.now(on(2027, 2, 7, 19)).kind)
    def test_not_yet_twice(self):
        s = special(); s.answer(on(2027, 2, 7, 19), False); self.assertEqual((1448, 8, 30), s.now(on(2027, 2, 8, 9)).hijri); self.assertEqual('', s.now(on(2027, 2, 8, 9)).kind); self.assertIsNone(s.question(on(2027, 2, 8, 9)))
        self.assertTrue(s.question(on(2027, 2, 8, 18))); s.answer(on(2027, 2, 8, 18), False); self.assertEqual({'1448-09': '2027-02-10'}, s.settings.hijri_seen); self.assertIsNone(s.question(on(2027, 2, 9, 19))); self.assertEqual(1, s.now(on(2027, 2, 10)).hijri[2])
    def test_eid_is_asked_after_29_fasts_whenever_they_began_and_never_after_30(self):
        for late in (0, 1):
            s = special(); 
            if late: s.answer(on(2027, 2, 7, 19), False)
            s.answer(on(2027, 2, 7+late, 19), True); first = D(2027, 2, 8+late); self.assertIsNone(s.question(dt.datetime.combine(first+27*DAY, dt.time(20)))); evening = dt.datetime.combine(first+28*DAY, dt.time(20)); self.assertEqual('eid', s.question(evening)[0])
            y, n = special(hijri_seen=dict(s.settings.hijri_seen)), special(hijri_seen=dict(s.settings.hijri_seen)); y.answer(evening, True); n.answer(evening, False)
            self.assertEqual('eid_fitr', y.now(evening).kind); self.assertEqual(('ramadan', 30), (n.now(evening).kind, n.now(evening).hijri[2])); self.assertEqual('eid_fitr', n.now(evening+DAY+dt.timedelta(hours=2)).kind); self.assertIsNone(n.question(evening+DAY))
    def test_with_nobody_there_it_waits_until_midnight_and_then_follows_the_calendar(self):
        s = special(); self.assertEqual('', s.now(on(2027, 2, 7, 20)).kind); self.assertEqual('ramadan', s.now(on(2027, 2, 8, 0, 30)).kind); self.assertEqual(('ramadan', 30), (s.now(on(2027, 3, 8, 21)).kind, s.now(on(2027, 3, 8, 21)).hijri[2])); self.assertEqual('eid_fitr', s.now(on(2027, 3, 9, 8)).kind)
    def test_switched_off_there_is_the_date_and_nothing_else(self): s = special(special_days=False); n = s.now(on(2027, 2, 12, 17, 30)); self.assertEqual(((1448, 9, 6), '', ''), (n.hijri, n.kind, n.count)); self.assertIsNone(s.question(on(2027, 2, 7, 19))); self.assertFalse(s.answer(on(2027, 2, 7, 19), True))
    def test_old_answers_are_let_go(self): s = special(hijri_seen={'1440-09': '2019-05-06', 'x': '1'}); s.answer(on(2027, 2, 7, 19), True); self.assertEqual(['1448-09'], list(s.settings.hijri_seen))

class TheHour(unittest.TestCase):
    def test_a_day_in_ramadan(self):
        s = special(hijri_seen={'1448-09': '2027-02-08'}); f, m = P.times_for(D(2027, 2, 19), BURY, 'hanafi', 0.)['fajr'], P.times_for(D(2027, 2, 19), BURY, 'hanafi', 0.)['maghrib']
        n = s.now(on(2027, 2, 19, 4)); self.assertEqual(('suhoor', 60+f.minute, True, 12), (n.count, n.minutes, n.taraweeh, n.hijri[2])); self.assertEqual('suhoor_at', s.now(on(2027, 2, 19, 0, 5)).count)
        n = s.now(dt.datetime.combine(D(2027, 2, 19), f)); self.assertEqual(('iftar', False), (n.count, n.taraweeh)); self.assertEqual((m.hour-f.hour)*60+m.minute-f.minute, n.minutes)
        n = s.now(dt.datetime.combine(D(2027, 2, 19), m)-dt.timedelta(minutes=1)); self.assertEqual(('iftar', 1), (n.count, n.minutes)); n = s.now(dt.datetime.combine(D(2027, 2, 19), m)); self.assertEqual(('breaking', 13), (n.count, n.hijri[2]))
        n = s.now(on(2027, 2, 19, 18, 30)); self.assertEqual(('suhoor_at', False), (n.count, n.taraweeh)); self.assertTrue(s.now(on(2027, 2, 19, 20)).taraweeh)
    def test_iftar_is_never_said_before_maghrib_all_month(self):
        s = special(hijri_seen={'1448-09': '2027-02-08', '1448-10': '2027-03-10'})
        for d in range(30):
            day = D(2027, 2, 8)+d*DAY; m = P.times_for(day, BURY, 'hanafi', 0.)['maghrib']; before = s.now(dt.datetime.combine(day, m)-dt.timedelta(seconds=1)); self.assertEqual(('iftar', d+1), (before.count, before.hijri[2])); self.assertEqual('breaking', s.now(dt.datetime.combine(day, m)).count)
    def test_no_iftar_the_night_before_the_first_fast_and_one_after_the_last(self): s = special(hijri_seen={'1448-09': '2027-02-08', '1448-10': '2027-03-10'}); self.assertEqual('suhoor_at', s.now(on(2027, 2, 7, 17, 10)).count); n = s.now(on(2027, 3, 9, 18, 10)); self.assertEqual(('eid_fitr', 'breaking'), (n.kind, n.count)); self.assertEqual('', s.now(on(2027, 3, 9, 20)).count)
    def test_the_other_days(self):
        s = special(hijri_seen={'1448-12': '2027-05-07'})
        for day, kind in ((D(2027, 5, 6), ''), (D(2027, 5, 7), 'hijjah'), (D(2027, 5, 14), 'hijjah'), (D(2027, 5, 15), 'arafah'), (D(2027, 5, 16), 'eid_adha'), (D(2027, 5, 19), 'eid_adha'), (D(2027, 5, 20), ''), (D(2027, 3, 10), '')): self.assertEqual(kind, s.now(dt.datetime.combine(day, dt.time(10))).kind, day)
    def test_a_summer_ramadan_far_north_does_not_fall_over(self):
        s = special()
        for d in range(0, 365, 3):
            for h in range(0, 24, 3): self.assertIsNotNone(s.now(on(2034, 1, 1, h)+d*DAY))

class Clock(dt.datetime):
    at = on(2027, 2, 19, 16, 40)
    @classmethod
    def now(cls, tz=None): return cls.at

class OnTheMat(unittest.TestCase):
    def setUp(self):
        for p in (mock.patch.object(U, 'datetime', Clock), mock.patch.object(T.Timetable, 'kept', staticmethod(lambda *_: None)), mock.patch.object(U, 'look_for_a_sheet', lambda *_: None)): p.start(); self.addCleanup(p.stop)
        import salaah.timesscreen as TS; self.TS = TS
    def mat(self, at, side=True, size=(1920, 1080), **s):
        Clock.at = at; w = U.MainWindow(CONTENT, PACKS, Settings(**{'theme': 'colour', 'place': 'Bury', **s}), scale=size[1]/1080, save_settings=False, aspect=None, side=side); w.resize(*size); w.show(); self.addCleanup(lambda: shut(w))
        if side: w.side.resize(600, 1024); w.side.show()
        w.go_home(); w.tick(); settle(); w.grab(); return w
    def press(self, w, what): box = w.welcome.day.boxes[what]; p = box.center()+QtCore.QPointF(w.welcome.field().topLeft()); w.welcome.mousePressEvent(QtGui.QMouseEvent(QtCore.QEvent.Type.MouseButtonPress, p, p, Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)); settle()
    def test_an_ordinary_day_is_harrys_mark_and_the_date(self): w = self.mat(on(2026, 12, 27, 14)); self.assertFalse(w.welcome.special); self.assertEqual('18 Rajab 1448 - 27/12/2026', w.welcome.date_said); self.assertFalse(w.side.ask.isVisible() or w.side.check.isVisible())
    def test_ramadan_comes_by_itself(self):
        w = self.mat(on(2027, 2, 19, 16, 40)); d = w.welcome.day; self.assertTrue(w.welcome.special); self.assertEqual(('ramadan-dusk', 'iftar'), (d.scene, d.now.count)); self.assertIn('min', HD.big_words(d.words, d.now)); Clock.at = on(2027, 2, 19, 20); w.tick(); self.assertEqual('ramadan-night', d.scene)
    def test_a_touch_anywhere_else_goes_in_as_ever(self): w = self.mat(on(2027, 2, 19, 11)); p = QtCore.QPointF(300, 600); w.welcome.mousePressEvent(QtGui.QMouseEvent(QtCore.QEvent.Type.MouseButtonPress, p, p, Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)); self.assertIs(w.home, w.stack.currentWidget())
    def test_taraweeh_two_at_a_time_and_home_again(self):
        w = self.mat(on(2027, 2, 19, 20)); prayed = dict(w.settings.prayed); self.press(w, 'taraweeh'); self.assertIs(w.player, w.stack.currentWidget()); self.assertIn('Taraweeh', w.title); self.assertEqual(2, w.session.unit.rakats); self.assertFalse(w.counts_dhikr); self.assertIn('Taraweeh', ' '.join(str(p) for p in w.text_pages[:1])); w.stop(); settle(); self.assertIs(w.welcome, w.stack.currentWidget()); self.assertEqual(prayed, w.settings.prayed); self.assertIn('taraweeh', w.welcome.day.boxes)
    def test_the_dua_opens_and_says_nothing_until_it_is_asked(self):
        w = self.mat(on(2027, 2, 19, 17, 35))
        if not w.rooms.house_ready: self.skipTest('no 3D here')
        self.press(w, 'dua'); self.assertEqual('breaking_the_fast', w.rooms.house.key); self.assertFalse(w.rooms.saying_a_dua)
    def test_after_the_call_at_maghrib_in_ramadan_and_not_otherwise(self):
        for at, opens in ((on(2027, 2, 19, 17, 28), True), (on(2027, 1, 19, 16, 30), False)):
            w = self.mat(at)
            if not w.rooms.house_ready: self.skipTest('no 3D here')
            w.call_to_prayer('maghrib'); settle(); w.end_the_call(); settle(); self.assertEqual(opens, w.rooms.house.key == 'breaking_the_fast')
    def test_eid(self): w = self.mat(on(2027, 3, 9, 9)); d = w.welcome.day; self.assertEqual('Eid Mubarak', HD.big_words(d.words, d.now)); self.press(w, 'topic:eidfitr'); self.assertIsNot(w.welcome, w.stack.currentWidget())
    def test_the_question_on_the_7_and_the_pin(self):
        w = self.mat(on(2027, 2, 7, 19)); self.assertTrue(w.side.ask.isVisible()); self.assertFalse(w.welcome.special); w.side.ask.answered.emit(True); settle(); self.assertFalse(w.side.ask.isVisible()); self.assertTrue(w.welcome.special)
        w = self.mat(on(2027, 3, 8, 19), parent_pin=C.seal('1234'), hijri_seen={'1448-09': '2027-02-08'}); w.side.ask.answered.emit(True); settle(); self.assertEqual('ramadan', w.welcome.day.now.kind); self.assertTrue(w.online_box.isVisible()); w.online_box.pin('1234'); settle(); self.assertEqual('eid_fitr', w.welcome.day.now.kind)
    def test_the_question_waits_for_a_prayer(self): w = self.mat(on(2027, 2, 7, 19)); w.side.show_prayer(); settle(); self.assertFalse(w.side.ask.isVisible()); w.tick(); settle(); self.assertFalse(w.side.ask.isVisible()); w.side.show_idle(); settle(); self.assertTrue(w.side.ask.isVisible())
    def test_are_the_times_right_before_ramadan(self):
        w = self.mat(on(2027, 2, 5, 12)); self.assertTrue(w.side.check.isVisible()); w.side.check.tapped.emit(); settle(); self.assertIs(w.times_page, w.stack.currentWidget())
        with mock.patch.object(self.TS, 'date', mock.Mock(today=lambda: D(2027, 2, 5))): w.times_screen.these_are_right()
        settle(); self.assertFalse(w.times_want_checking(on(2027, 2, 6))); self.assertFalse(w.side.check.isVisible()); self.assertTrue(w.times_want_checking(on(2028, 1, 27)))
        self.assertFalse(self.mat(on(2027, 1, 20)).side.check.isVisible())
    def test_one_screen(self): w = self.mat(on(2027, 2, 7, 19), side=False); w.tick(); Clock.at = on(2027, 2, 8, 9); w.tick(); self.assertTrue(w.welcome.special)
    def test_night_colours_have_no_pale_picture(self):
        for at in (on(2027, 2, 19, 11), on(2027, 3, 9, 10), on(2027, 5, 9, 10)): self.assertTrue(self.mat(at, theme='night').welcome.day.scene.endswith('night'))
    def test_only_the_mark_is_drawn_again(self):
        w = self.mat(on(2027, 2, 19, 11)); d = w.welcome.day; kept = d._kept
        with mock.patch.object(w.welcome, 'update') as up: w.welcome.turned(3)
        self.assertLess(up.call_args[0][0].width()*up.call_args[0][0].height(), 1920*1080*.05); w.welcome.grab(); self.assertIs(kept, d._kept)
    def test_whose_words_they_are_is_always_there(self): w = self.mat(on(2027, 2, 19, 11)); self.assertTrue(w.welcome.day.thanks); self.assertEqual(w.welcome.thanks, w.welcome.day.thanks)

class TheTimesPage(OnTheMat):
    def page(self, at=on(2027, 2, 1), **s):
        w = self.mat(at, **s); w.open_settings(); w.times_button.click(); settle(); t = w.times_screen; t.day = D(2027, 2, 8); t.grab(); return w, t
    def test_a_row_for_every_way_and_choosing_one(self):
        w, t = self.page(times_moved={'fajr': [['2027-02-01', 3]]}); t.choose('moonsighting'); self.assertEqual(('moonsighting', {}), (w.settings.times_method, w.settings.times_moved)); self.assertEqual(w.sums_for(D(2027, 2, 8), 'moonsighting'), w.prayer_times(on(2027, 2, 8))); self.assertEqual('Moonsighting Committee', w.whose_times_label.text()); t.grab()
    def test_a_month_copied(self):
        w, t = self.page(); f = lambda d: P._minutes(w.prayer_times(on(2027, 2, d))['fajr'])-P._minutes(w.sums_for(D(2027, 2, d), 'mwl')['fajr'])
        for _ in range(40): t.move('fajr', 1)
        t.turn(7); t.move('fajr', -1); self.assertEqual([0, 40, 40, 39, 39], [f(d) for d in (7, 8, 14, 15, 28)]); self.assertEqual({'fajr': [['2027-02-08', 40], ['2027-02-15', 39]]}, w.settings.times_moved)
        t.turn(-7); t.move('fajr', -1); self.assertEqual([39, 39], [f(8), f(20)]); self.assertEqual({'fajr': [['2027-02-08', 39]]}, w.settings.times_moved); t.undo(); self.assertEqual({}, w.settings.times_moved)
    def test_one_prayer_is_never_moved_past_the_next(self):
        w, t = self.page()
        for name, by in (('fajr', 1), ('maghrib', -1), ('maghrib', 1), ('asr', 1), ('dhuhr', -1), ('isha', -1)):
            t.undo()
            for _ in range(200): t.move(name, by)
            x = w.prayer_times(on(2027, 2, 8)); o = [P._minutes(x[n]) for n in ('fajr', 'sunrise', 'dhuhr', 'asr', 'maghrib', 'isha')]; self.assertEqual(sorted(set(o)), o, (name, by)); self.assertLessEqual(abs(P.moved(w.settings.times_moved, name, D(2027, 2, 8))), 120)
    def test_the_rest(self):
        w, t = self.page(); a = w.prayer_times(on(2027, 2, 8))['asr']; t.set_asr('standard'); self.assertLess(w.prayer_times(on(2027, 2, 8))['asr'], a); t.set_rule('seventh'); self.assertEqual('seventh', w.settings.high_latitude); t.move_the_date(1); self.assertEqual((1448, 8, 30), w.special.calendar.on(D(2027, 2, 8))); [t.move_the_date(1) for _ in range(5)]; self.assertEqual(2, w.settings.hijri_shift); t.set_special(False); self.assertFalse(w.settings.special_days); t.grab()
    def test_the_banner_and_the_call_follow(self): w, t = self.page(); t.day = D(2027, 2, 1); t.move('maghrib', 4); said = w.prayer_times()['maghrib'].strftime('%H:%M'); w.write_the_times(); self.assertIn(said, [row[1] for row in w.welcome.times_rows])
    def test_a_grown_up_is_asked(self): w = self.mat(on(2027, 2, 1), parent_pin=C.seal('1234')); w.open_the_times(); self.assertIsNone(getattr(w, 'times_page', None)); w.online_box.pin('1234'); settle(); self.assertIs(w.times_page, w.stack.currentWidget())
    def test_the_mosques_own(self):
        w, t = self.page(); day = D(2027, 2, 8); mine = dict(P.times_for(day, BURY, 'hanafi')); mine['fajr'] = dt.time(6, 25); w.timetable = T.Timetable('Jamia Khizra', 'file', {day.isoformat(): mine, '2027-02-01': mine}); w.the_times_changed(); self.assertEqual(dt.time(6, 25), w.prayer_times(on(2027, 2, 8))['fajr']); self.assertNotEqual(dt.time(6, 25), w.prayer_times(on(2027, 2, 9))['fajr']); self.assertEqual('Jamia Khizra', w.whose_times_label.text()); t.grab()
        t.choose('karachi'); self.assertNotEqual(dt.time(6, 25), w.prayer_times(on(2027, 2, 8))['fajr']); t.choose_mosque(); self.assertEqual(dt.time(6, 25), w.prayer_times(on(2027, 2, 8))['fajr'])
    def test_nobody_is_asked_for_a_mosque_without_permission(self):
        with mock.patch.object(self.TS.threading, 'Thread') as th: w, t = self.page(); t.look_for_mosques(); t.take(('a', 'b', 'c')); th.assert_not_called()
    def test_finding_one_once_there_is(self):
        class Source:
            def near(s, place): return [('a', 'One', 'Street')]
            def year(s, u, n, place, y): return T.Timetable(n, 'mawaqit', {'2027-02-08': dict(P.times_for(D(2027, 2, 8), BURY, 'hanafi'))}, u)
        class Now:
            def __init__(s, target, daemon): s.t = target
            def start(s): s.t()
        with mock.patch.object(T.Mawaqit, 'load', staticmethod(lambda *_: Source())), mock.patch.object(self.TS.threading, 'Thread', Now), mock.patch.object(T.Timetable, 'keep') as keep:
            w, t = self.page(); t.look_for_mosques(); settle(); self.assertEqual(1, len(t.near)); t.grab(); t.take(t.near[0]); settle(); keep.assert_called_once(); self.assertEqual('One', w.timetable.name); self.assertIsNone(t.near); t.grab()
    def test_everything_can_be_touched_and_nothing_is_under_the_feet(self):
        for size in ((1920, 1080), (1920, 1200)):
            for lang in ('en', 'ur', 'ru'):
                w, t = self.page(size=size, lang=lang, times_moved={'fajr': [['2027-02-01', 3]]}); foot = t.height()-t.leave.height()
                for box, _then in t.taps: self.assertLessEqual(box.bottom(), foot+8, (size, lang)); self.assertGreaterEqual(box.left(), 0); self.assertLessEqual(box.right(), t.width()+1); self.assertGreaterEqual(min(box.width(), box.height()), 38)
    # not again here
    for _n in [n for n in vars(OnTheMat) if n.startswith('test_')]: locals()[_n] = None
    del _n

class TheWords(unittest.TestCase):
    def test_every_language(self):
        en = json.loads((ASSETS/'special-days'/'strings'/'en.json').read_text(encoding='utf-8'))
        import re
        for lang in LANGS:
            d = json.loads((ASSETS/'special-days'/'strings'/f'{lang}.json').read_text(encoding='utf-8')); self.assertEqual(set(en), set(d), lang); self.assertEqual(12, len(set(d['months'])), lang)
            for k in en:
                if k != 'months': self.assertEqual(sorted(re.findall(r'{\w+}', en[k])), sorted(re.findall(r'{\w+}', d[k])), (lang, k)); self.assertTrue(d[k].strip())
            for k in P.METHODS: self.assertIn('way_'+k, d)
    def test_arabic_is_given_english(self): self.assertEqual('Prayer times', HD.load_words(ASSETS, 'ar')['title'])
    def test_every_picture(self):
        for n in ('ramadan-night', 'ramadan-suhoor', 'ramadan-dawn', 'ramadan-day', 'ramadan-dusk', 'ramadan-dusk-night', 'eid', 'eid-night', 'hijjah', 'hijjah-night'):
            p = QtGui.QPixmap(str(ASSETS/'special-days'/f'{n}.webp')); self.assertEqual((1920, 1080), (p.width(), p.height()), n)

if __name__ == '__main__': unittest.main()
