"""The light on the front: a slow blink while the mat sleeps on its charger, and on from the first seconds after power.
    xvfb-run -a python3 -m unittest tests.test_light"""
import os, subprocess, sys, tempfile, unittest
from dataclasses import replace
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT/'tests')]
from salaah import charging_light as CL, early_light as E, power
from salaah.power import StatusLed
import test_battery as TB
from test_battery import charging, going, APP
from PyQt6 import QtTest


class Led(StatusLed):
    def __init__(self): super().__init__(); self.did, self.works = [], True
    def _drive(self, on, prefix): self.did.append(on); return self.works


class AsleepOnTheCharger(unittest.TestCase):
    mat = TB.OnTheMat.mat

    def setUp(self):
        TB.OnTheMat.setUp(self); self.keep = CL.LIT, CL.DARK; CL.LIT, CL.DARK = 20, 60
        self.w = self.mat(); self.led = self.w.led = Led()

    def tearDown(self): CL.LIT, CL.DARK = self.keep
    def light(self): return self.w.battery.light
    def go(self, ms=400): self.led.did.clear(); QtTest.QTest.qWait(ms); return list(self.led.did)
    def blinks(self, did): self.assertGreaterEqual(len(did), 4, did); self.assertTrue(all(a != b for a, b in zip(did, did[1:])), did)

    def test_it_blinks_slowly_while_charging_asleep_and_is_steady_once_woken(self):
        self.w.battery.hear(charging(60)); self.assertEqual([], self.go())              # awake: left alone
        self.w.sleep(); self.blinks(self.go())
        self.w.wake(); self.assertTrue(self.led.did[-1]); self.assertEqual([], self.go())

    def test_most_of_the_time_it_is_dark(self): self.assertEqual((1000, 3000), self.keep)

    def test_on_the_battery_it_sleeps_dark(self):
        self.w.battery.hear(going(60)); self.w.sleep(); self.assertFalse(self.led.did[-1]); self.assertEqual([], self.go())

    def test_a_mat_without_the_board_sleeps_dark(self):
        self.w.sleep(); self.assertFalse(self.led.did[-1]); self.assertEqual([], self.go())

    def test_the_charger_going_in_and_coming_out_while_it_sleeps(self):
        self.w.battery.hear(going(60)); self.w.sleep()
        self.w.battery.hear(charging(60)); self.blinks(self.go())
        for _ in range(3):                  # whether it was lit at that moment or not
            self.w.battery.hear(charging(60)); QtTest.QTest.qWait(30)
            self.w.battery.hear(going(60)); self.assertFalse(self.led.did[-1]); self.assertEqual([], self.go(150))

    def test_it_goes_dark_when_full_and_a_little_less_does_not_start_it_again(self):
        self.w.battery.hear(charging(99)); self.w.sleep(); self.blinks(self.go())
        self.w.battery.hear(charging(100)); self.assertFalse(self.led.did[-1]); self.assertEqual([], self.go())
        self.w.battery.hear(charging(98)); self.assertEqual([], self.go())
        self.w.battery.hear(charging(90)); self.blinks(self.go())
        self.w.battery.hear(replace(charging(97), status=0x25)); self.assertFalse(self.led.did[-1]); self.assertEqual([], self.go())

    def test_a_charger_that_cannot_keep_up_is_not_charging(self):
        self.w.battery.hear(replace(charging(60), current=-900)); self.w.sleep(); self.assertEqual([], self.go())

    def test_a_charger_that_is_in_and_not_charging(self):
        for stage in (4, 6): self.w.battery.hear(replace(charging(60), status=0x20 | stage, current=0)); self.assertFalse(self.light().is_charging())
        for stage in (1, 2, 3): self.w.battery.hear(replace(charging(60), status=0x20 | stage)); self.assertTrue(self.light().is_charging())

    def test_a_board_that_stops_answering(self):
        self.w.battery.hear(charging(60)); self.w.sleep(); self.blinks(self.go()); self.w.battery.hear(None)
        self.assertFalse(self.led.did[-1]); self.assertEqual([], self.go())

    def test_through_sudo_it_stays_dark(self):
        self.led.prefix = ('sudo', '-n', '/usr/bin/pinctrl'); self.w.battery.hear(charging(60)); self.w.sleep(); self.assertEqual([], self.go())

    def test_a_light_that_will_not_is_asked_once_and_again_after_waking(self):
        self.w.battery.hear(charging(60)); self.led.works = False; self.w.sleep(); self.assertTrue(self.w.asleep)
        self.assertEqual([], self.go()); self.w.battery.hear(charging(61)); self.assertEqual([], self.go())
        self.led.works = True; self.w.wake(); self.w.sleep(); self.blinks(self.go())

    def test_nothing_in_it_can_stop_the_mat_sleeping_or_waking(self):
        def no(): raise RuntimeError('broken')
        self.light().look = no; self.w.sleep(); self.assertTrue(self.w.asleep); self.w.wake(); self.assertFalse(self.w.asleep)
        del self.light().look

    def test_closing_leaves_it_dark(self):
        self.w.battery.hear(charging(60)); self.w.sleep(); self.blinks(self.go()); self.w.shutdown()
        self.assertFalse(self.led.did[-1]); self.assertEqual([], self.go())


PI = "# For more options see\n# http://rptl.io/configtxt\ndtparam=i2c_arm=on\ndtoverlay=vc4-kms-v3d\n\n[cm5]\ndtoverlay=dwc2,dr_mode=host\n\n[all]\n"


class FromTheFirstSeconds(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup); self.root = Path(t.name)
        self.file = self.root/'boot/firmware/config.txt'; self.file.parent.mkdir(parents=True); self.put(PI)

    def put(self, text): self.file.write_bytes(text.encode())
    def now(self): return self.file.read_bytes().decode()
    def run_it(self, *words):
        r = subprocess.run([sys.executable, str(ROOT/'salaah/early_light.py'), *words], capture_output=True, text=True, env={**os.environ, 'EARLY_LIGHT_ROOT': str(self.root)})
        return r.returncode, r.stdout + r.stderr

    def test_it_is_the_apps_own_pin(self): self.assertEqual(power.LED_PIN, E.PIN)

    def test_on_look_and_undo(self):
        self.assertIn('waits for the app', self.run_it('look')[1]); self.assertEqual(PI, self.now())
        self.assertEqual(0, self.run_it('on')[0]); self.assertTrue(self.now().startswith(PI)); self.assertTrue(E.is_on(self.now()))
        self.assertEqual(['[all]', E.NOTE, E.LINE], self.now().splitlines()[-3:]); self.assertEqual(PI, (self.file.parent/E.KEPT).read_text())
        was = self.now(); self.assertIn('already', self.run_it('on')[1]); self.assertEqual(was, self.now())
        self.assertIn('as soon as', self.run_it('look')[1]); self.assertEqual(0, self.run_it('undo')[0]); self.assertEqual(PI, self.now())
        self.assertIn('nothing was changed', self.run_it('undo')[1]); self.assertEqual([], list(self.file.parent.glob('*.new')))

    def test_a_file_that_ends_inside_another_pis_section_or_without_a_new_line(self):
        for text in (PI + '[pi5]\nusb_max_current_enable=1', PI.replace('\n', '\r\n'), ''):
            self.put(text); self.run_it('on'); self.assertTrue(E.is_on(self.now()), repr(self.now())); self.assertTrue(self.now().startswith(text))
            self.assertEqual('\r\n' in text, '\r\n' in self.now()); self.assertEqual(text.count('\r\n') > 0, self.now().count('\n') == self.now().count('\r\n'))
            self.run_it('undo'); self.assertEqual(text.rstrip('\r\n'), self.now().rstrip('\r\n'))

    def test_one_typed_by_hand_counts(self):
        self.put(PI + 'gpio=27=op,dh\n'); self.assertIn('already', self.run_it('on')[1]); self.assertEqual(PI + 'gpio=27=op,dh\n', self.now())

    def test_only_for_another_pi_does_not_count(self): self.assertFalse(E.is_on('[pi5]\ngpio=27=op,dh\n')); self.assertFalse(E.is_on('#gpio=27=op,dh\n'))

    def test_anything_else_on_the_pin_is_left_alone(self):
        for line in ('gpio=27=op,dl', 'gpio=20-28=ip', 'dtoverlay=gpio-shutdown,gpio_pin=27', 'dtoverlay=gpio-fan,gpiopin=27'):
            self.put(PI + line + '\n'); code, said = self.run_it('on'); self.assertEqual(1, code, line); self.assertIn(line, said); self.assertEqual(PI + line + '\n', self.now())

    def test_other_pins_are_not_in_the_way(self):
        self.put(PI + 'dtoverlay=gpio-fan,gpiopin=14\ngpio=12,13=op,dh\n'); self.assertEqual(0, self.run_it('on')[0]); self.assertTrue(E.is_on(self.now()))

    def test_it_says_what_else_drives_the_light(self):
        d = self.root/'etc/systemd/system'; d.mkdir(parents=True); (d/'led.service').write_text('[Service]\nExecStop=/usr/bin/pinctrl set 27 op dl\n')
        self.assertIn('led.service', self.run_it('look')[1])

    def test_no_file_and_no_such_word(self):
        self.assertEqual(2, self.run_it('please')[0]); self.file.unlink(); self.assertEqual(1, self.run_it('on')[0])

    def test_a_new_mat_has_it_from_the_start(self): self.assertIn('early_light.py" on', (ROOT/'install.sh').read_text())


if __name__ == '__main__': unittest.main()
