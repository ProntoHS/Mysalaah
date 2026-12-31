"""A mat that has frozen, and the watcher that brings it back (3.58).
Works anywhere: nothing here needs a Pi, a button or systemd."""
import json, os, subprocess, sys, tempfile, time, unittest
from pathlib import Path
from unittest import mock
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from salaah import mat_watch, pulse
from salaah.mat_watch import Watcher
from salaah.settings import Settings

T = 1000.0


class Pretend:
    """A mat that is only a clock and a list of what was done to it."""
    def __init__(self, held=()):
        self.t, self.held, self.did, self.said = T, list(held), [], []
        self.app_pid, self.beating, self.doing, self.allow, self.beat = 42, True, 'running', 60, T
        self.dies, self.comes_back, self.back_at, self.stopping, self.allowed, self.touches = True, 15, None, False, True, {'a', 'b'}
    def now(self): return self.t
    def down(self): return any(a <= self.t - T < b for a, b in self.held)
    def pulse(self): return {'pid': self.app_pid, 'beat': self.beat, 'doing': self.doing, 'allow': self.allow} if self.app_pid else None
    def is_the_app(self, pid, owner=None): return pid == self.app_pid
    def app(self): return self.app_pid
    def close(self, pid):
        self.did.append(('app', round(self.t - T)))
        if self.dies: self.app_pid, self.back_at = None, self.t + self.comes_back
    def going_down(self): return self.stopping
    def reboot(self): self.did.append(('pi', round(self.t - T)))
    def may_reboot(self): return self.allowed
    def blink(self): self.did.append(('blink', round(self.t - T)))
    def supply(self): return 'throttled=0x0'
    def touch(self): return set(self.touches)
    def note(self, what): self.said.append(what)
    def run(self, seconds, watcher=None):
        w = watcher or Watcher(self)
        for _ in range(round(seconds * 10)):
            if self.app_pid is None and self.back_at and self.t >= self.back_at: self.app_pid, self.beat, self.back_at = 43, self.t, None
            if self.beating and self.app_pid and self.t - self.beat >= 5: self.beat = self.t
            w.step(); self.t += .1
        return w
    def what(self, *kinds): return [d for d in self.did if d[0] in kinds]


class TheButton(unittest.TestCase):
    def after(self, *held, seconds=60, **k):
        m = Pretend(held); [setattr(m, a, b) for a, b in k.items()]; m.run(seconds); return m
    def test_a_press_and_a_two_second_hold_are_the_apps_business(self): self.assertEqual([], self.after((1, 1.4), (5, 8), (12, 21.5)).did)
    def test_ten_seconds_restarts_the_app_only(self): self.assertEqual([('app', 13), ('blink', 13)], self.after((3, 15)).did)
    def test_twenty_restarts_the_pi_once_however_long_it_is_held(self): self.assertEqual([('app', 13), ('pi', 23)], self.after((3, 300), seconds=400).what('app', 'pi'))
    def test_it_has_to_come_up_before_it_counts_again(self): self.assertEqual([('app', 13), ('app', 41)], self.after((3, 15), (31, 43)).what('app', 'pi'))
    def test_down_at_the_start_is_ignored_until_it_comes_up(self):
        self.assertEqual([], self.after((0, 300), seconds=310).did); self.assertEqual([('app', 60)], self.after((0, 40), (50, 62), seconds=90).what('app', 'pi'))
    def test_one_look_that_caught_the_bus_does_not_end_a_hold(self): self.assertEqual([('app', 13)], self.after((3, 7), (7.1, 15)).what('app', 'pi'))
    def test_a_frozen_app_can_still_be_restarted_by_hand(self): self.assertEqual([('app', 13)], self.after((3, 14), seconds=20, beating=False).what('app', 'pi'))
    def test_no_app_at_all_waits_for_twenty(self): self.assertEqual([('pi', 23)], self.after((3, 25), app_pid=None).what('app', 'pi'))
    def test_an_update_going_in_is_left_alone(self):
        m = self.after((3, 60), doing='updating', allow=600); self.assertEqual([], m.did); self.assertIn('update', m.said[0])


class AFrozenApp(unittest.TestCase):
    def test_a_well_one_is_never_touched(self): m = Pretend(); m.run(3600); self.assertEqual(([], []), (m.did, m.said))
    def test_it_is_back_in_about_a_minute(self):
        m = Pretend(); m.beating = False; m.run(75); self.assertEqual(1, len(m.did)); self.assertTrue(60 <= m.did[0][1] <= 63); self.assertIn('throttled', m.said[0])
    def test_starting_and_updating_have_longer(self):
        for doing, allow in (('starting', 240), ('updating', 600)):
            m = Pretend(); m.beating, m.doing, m.allow = False, doing, allow; m.run(allow - 5); self.assertEqual([], m.did); m.run(10); self.assertEqual(1, len(m.did))
    def test_three_and_then_it_waits_for_a_finger(self):
        m = Pretend(); m.beating = False; w = m.run(560); self.assertEqual(3, len(m.what('app'))); self.assertTrue(w.gave_up)
        m.held = [(m.t - T + 1, m.t - T + 13)]; m.beating = True; m.run(30, w); self.assertEqual(4, len(m.what('app'))); self.assertFalse(w.gave_up)
    def given_up(self):
        m = Pretend(); m.beating = False; w = m.run(560); self.assertTrue(w.gave_up); return m, w
    def test_ten_minutes_of_answering_and_it_watches_again(self):
        m, w = self.given_up(); m.beating = True; m.run(590, w); self.assertTrue(w.gave_up); m.run(20, w); self.assertFalse(w.gave_up)
        self.assertIn('watching it again', m.said[-1]); before = len(m.what('app')); m.beating = False; m.run(75, w); self.assertEqual(before + 1, len(m.what('app')))
    def test_the_ten_minutes_have_to_be_without_a_break(self):
        m, w = self.given_up(); m.beating = True; m.run(400, w); m.beating = False; m.run(120, w); m.beating = True; m.run(400, w); self.assertTrue(w.gave_up)
    def test_no_app_is_not_an_answering_one(self):
        m, w = self.given_up(); m.beating = True; m.run(400, w); pid, m.app_pid = m.app_pid, None; m.run(60, w); m.app_pid, m.beat = pid, m.t; m.run(400, w); self.assertTrue(w.gave_up)
    def test_one_that_will_not_close_takes_the_pi_with_it_but_not_for_ever(self):
        m = Pretend(); m.beating = m.dies = False; m.run(90); self.assertEqual(1, len(m.what('pi')))
        m = Pretend(); m.beating = m.dies = m.allowed = False; m.run(900); self.assertEqual([], m.what('pi')); self.assertEqual(1, len(m.what('app')))
    def test_a_mat_shutting_down_is_not_a_freeze(self): m = Pretend(); m.beating, m.stopping = False, True; m.run(200); self.assertEqual([], m.did)
    def test_lost_touch_is_only_written_down(self):
        m = Pretend(); w = m.run(40); m.touches = {'a'}; m.run(40, w); m.touches = {'a', 'b'}; m.run(40, w)
        self.assertEqual([], m.did); self.assertEqual(2, len(m.said)); self.assertIn('touch lost: b', m.said[0]); self.assertIn('touch back: b', m.said[1])


class ThePulse(unittest.TestCase):
    def setUp(self): d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup); self.path = Path(d.name) / pulse.NAME
    def test_what_it_says(self):
        clock = [T]; p = pulse.Pulse(self.path, now=lambda: clock[0]); p.beat('starting'); p.beat('running'); said = json.loads(self.path.read_text())
        self.assertEqual((os.getpid(), T, 'running', 60), (said['pid'], said['beat'], said['doing'], said['allow']))
        clock[0] += 1; p.beat(); self.assertEqual(T, json.loads(self.path.read_text())['beat']); clock[0] += 2; p.beat(); self.assertEqual(T + 3, json.loads(self.path.read_text())['beat'])
        p.gone(); self.assertFalse(self.path.exists()); p.gone()
    def test_nowhere_to_say_it_is_not_a_fault(self): pulse.Pulse().beat(); pulse.Pulse(Path('/nowhere/at/all')).beat()
    def test_an_update_says_so_before_it_starts_and_while_it_works(self):
        from types import SimpleNamespace; from salaah.ui import MainWindow; said = []
        w = mock.MagicMock(); w.pulse.beat = said.append; w.notice = None; w.call_box = None; w.call.playing = False
        def install(release, root, stage=None, tick=None): said.append('work'); tick(1); tick(2, 9)
        with mock.patch('salaah.update.install', install), mock.patch('salaah.ui.QtCore.QTimer.singleShot'): MainWindow.apply_update(w, SimpleNamespace(version='9', bytes=9))
        self.assertEqual(['updating', 'work', 'updating', 'updating'], said)


class TheSettingsFile(unittest.TestCase):
    def setUp(self): d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup); self.path = Path(d.name) / 'settings.json'; Settings(place='Bury').save(self.path)
    def test_it_is_there_whole_and_nothing_is_left_beside_it(self): self.assertEqual('Bury', json.loads(self.path.read_text())['place']); self.assertEqual(['settings.json'], [p.name for p in self.path.parent.iterdir()])
    def test_the_power_going_at_any_moment_leaves_the_old_one(self):
        for where in ('os.fsync', 'os.replace'):
            with self.subTest(where), mock.patch('salaah.settings.' + where, side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt): Settings(place='Leeds').save(self.path)
            self.assertEqual('Bury', json.loads(self.path.read_text())['place'])


@unittest.skipUnless(sys.platform.startswith('linux'), 'reads /proc')
class OnARealMachine(unittest.TestCase):
    def app(self, folder):
        (Path(folder) / 'salaah').mkdir(exist_ok=True); (Path(folder) / 'salaah' / '__main__.py').write_text('import time\nprint("up", flush=True)\ntime.sleep(99)')
        p = subprocess.Popen([sys.executable, '-m', 'salaah'], cwd=folder, stdout=subprocess.PIPE,
                             env={k: v for k, v in os.environ.items() if k != 'PYTHONPATH'}); self.addCleanup(p.stdout.close); self.addCleanup(p.wait); self.addCleanup(p.kill); p.stdout.readline(); return p
    def test_it_knows_the_app_from_anything_else_and_can_close_a_stopped_one(self):
        with tempfile.TemporaryDirectory() as d:
            p = self.app(d); self.assertTrue(mat_watch.Mat.is_the_app(p.pid, os.getuid())); self.assertFalse(mat_watch.Mat.is_the_app(p.pid, os.getuid() + 1)); self.assertFalse(mat_watch.Mat.is_the_app(os.getpid())); self.assertFalse(mat_watch.Mat.is_the_app(1))
            import signal; os.kill(p.pid, signal.SIGSTOP); mat_watch.Mat.close(p.pid); self.assertEqual(-9, p.wait(5)); self.assertFalse(mat_watch.Mat.is_the_app(p.pid))
    def test_it_runs_by_itself_with_nothing_of_ours(self):
        with tempfile.TemporaryDirectory() as d:
            import shutil; shutil.copy(ROOT / 'salaah' / 'mat_watch.py', d); r = subprocess.run([sys.executable, '-I', d + '/mat_watch.py', '--what'], capture_output=True, text=True); self.assertEqual(2, r.returncode); self.assertIn('--install', r.stdout)


if __name__ == '__main__': unittest.main()
