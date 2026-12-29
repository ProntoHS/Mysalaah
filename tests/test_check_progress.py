"""3.54: the release check says how far the download has got. Harry, 29 December 2026: "got stuck so i quit and rechecking?" It had not:
it was downloading 916 MB and printing nothing."""
import io, os, sys, tempfile, unittest
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest import mock
ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
import check_release as C

MB = 1_000_000


class TheCount(unittest.TestCase):
    def test_it_says_how_far_and_of_how_much_on_one_line(self):
        out = io.StringIO(); tick = C.progress(916 * MB, out)
        tick(229 * MB, 916 * MB); tick(458 * MB, 916 * MB)
        self.assertEqual('\rdownloading  229 of 916 MB (25%)\rdownloading  458 of 916 MB (50%)', out.getvalue())

    def test_once_for_each_step_not_for_each_lump(self):
        out = io.StringIO(); tick = C.progress(916 * MB, out)
        for got in range(65_536, 3 * MB, 65_536):
            tick(got, 916 * MB)
        self.assertEqual(1, out.getvalue().count('\r'))

    def test_the_manifest_gives_the_size_when_the_server_does_not(self):
        out = io.StringIO(); C.progress(916 * MB, out)(458 * MB, 0); self.assertIn('458 of 916 MB (50%)', out.getvalue())

    def test_with_no_size_at_all_it_still_counts(self):
        out = io.StringIO(); C.progress(0, out)(458 * MB, 0); self.assertEqual('\rdownloading  458 MB', out.getvalue())


class TheCheckUsesIt(unittest.TestCase):
    def test_the_download_reports_and_the_line_is_ended(self):
        release = SimpleNamespace(version='9.99', url='https://x/v9.99/salaah-9.99.zip', bytes=10 * MB, sha256='')
        def fetch(url, into=None, missing='', tick=None):
            tick(5 * MB, 0); into.write_bytes(b'x'); return into
        said = io.StringIO()
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(C, 'fetch', fetch), mock.patch.object(C, 'read_manifest', lambda *_: release), \
                mock.patch.object(C, 'url_complaint', lambda *_: ''), redirect_stdout(said):
            (Path(folder) / 'latest.json').write_text('{}')
            with self.assertRaises(C.Refused):              # one byte is not ten million
                C.check(str(Path(folder) / 'latest.json'), 'key')
        self.assertIn('\rdownloading  5 of 10 MB (50%)\ndownloaded 1 bytes', said.getvalue())


if __name__ == '__main__':
    unittest.main()
