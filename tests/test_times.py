"""The ways of finding the prayer times, and a mosque's own timetable (3.47).     python3 -m unittest tests.test_times"""
import io, json, os, sys, tempfile, unittest
from datetime import date, time, timedelta
from pathlib import Path
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
sys.path[:0] = [os.path.dirname(os.path.dirname(os.path.abspath(__file__))), os.path.dirname(os.path.abspath(__file__))]
from salaah import prayer_times as P, timetable as T
BURY, LAHORE, MAKKAH = P.Place(53.5933, -2.2966), P.Place(31.55, 74.34), P.Place(21.42, 39.83)
mm = lambda t: t.hour*60+t.minute
def at(day, place=BURY, off=0., **k): return {n: t and t.strftime('%H:%M') for n, t in P.times_for(day, place, k.pop('school', 'hanafi'), off, **k).items()}

class TheSums(unittest.TestCase):
    def test_every_method_against_a_published_library(self):
        """From adhan (Batoul Apps, MIT), which many apps use; ours may differ by a minute, for Maghrib is rounded up.
        Left out: a night on which the sun only just gets low enough, where that library guesses between two days and the
        next test shows this one does not."""
        want = json.loads((Path(__file__).parent/'times_from_adhan.json').read_text())
        self.assertGreater(len(want), 300)
        for lat, lon, method, rule, day, row in want:
            got = P.times_for(date.fromisoformat(day), P.Place(lat, lon), 'hanafi', 0., rule, method)
            for name, said in zip(('fajr', 'sunrise', 'dhuhr', 'asr', 'maghrib', 'isha'), row):
                gap = (mm(got[name])-said+720) % 1440-720; self.assertLessEqual(abs(gap), 1, (lat, method, rule, day, name))
                if name == 'maghrib': self.assertGreaterEqual(gap, 0, (lat, method, day))
    def test_the_sun_is_where_the_method_says(self):
        import math
        for d in range(0, 365, 5):
            day = date(2027, 1, 1)+timedelta(d)
            for m in P.METHODS.values():
                h = P._hours(day, BURY, 'hanafi', 0., m)
                for name, angle in (('fajr', m.fajr), ('sunrise', P.SUNSET_ANGLE), ('maghrib', P.SUNSET_ANGLE), ('isha', m.isha)):
                    if h[name] is None or name == 'isha' and m.after: continue
                    dec, eq = P.sun_position(P.julian_day(day)+h[name]/24); turn = math.radians((h[name]-(12-BURY.longitude/15-eq))*15); l, s = math.radians(BURY.latitude), math.radians(dec)
                    self.assertAlmostEqual(-angle, math.degrees(math.asin(math.sin(l)*math.sin(s)+math.cos(l)*math.cos(s)*math.cos(turn))), 4)
    def test_maghrib_is_never_early(self):
        for d in range(365):
            day = date(2027, 1, 1)+timedelta(d); sunset = P._hours(day, BURY, 'hanafi', 0.)['maghrib']*60; self.assertGreaterEqual(mm(P.times_for(day, BURY, 'hanafi', 0.)['maghrib'])+1e-3, sunset); self.assertLess(mm(P.times_for(day, BURY, 'hanafi', 0.)['maghrib'])-sunset, 1)
    def test_makkah_waits_longer_in_ramadan(self):
        a, b = (P.times_for(date(2027, 2, 20), MAKKAH, 'standard', 3., method='makkah', ramadan=r) for r in (False, True)); self.assertEqual(30, mm(b['isha'])-mm(a['isha']))
    def test_the_middle_of_the_night_in_summer(self):
        for rule in ('middle', 'seventh', 'angle'):
            t = P.times_for(date(2027, 6, 21), BURY, 'hanafi', 1., rule); self.assertNotIn(None, t.values())
        self.assertEqual(at(date(2027, 6, 21), off=1., high_latitude='middle')['fajr'], at(date(2027, 6, 21), off=1., high_latitude='middle')['isha'])
    def test_a_name_it_does_not_know_is_the_one_it_always_was(self): self.assertEqual(at(date(2027, 2, 8)), at(date(2027, 2, 8), method='nonsense'))

class Moving(unittest.TestCase):
    MOVED = {'fajr': [['2027-02-08', 42], ['2027-02-15', 41]]}
    def test_a_change_carries_on_until_the_next(self):
        for day, by in ((date(2027, 2, 7), 0), (date(2027, 2, 8), 42), (date(2027, 2, 14), 42), (date(2027, 2, 15), 41), (date(2027, 3, 8), 41)):
            a, b = P.times_for(day, BURY, 'hanafi', 0.), P.times_for(day, BURY, 'hanafi', 0., changes=self.MOVED); self.assertEqual(by, mm(b['fajr'])-mm(a['fajr'])); self.assertEqual(a['maghrib'], b['maghrib'])
    def test_never_more_than_two_hours(self): self.assertEqual(120, P.moved({'isha': [['2027-01-01', 900]]}, 'isha', date(2027, 2, 1)))

class ATimetable(unittest.TestCase):
    def setUp(self): d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup); self.home = Path(d.name)
    def sun(self, day): return P.times_for(day, BURY, 'hanafi')
    def row(self, day, **more):
        t = {n: v.strftime('%H:%M') for n, v in self.sun(day).items()}; t.update(more); return ','.join([day.strftime('%d/%m/%Y')]+[t[n] for n in T.NAMES])
    def sheet(self, *rows): (self.home/T.SHEET).write_text('date,'+','.join(T.NAMES)+'\n'+'\n'.join(rows)+'\n', encoding='utf-8-sig')
    def test_a_sheet_is_read_once_kept_and_used(self):
        days = [date(2027, 2, 8)+timedelta(n) for n in range(28)]; self.sheet(*[self.row(d, fajr='06:25', isha='18:05') for d in days]); (self.home/'mosque-times.txt').write_text('Jamia Khizra\n')
        t = T.look_for_a_sheet(BURY, self.home); self.assertEqual((28, 0, 'Jamia Khizra'), (len(t.days), t.left_out, t.name)); self.assertIsNone(T.look_for_a_sheet(BURY, self.home)); k = T.Timetable.kept(self.home); self.assertEqual(time(6, 25), k.for_day(days[3])['fajr']); self.assertIsNone(k.for_day(date(2027, 6, 1))); self.assertEqual('2027-03-07', k.until)
    def test_a_day_that_does_not_agree_with_the_sun_is_left_out(self):
        d = [date(2027, 2, 8)+timedelta(n) for n in range(6)]
        self.sheet(self.row(d[0]), self.row(d[1], maghrib='17:45'), self.row(d[2], fajr='nonsense'), self.row(d[3], isha='16:00'), self.row(d[4], asr='12:00'), self.row(d[5], sunrise=''))
        t = T.look_for_a_sheet(BURY, self.home); self.assertEqual(4, t.left_out); self.assertEqual([d[0].isoformat(), d[5].isoformat()], sorted(t.days)); self.assertIsNotNone(t.for_day(d[5])['sunrise'])
    def test_another_towns_or_an_hour_out_is_not_believed(self):
        self.sheet(*[','.join([d.isoformat()]+[v.strftime('%H:%M') for v in P.times_for(d, LAHORE, 'hanafi', 5.).values()]) for d in (date(2027, 2, 8), date(2027, 2, 9))]); self.assertIsNone(T.look_for_a_sheet(BURY, self.home)); self.assertTrue((self.home/'mosque-times.csv.not-understood').is_file())
    def test_rubbish_and_half_a_file_are_nothing(self):
        for said in ('', '{', '{"days": {}}', '{"days": {"x": ["1"]}}', '[]'): (self.home/T.KEPT).write_text(said); self.assertIsNone(T.Timetable.kept(self.home))
        self.sheet('hello'); self.assertIsNone(T.look_for_a_sheet(BURY, self.home))
    def test_clock(self): self.assertEqual([time(5, 24), time(5, 24), time(17, 24), time(12, 5), None, None, None], [T.clock(x) for x in ('05:24', '5.24 am', '5:24 pm', '12:05 PM', '25:00', '', None)])

class Mawaqit(unittest.TestCase):
    """Made-up answers in the shape of their published library's. NOTHING HERE ASKS THEM ANYTHING, and nothing may until they say yes."""
    def test_without_their_permission_there_is_nothing_to_ask_with(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertIsNone(T.Mawaqit.load(Path(d)))
            for said in ('', '{}', '{"base": "http://x"}', '[]'): (Path(d)/T.KEY).write_text(said); self.assertIsNone(T.Mawaqit.load(Path(d)))
        root = Path(T.__file__).parent.parent; self.assertFalse(list(root.rglob(T.KEY))); self.assertNotIn('mawaqit.net/api', '\n'.join(f.read_text(encoding='utf-8') for f in (root/'salaah').rglob('*.py')))
    def source(self, answer, asked):
        def opener(q): asked.append((q.full_url, dict(q.header_items()))); return io.BytesIO(json.dumps(answer).encode())
        return T.Mawaqit('https://example.test/api', 'a-key', opener)
    def test_mosques_near(self):
        asked = []; m = self.source([{'uuid': 'a', 'label': 'One', 'localisation': 'Street', 'type': 'MOSQUE'}, {'uuid': 'b', 'name': 'Home', 'type': 'HOME'}], asked); self.assertEqual([('a', 'One', 'Street')], m.near(BURY)); self.assertIn('lat=53.59', asked[0][0]); self.assertNotIn('53.5933', asked[0][0]); self.assertEqual('a-key', asked[0][1]['Api-access-token'])
    def test_a_year_with_imsak_and_a_bad_day(self):
        cal = [{} for _ in range(12)]
        for n in range(1, 11): t = [v.strftime('%H:%M') for v in P.times_for(date(2027, 2, n), BURY, 'hanafi').values()]; cal[1][str(n)] = ['05:00']+t if n % 2 else t
        cal[1]['7'][-2] = '29:99'; cal[1]['31'] = cal[1]['1']; t = self.source({'calendar': cal}, []).year('a', 'One', BURY, 2027); self.assertEqual(9, len(t.days)); self.assertEqual(P.times_for(date(2027, 2, 3), BURY, 'hanafi')['fajr'], t.for_day(date(2027, 2, 3))['fajr'])

if __name__ == '__main__': unittest.main()
