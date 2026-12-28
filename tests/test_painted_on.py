"""The mat shows the paintings (3.50, 3.51). The other painted tests choose the paintings for themselves, so none of them
would notice if the app stopped.     xvfb-run -a -s "-screen 0 2600x1300x24" python3 -m unittest tests.test_painted_on"""
import os, sys, unittest
sys.path[:0] = [os.path.dirname(os.path.dirname(os.path.abspath(__file__))), os.path.dirname(os.path.abspath(__file__))]
from salaah.hadith_study.room import HadithStudy
from salaah.quran_room.room import QuranRoom
from salaah.dua_house.room import DuaHouse
from salaah.salaah_doors.screen import Arches


class TheMatIsPainted(unittest.TestCase):
    def test_nothing_is_switched_back_to_3d(self):
        for room in (Arches, QuranRoom, HadithStudy, DuaHouse):
            with self.subTest(room.__name__):
                self.assertIs(True, room.paintings)


if __name__ == "__main__":
    unittest.main()
