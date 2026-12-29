"""3.53: a download that stops or crawls is dropped and carried on from where it got to. Harry, 28 December 2026: "i am downloading and stuck 40% through".
Against a real web server on this machine, through the same urllib the mat uses."""
import os, sys, tempfile, threading, time, unittest, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock
sys.path[:0] = [os.path.dirname(os.path.dirname(os.path.abspath(__file__)))]
from salaah import update

BODY = bytes(range(256)) * 1200          # 300 KiB, and every position tells on itself


class Server(BaseHTTPRequestHandler):
    plan: list = []          # what each request in turn gets
    asked: list = []         # the Range each one asked for

    def log_message(self, *_):
        pass

    def do_GET(self):
        if self.path == '/moved':
            self.send_response(302); self.send_header('Location', '/file'); self.end_headers(); return
        wanted = self.headers.get('Range'); self.asked.append(wanted)
        how = self.plan.pop(0) if self.plan else ('all',)
        if how[0] == 'no range here':
            self.send_response(416); self.end_headers(); return
        start = 0 if (wanted is None or how[0] == 'deaf') else int(wanted.split('=')[1].rstrip('-'))
        self.send_response(206 if start else 200)
        if start:
            self.send_header('Content-Range', f'bytes {start}-{len(BODY) - 1}/{len(BODY)}')
        self.send_header('Content-Length', str(len(BODY) - start)); self.end_headers()
        rest = BODY[start:]
        try:
            if how[0] == 'cut':                        # sends some, then hangs up
                self.wfile.write(rest[:how[1]])
            elif how[0] == 'crawl':                    # sends some, then a byte now and then: never quiet for long
                self.wfile.write(rest[:how[1]]); self.wfile.flush()
                for i in range(how[1], how[1] + 80):
                    time.sleep(.05); self.wfile.write(rest[i:i + 1]); self.wfile.flush()
            else:
                self.wfile.write(rest)
        except OSError:
            pass
        self.close_connection = True


class Download(unittest.TestCase):
    def setUp(self):
        Server.plan, Server.asked = [], []
        self.web = ThreadingHTTPServer(('127.0.0.1', 0), Server); self.web.daemon_threads = True
        threading.Thread(target=self.web.serve_forever, daemon=True).start()
        self.addCleanup(self.web.server_close); self.addCleanup(self.web.shutdown)
        folder = tempfile.TemporaryDirectory(); self.addCleanup(folder.cleanup); self.into = Path(folder.name) / 'f.zip'
        # test_ui stops every test going on the internet by replacing urlopen. This one only talks to itself.
        direct = mock.patch.object(urllib.request, 'urlopen', urllib.request.build_opener(urllib.request.ProxyHandler({})).open)
        direct.start(); self.addCleanup(direct.stop)
        for name, value in (('PAUSE', 0), ('SLOW_AFTER', .5), ('WORTH', 1000)):
            p = mock.patch.object(update, name, value); p.start(); self.addCleanup(p.stop)

    def fetch(self, path='/file', **k):
        return update.fetch(f'http://127.0.0.1:{self.web.server_address[1]}{path}', into=self.into, **k)

    def test_cut_off_it_carries_on_from_there(self):
        Server.plan = [('cut', 100_000)]; seen = []
        self.fetch(tick=lambda got, whole=0: seen.append((got, whole)))
        self.assertEqual(BODY, self.into.read_bytes()); self.assertEqual([None, 'bytes=100000-'], Server.asked)
        self.assertEqual(sorted(g for g, _ in seen), [g for g, _ in seen], 'the count went backwards')
        self.assertEqual({len(BODY)}, {w for _, w in seen}, 'the size of the whole file, on every report')

    def test_a_crawl_is_dropped_though_it_is_never_quiet(self):
        Server.plan = [('crawl', 50_000)]; began = time.monotonic(); self.fetch()
        self.assertEqual(BODY, self.into.read_bytes()); self.assertEqual(2, len(Server.asked)); self.assertTrue(Server.asked[1].startswith('bytes=500')); self.assertLess(time.monotonic() - began, 3)

    def test_more_than_three_interruptions_are_fine_while_it_gets_somewhere(self):
        Server.plan = [('cut', 20_000)] * 8; self.fetch(); self.assertEqual(BODY, self.into.read_bytes()); self.assertEqual(9, len(Server.asked))

    def test_getting_nowhere_still_gives_up(self):
        Server.plan = [('cut', 0)] * 9
        with self.assertRaises(update.Refused):
            self.fetch()
        self.assertEqual(update.TRIES, len(Server.asked))

    def test_a_server_that_will_not_carry_on_is_taken_from_the_top(self):
        Server.plan = [('cut', 100_000), ('deaf',)]; self.fetch(); self.assertEqual(BODY, self.into.read_bytes())

    def test_a_refused_range_starts_again(self):
        Server.plan = [('cut', 100_000), ('no range here',)]; self.fetch(); self.assertEqual(BODY, self.into.read_bytes()); self.assertIsNone(Server.asked[-1])

    def test_the_place_is_kept_through_the_redirect(self):
        Server.plan = [('cut', 100_000)]; self.fetch('/moved'); self.assertEqual(BODY, self.into.read_bytes()); self.assertEqual('bytes=100000-', Server.asked[1])



class NeverFromAnOlderFile(unittest.TestCase):
    def test_what_was_already_there_is_not_carried_on_from(self):
        asked = []
        def opener(url, timeout=None, extra=None):
            asked.append(extra); raise OSError('no connection')
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(update, 'PAUSE', 0):
            into = Path(folder) / 'f.zip'; into.write_bytes(b'last week')
            with self.assertRaises(update.Refused):
                update.fetch('https://x/', into=into, opener=opener)
        self.assertEqual([None] * update.TRIES, asked)


if __name__ == '__main__':
    unittest.main()
