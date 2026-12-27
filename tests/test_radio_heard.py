"""The radio: red only when it can be heard, silence when the sound is off, a dropped station rejoined, and stopping by itself.

    QT_QPA_PLATFORM=offscreen python3 -m unittest tests.test_radio_heard

The stations here are pretend ones, on this machine, and the player is the mat's own ffplay with its sound thrown away. Without
ffplay those tests are passed over, and the ones that need no player still run."""
import http.server
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["SDL_AUDIODRIVER"] = "dummy"
os.environ["HOME"] = tempfile.mkdtemp()

from salaah import audio, radio, theme, ui                           # noqa: E402
from salaah.content import available_packs, load                     # noqa: E402
from salaah.main import ASSETS                                       # noqa: E402
from salaah.qt import QtCore, QtWidgets                              # noqa: E402
from salaah.settings import Settings                                 # noqa: E402

if not hasattr(theme.Palette, "strong"):
    theme.Palette.strong = property(lambda self: self.ink)
app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
#: A tenth of a second of mp3 with nothing in it, over and over: MPEG 2, layer 3, 32 kbps, mono, 16 kHz (frames of 144 bytes).
FRAME = bytes([0xFF, 0xF3, 0x48, 0xC4]) + bytes(140)
PLAYS = shutil.which("ffplay") is not None


def spin(seconds, until=None):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        app.processEvents(QtCore.QEventLoop.ProcessEventsFlag.AllEvents, 20)
        time.sleep(0.005)
        if until is not None and until():
            return True
    return until is None


class Station(http.server.BaseHTTPRequestHandler):
    """/good  /slow (2 s of nothing, then good)  /stuck (nothing, ever)  /stall (plays, then nothing)  /flaky (hangs up once, then good)  /dying (hangs up once, then is gone)  /gone"""
    hits: dict = {}

    def log_message(self, *_):
        pass

    def do_GET(self):
        kind = self.path.strip("/")
        turn = self.hits[kind] = self.hits.get(kind, 0) + 1
        if kind == "gone" or (kind == "dying" and turn > 1):
            return self.send_error(404)
        if kind == "stuck":
            return time.sleep(30)
        if kind == "slow":
            time.sleep(2)
        self.send_response(200)
        self.send_header("Content-Type", "audio/mpeg")
        self.end_headers()
        began, lasts = time.monotonic(), 2.5 if kind in ("stall", "dying") or (kind == "flaky" and turn == 1) else 99
        try:
            self.wfile.write(FRAME * 60)
            while time.monotonic() - began < lasts:
                self.wfile.write(FRAME * 3)
                time.sleep(0.1)
            if kind == "stall":
                time.sleep(30)
        except OSError:
            pass


class Server(http.server.ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(self, *_):
        pass


class Mat(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = Server(("127.0.0.1", 0), Station)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        Station.hits.clear()
        self.w = ui.MainWindow(load(ASSETS), available_packs(ASSETS), Settings(theme="dark"), scale=1200 / 1080, aspect=None, side=False, save_settings=False)
        self.w.the_output._run = lambda *_: mock.Mock(returncode=0, stdout="", stderr="")
        self.w.resize(1920, 1200)
        self.w.show()
        self.r = self.w.radio_screen
        self.r.ask_the_network = lambda: None
        self.r.reachable = True
        self.w.open_corner("radio")
        spin(0.1)
        for box, kind in zip(self.r.boxes, ("good", "slow", "stuck", "stall", "flaky", "dying", "gone")):
            box.station["url"] = f"http://127.0.0.1:{self.server.server_port}/{kind}"
        self.box = dict(zip(("good", "slow", "stuck", "stall", "flaky", "dying", "gone"), self.r.boxes))

    def tearDown(self):
        self.r.stop()
        self.w.hide()
        self.w.deleteLater()

    # -- with no player needed

    def test_turning_the_sound_off_stops_the_station(self):
        with mock.patch.object(audio.subprocess, "Popen") as made:
            made.return_value.poll.return_value = None
            made.return_value.stderr = None
            self.w.set_volume(60)
            self.r.touched(self.box["good"].station)
            self.assertIsNotNone(self.r.playing)
            self.w.set_volume(0)
            self.assertIsNone(self.r.playing)
            made.return_value.terminate.assert_called()

    def test_a_silenced_mat_stays_silent_and_shows_the_volume(self):
        self.w.set_volume(0)
        with mock.patch.object(audio.subprocess, "Popen") as made:
            self.box["good"].click()
            made.assert_not_called()
        self.assertIsNone(self.r.playing)
        self.assertTrue(self.w.volume_popup.isVisible())
        self.assertFalse(self.box["good"].isChecked())

    def test_going_to_sleep_still_leaves_it_playing(self):
        with mock.patch.object(audio.subprocess, "Popen") as made:
            made.return_value.poll.return_value = None
            made.return_value.stderr = None
            self.r.touched(self.box["good"].station)
            self.w.outputs = mock.Mock()
            self.w.outputs.cannot_bring_back.return_value = ()
            self.w.sleep()
            self.assertIsNotNone(self.r.playing)

    def test_stops_by_itself(self):
        with mock.patch.object(audio.subprocess, "Popen") as made:
            made.return_value.poll.return_value = None
            made.return_value.stderr = None
            self.assertFalse(self.r.stop_after.isVisible())
            self.r.touched(self.box["good"].station)
            self.assertTrue(self.r.stop_after.isVisible())
            self.assertIn("30", self.r.stop_after.text())
            self.r.stop_after.click()
            self.assertEqual(self.r.stop_after.left, 30)
            self.r.touched(self.box["slow"].station)                 # another station: the same half hour
            self.assertIsNotNone(self.r.stop_at)
            self.r.stop_at = time.monotonic() + 61
            self.r.look()
            self.assertEqual(self.r.stop_after.left, 2)
            self.r.stop_at = time.monotonic() - 1
            self.r.look()
            self.assertIsNone(self.r.playing)
            self.assertIsNone(self.r.stop_at)
            self.assertFalse(self.r.stop_after.isVisible())

    def test_press_again_and_it_does_not_stop(self):
        with mock.patch.object(audio.subprocess, "Popen") as made:
            made.return_value.poll.return_value = None
            made.return_value.stderr = None
            self.r.touched(self.box["good"].station)
            self.r.stop_after.click()
            self.r.stop_after.click()
            self.assertIsNone(self.r.stop_at)
            self.assertIsNone(self.r.stop_after.left)

    def test_it_lies_clear_of_the_stations(self):
        with mock.patch.object(audio.subprocess, "Popen") as made:
            made.return_value.poll.return_value = None
            made.return_value.stderr = None
            for size in ((1920, 1200), (1920, 1080)):
                self.w.resize(*size)
                self.r.touched(self.box["good"].station)
                spin(0.1)
                # 3.48: between the two rows rather than below the stations, so asked of every square.
                stop = self.r.stop_after.geometry()
                for card in self.r.boxes + self.r.empties:
                    at = QtCore.QRect(card.mapTo(self.r, QtCore.QPoint(0, 0)), card.size())
                    self.assertFalse(stop.intersects(at), f"{size}: over a station")
                self.assertLessEqual(self.r.stop_after.geometry().bottom(), self.r.height())
                self.r.stop()

    def test_what_the_player_says(self):
        ear = audio.Ear(None)
        ear.take(b"    nan    :  0.000 fd=   0 aq=    0KB vq=    0KB sq=    0B f=0/0   ")
        self.assertTrue(ear.spoke)
        self.assertFalse(ear.heard)
        ear.take(b"   0.03 M-A: -0.000 fd=   0 aq=   16KB vq=    0KB sq=    0B ")
        self.assertTrue(ear.heard)
        ear.fed = 0.0
        ear.take(b"  11.90 M-A:  0.000 fd=   0 aq=    0KB vq=    0KB sq=    0B ")
        self.assertEqual(ear.fed, 0.0)
        ear.take(b"something else entirely")

    def test_a_player_that_cannot_say_is_believed_as_before(self):
        for name in ("mpv", "cvlc", "mpg123"):
            with mock.patch.object(audio.subprocess, "Popen") as made:
                made.return_value.poll.return_value = None
                self.r.player.player = name
                self.r.touched(self.box["good"].station)
                self.assertTrue(self.box["good"].isChecked())
                self.assertFalse(self.r.player.lost)
                self.r.stop()

    # -- with the mat's own player

    @unittest.skipUnless(PLAYS, "no ffplay here")
    def test_red_only_when_it_is_heard(self):
        b = self.box["slow"]
        b.click()
        spin(1.0)
        self.assertTrue(b.waiting)
        self.assertFalse(b.isChecked())
        self.assertTrue(self.r.breath.isActive())
        self.assertTrue(spin(8, b.isChecked))
        self.assertFalse(b.waiting)
        self.assertFalse(self.r.breath.isActive())
        b.click()
        self.assertIsNone(self.r.playing)
        self.assertFalse(b.isChecked())

    @unittest.skipUnless(PLAYS, "no ffplay here")
    def test_one_that_never_says_anything_is_given_up(self):
        with mock.patch.object(audio.Stream, "CONNECT", 2.0):
            b = self.box["stuck"]
            b.click()
            self.assertTrue(spin(6, lambda: b.silent))
            self.assertFalse(b.isChecked() or b.waiting or self.r.player.playing)
            self.assertEqual(Station.hits["stuck"], 1)

    def test_the_slowest_station_on_the_mat_is_waited_for(self):
        """Nasheeds took 11.2 s to be heard on Harry's mat, 26 December 2026, and then it played."""
        s = audio.Stream(player="ffplay")
        s._process = mock.Mock(**{"poll.return_value": None})
        s._ear = mock.Mock(spoke=True, heard=False)
        for waited, lost in ((11.2, False), (15, False), (21, True)):
            s._started = time.monotonic() - waited
            self.assertEqual(s.lost, lost, waited)

    @unittest.skipUnless(PLAYS, "no ffplay here")
    def test_one_that_is_gone_says_so_at_once(self):
        b = self.box["gone"]
        b.click()
        self.assertTrue(spin(4, lambda: b.silent))
        self.box["good"].click()
        self.assertFalse(b.silent)

    @unittest.skipUnless(PLAYS, "no ffplay here")
    def test_a_dropped_station_comes_back_by_itself(self):
        b = self.box["flaky"]
        b.click()
        self.assertTrue(spin(5, b.isChecked))
        self.assertTrue(spin(8, lambda: b.waiting))
        self.assertTrue(spin(8, b.isChecked))
        self.assertEqual(Station.hits["flaky"], 2)
        self.assertFalse(b.silent)

    @unittest.skipUnless(PLAYS, "no ffplay here")
    def test_one_that_goes_silent_without_hanging_up_is_noticed(self):
        with mock.patch.object(audio.Stream, "DRY", 2.0):
            b = self.box["stall"]
            b.click()
            self.assertTrue(spin(5, b.isChecked))
            self.assertTrue(spin(10, lambda: Station.hits["stall"] > 1))

    @unittest.skipUnless(PLAYS, "no ffplay here")
    def test_three_goes_and_no_more(self):
        with mock.patch.object(radio, "AGAIN_AFTER", (0.2, 0.2, 0.2)):
            b = self.box["dying"]
            b.click()
            self.assertTrue(spin(20, lambda: b.silent))
            self.assertEqual(Station.hits["dying"], 4)
            self.assertIsNone(self.r.playing)

    @unittest.skipUnless(PLAYS, "no ffplay here")
    def test_leaving_between_goes_ends_it(self):
        b = self.box["dying"]
        b.click()
        self.assertTrue(spin(8, lambda: self.r.again_at is not None))
        self.w.go_home()
        spin(1.8)
        self.assertEqual(Station.hits["dying"], 1)
        self.assertFalse(self.r.watch.isActive())

    @unittest.skipUnless(PLAYS, "no ffplay here")
    def test_a_good_station_is_left_alone(self):
        with mock.patch.object(audio.Stream, "DRY", 1.5), mock.patch.object(audio.Stream, "CONNECT", 3.0):
            b = self.box["good"]
            b.click()
            spin(9)
            self.assertTrue(b.isChecked())
            self.assertEqual(Station.hits["good"], 1)


if __name__ == "__main__":
    unittest.main()
