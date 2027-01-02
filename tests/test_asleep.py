"""What the mat does without while it sleeps: salaah/asleep.py, and the pages under the black sheet.
    xvfb-run -a python3 -m unittest tests.test_asleep"""
import json, sys, tempfile, time, unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT/'tests')]
from salaah import asleep as A
from salaah.qt import QtCore, QtGui
import test_battery as TB
from test_battery import charging, going, APP
from PyQt6 import QtTest

SPEAKER, RING = 'AA:BB:CC:DD:EE:01', 'AA:BB:CC:DD:EE:02'


class Pi:
    """nmcli and bluetoothctl, as the mat's answer."""
    def __init__(self): self.wifi, self.blue, self.on, self.did, self.refuse = True, True, {SPEAKER, RING}, [], set()
    def nmcli(self, args, timeout=0):
        if args == ['radio', 'wifi']: return 0, 'enabled\n' if self.wifi else 'disabled\n', ''
        self.did.append(' '.join(args))
        if 'wifi' in self.refuse: return 1, '', 'not authorised'
        self.wifi = args[-1] == 'on'; return 0, '', ''
    def ctl(self, args, timeout=0):
        if args[0] == 'show': return 0, f"Controller X\n\tPowered: {'yes' if self.blue else 'no'}\n", ''
        if args[0] == 'devices': return 0, ''.join(f'Device {m} thing\n' for m in sorted(self.on)), ''
        if args[0] == 'info':
            sort = 'UUID: Audio Sink                (0000110b-0000-1000-8000-00805f9b34fb)\n\tIcon: audio-card' if args[1] == SPEAKER else 'Icon: input-mouse'
            return 0, f"Device {args[1]} (public)\n\tName: thing\n\tPaired: yes\n\tTrusted: yes\n\tConnected: {'yes' if args[1] in self.on else 'no'}\n\t{sort}\n", ''
        self.did.append(' '.join(args))
        if args[0] == 'power':
            self.blue = args[1] == 'on'
            if not self.blue: self.on = set()
        if args[0] == 'connect': self.on.add(args[1]); return 0, 'Connection successful\n', ''
        return 0, '', ''


class Mat(unittest.TestCase):
    mat = TB.OnTheMat.mat

    def setUp(self):
        TB.OnTheMat.setUp(self); t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup); self.folder = Path(t.name); self.pi = Pi(); self.w = self.made()

    def made(self, **s):
        w = self.mat(**s); w.radios = A.Radios(w, self.folder, self.pi.nmcli, self.pi.ctl); w.sleep_log = A.Log(self.folder); w.sleep_log.able = w.button_wakes = True; w.radios.start(); w.settings.azaan = False
        self.addCleanup(lambda: w.radios.jobs.put(None)); self.settled(w); return w

    def settled(self, w=None):
        r = (w or self.w).radios; until = time.monotonic() + 5
        while r.busy.is_set() and time.monotonic() < until: time.sleep(.01)
        self.assertFalse(r.busy.is_set())

    def later(self, seconds=40): self.w.radios.slept -= seconds; self.w.radios.look(); self.settled()
    def kept(self): p = self.folder/A.KEPT; return json.loads(p.read_text()) if p.exists() else {}


class TheRadios(Mat):
    def test_off_half_a_minute_into_a_sleep_and_on_with_the_screens(self):
        self.w.battery.hear(going(80)); self.w.sleep(); self.w.radios.look(); self.settled(); self.assertEqual([], self.pi.did)
        self.later(); self.assertEqual(['radio wifi off', 'power off'], self.pi.did); self.assertEqual({'wifi': True, 'bluetooth': [SPEAKER]}, self.kept())
        self.w.radios.look(); self.settled(); self.assertEqual(2, len(self.pi.did))
        self.w.wake(); self.settled(); self.assertTrue(self.pi.wifi and self.pi.blue); self.assertEqual({SPEAKER}, self.pi.on, 'the speaker is joined again, and the ring joins by itself'); self.assertEqual({}, self.kept())

    def test_with_the_charger_in_and_without_a_battery_they_stay_on(self):
        self.w.sleep(); self.later(); self.assertEqual([], self.pi.did); self.w.battery.hear(charging(80)); self.later(); self.assertEqual([], self.pi.did)
        self.w.battery.hear(going(80)); self.later(); self.assertFalse(self.pi.wifi); self.w.battery.hear(charging(80)); self.later(); self.assertTrue(self.pi.wifi and self.pi.blue)

    def test_what_was_off_already_stays_off(self):
        self.pi.wifi = self.pi.blue = False; self.w.battery.hear(going(80)); self.w.sleep(); self.later(); self.w.wake(); self.settled(); self.assertEqual([], self.pi.did); self.assertFalse(self.pi.wifi or self.pi.blue)

    def test_a_mat_that_stopped_asleep_has_its_wifi_back_when_it_starts(self):
        self.w.battery.hear(going(80)); self.w.sleep(); self.later(); self.pi.did.clear()
        self.w = self.made(); self.assertEqual(['radio wifi on', 'power on', f'connect {SPEAKER}'], [d for d in self.pi.did if not d.startswith('trust')]); self.assertEqual({}, self.kept())

    def test_it_is_written_down_before_it_is_switched_off(self):
        seen = []; real = self.pi.nmcli; self.w.radios.wifi = lambda args, timeout=0: (seen.append((args[-1], self.kept())), real(args, timeout))[1]
        self.w.battery.hear(going(80)); self.w.sleep(); self.later(); self.assertIn(('off', {'wifi': True}), seen)

    def test_a_pi_that_says_no(self):
        self.pi.refuse = {'wifi'}; self.w.battery.hear(going(80)); self.w.sleep(); self.later(); self.assertTrue(self.pi.wifi); self.assertNotIn('wifi', self.kept())
        self.pi.refuse = set(); self.w.wake(); self.settled(); self.w.sleep(); self.later(); self.assertFalse(self.pi.wifi); self.pi.refuse = {'wifi'}; self.w.wake(); self.settled(); self.assertFalse(self.pi.wifi); self.assertIn('wifi', self.kept())
        self.pi.refuse = set(); self.w.radios.look(); self.settled(); self.assertTrue(self.pi.wifi, 'it is not asked again')

    def test_closing_the_app_puts_them_back(self):
        self.w.battery.hear(going(80)); self.w.sleep(); self.later(); self.w.shutdown(); self.assertTrue(self.pi.wifi and self.pi.blue); self.assertEqual({}, self.kept())

    def test_not_while_an_update_is_coming(self):
        self.w.battery.hear(going(80)); self.w.updating = True; self.w.sleep(); self.later(); self.assertEqual([], self.pi.did); self.w.updating = False

    def test_a_speaker_is_back_before_the_call_to_prayer(self):
        self.w.settings.azaan = True; self.w.battery.hear(going(80)); self.w.sleep()
        far, near = (datetime.now() + timedelta(seconds=s) for s in (600, 60))
        def at(due): return mock.patch.object(A.Radios, 'calls', lambda s, day: [due.time()] if day.date() == due.date() else [])
        with at(far): self.later(); self.assertFalse(self.pi.blue or self.pi.wifi)
        with at(near): self.later(); self.assertTrue(self.pi.blue); self.assertIn(SPEAKER, self.pi.on); self.assertFalse(self.pi.wifi)

    def test_nothing_is_touched_until_main_has_started_it(self):
        w = self.mat(); w.battery.hear(going(80)); w.sleep(); w.radios.look(); self.assertFalse(w.radios.able); self.assertEqual({}, w.radios.kept)


class WhatWakesIt(Mat):
    def test_the_ring_does_not_on_a_mat_with_a_button(self):
        self.w.sleep(); self.w.on_button('next'); self.w.on_devices(['MySalaah Ring']); self.assertTrue(self.w.asleep); self.w.toggle_sleep(); self.assertFalse(self.w.asleep)
        self.w.on_devices([]); self.w.on_devices(['MySalaah Ring']); self.assertEqual(['MySalaah Ring'], self.w.device_names)

    def test_it_does_on_one_without(self):
        self.w.button_wakes = False; self.w.sleep(); self.w.on_button('next'); self.assertFalse(self.w.asleep); self.w.sleep(); self.w.on_devices(['MySalaah Ring']); self.assertFalse(self.w.asleep)


class NothingMoves(Mat):
    def moving(self):
        found = []
        for top in (self.w, self.w.side):
            if top is not None:
                found += [m.fileName() for m in top.findChildren(QtGui.QMovie) if m.state() == QtGui.QMovie.MovieState.Running]
                found += [t.interval() for t in top.findChildren(QtCore.QTimer) if t.isActive() and t.interval() < 2000 and t.parent() is not self.w.radios]
        return found

    def test_asleep_no_film_and_no_quick_clock_is_running_on_either_screen(self):
        QtTest.QTest.qWait(200); self.assertTrue(self.moving(), 'nothing moves awake, so this would prove nothing'); self.w.sleep(); QtTest.QTest.qWait(300); self.assertEqual([], self.moving())
        self.w.wake(); QtTest.QTest.qWait(200); self.assertTrue(self.moving()); self.assertTrue(self.w.stack.isVisible() and self.w.side.stack.isVisible()); self.assertTrue(self.w.welcome.isVisible())


class TheLog(Mat):
    def test_a_line_for_a_sleep(self):
        log, now = self.w.sleep_log, [1e9]
        with mock.patch.object(A.time, 'time', lambda: now[0]):
            self.w.battery.hear(going(100)); self.w.sleep(); self.w.battery.hear(going(100))
            for p in (90, 72): now[0] += 5 * 3600; self.w.battery.hear(going(p))
            self.w.wake()
        line = (self.folder/A.LOG).read_text(); r = going(72); self.assertIn('10 h 00 min   100% to 72%', line); self.assertIn(f'{-r.volts * r.current / 1e6:.1f} W', line); self.assertEqual('', log.end())

    def test_with_the_charger_in_there_are_no_watts_and_a_moment_is_not_a_sleep(self):
        now = [1e9]
        with mock.patch.object(A.time, 'time', lambda: now[0]):
            self.w.battery.hear(going(50)); self.w.sleep(); now[0] += 20; self.w.battery.hear(going(50)); self.w.wake(); self.assertFalse((self.folder/A.LOG).exists())
            self.w.sleep(); now[0] += 3600; self.w.battery.hear(charging(60)); self.w.wake()
        self.assertIn('charger in', (self.folder/A.LOG).read_text())


if __name__ == '__main__': unittest.main()
