"""The salaah pages and the Qur'an room (3.38).

Both are packages that know nothing about this app (salaah/salaah_doors/ and salaah/quran_room/).
Everything that joins them is here. Each has its drawings or its list behind it: where a screen cannot
draw in 3D, the mat behaves as it did before.

The walk into an arch and the movement in the Qur'an room each have a window of their own ABOVE EVERY
WIDGET, so whatever wants the screen stops them first (Rooms.stop_moving).
"""
from __future__ import annotations

import os
import sys
import time
from datetime import datetime

from . import saver, theme
from .buttons import BACK, NEXT
from .prayer_times import day_fraction
from .duamenu import SAYINGS
from .audio import Span
from .dua_house import DuaHouse, Panel as HousePanel, Through, load as load_duas
from .dua_house.places import KINDS
from .hadith_study import HadithStudy, Panel as StudyPanel, load as load_sayings
from .local_mosques import LocalMosques, Panel as NearPanel, Places as MosqueList
from .our_world import OurWorld, Panel as WorldPanel, Towns
from .qt import QtCore
from .quran_room import Panel, Places, QuranRoom
from .render import Fonts
from .salaah_doors import Arches, Parts, Prayed, Walk

#: The two ways the thirty parts are divided. See quran_room/juz.py.
DIVISIONS = ("madinah", "indopak")

#: How often the place is written down again while a page is just being looked at, in ms.
LOOK_EVERY = 5000


def own_timezone() -> str:
    """The name of the clock this mat is set to, for the World; "" where it has none."""
    try:
        return os.path.realpath("/etc/localtime").split("zoneinfo/", 1)[1]
    except (IndexError, OSError):
        return ""


def door_theme() -> str:
    return theme.mode()


class Rooms(QtCore.QObject):
    def __init__(self, window):
        super().__init__(window)
        self.win = window
        self.walk = Walk(window)
        self.prayed = Prayed(window.settings.prayed)
        self.praying = None          # (prayer, which part) while a prayer is on
        self.parts = None            # the 7" beside a hall, made when first needed
        self.room = None
        self.panel = None
        self.study = None            # the Hadith page (3.39)
        self.study_panel = None
        self.house = None            # the house of du'as (3.40)
        self.house_panel = None
        self.near = None             # Mosques near you (3.41)
        self.near_panel = None
        self.world = None            # the World (3.41); None: the turning globe of before
        self.world_panel = None
        self.places = Places(window.settings.quran_places)
        self.came_from = "list"      # where the reader's Back goes
        self.looking = QtCore.QTimer(self)
        self.looking.setInterval(LOOK_EVERY)
        self.looking.timeout.connect(self.look_at)

    # ---- stopping ----
    def stop_moving(self) -> None:
        """The walk and the Qur'an room's movement. The page underneath has already changed."""
        if self.walk.running:
            self.walk.stop()
        for screen in (self.room, self.study, self.house):
            glide = getattr(screen, "glide", None)
            if glide is not None and glide.running:
                glide.stop()

    # ---- the salaah pages ----
    def arches(self, kinds=None):
        """The mosque, or one prayer's hall. None where this screen cannot draw it."""
        screen = Arches(kinds, theme=door_theme, clock_font=Fonts.english_family)
        if screen.ready:
            return screen
        screen.deleteLater()
        return None

    def words_lang(self) -> str:
        """The Arabic pack is never given new strings: its new screens are in English, and so
        laid out left to right."""
        lang = self.win.settings.lang
        return "en" if lang == "ar" else lang

    def face(self) -> str:
        """The face for the new panels. Urdu needs one that can join its letters (3.25)."""
        if self.words_lang() == "ur":
            return Fonts.arabic("noto")
        return self.win.pack_face()

    def fajr(self, now: datetime):
        return self.win.prayer_times(now).get("fajr")

    def dress_hall(self, pid: str, screen, entries) -> None:
        """The lamps, and the 7" beside it."""
        now = datetime.now()
        done = self.prayed.today(pid, now, self.fajr(now))
        screen.set_done(done)
        if self.win.side is None:
            return
        if self.parts is None:
            self.parts = Parts(lang=self.words_lang(), theme=door_theme,
                               font=self.face())
            self.parts.chosen.connect(self._from_the_parts)
        rakats = []
        for entry in entries:
            unit = self.win.content.units.get(entry.unit_id)
            rakats.append(unit.rakats if unit else 0)
        self.parts.show_prayer(pid, [e.kind for e in entries], rakats, done)

    def _from_the_parts(self, name: str) -> None:
        """A row on the 7" is the same as its arch."""
        win = self.win
        if not win.asleep and win.stack.currentWidget() is win.pick and win.notice is None:
            win.stir()
            win.touched_unit(win.prayer, name)

    def began(self, prayer: str, entry) -> None:
        entries = self.win.school.prayers.get(prayer, [])
        # BY WHICH ONE IT IS, not by what it is: two parts of a prayer can read the same.
        at = next((i for i, e in enumerate(entries) if e is entry), None)
        self.praying = None if at is None else (prayer, at)

    def finished(self) -> tuple[str, str] | None:
        """A prayer was followed to its last page: its lamp is lit. Returns which, and the kind of part it was."""
        if self.praying is None:
            return None
        now = datetime.now()
        prayer, part = self.praying
        self.prayed.mark(prayer, part, now, self.fajr(now))
        self.praying = None
        self.win.settings.prayed = self.prayed.dump()
        self.win.persist()
        return prayer, self.win.school.prayers[prayer][part].kind

    # ---- the Qur'an room ----
    def build_room(self):
        """The room, for the corner's stack; None if there is no Qur'an on this mat.
        Called again when the screens are rebuilt, so last time's are let go first."""
        win = self.win
        for name in ("panel", "parts"):
            old = getattr(self, name)
            if old is not None and win.side is not None:
                win.side.stack.removeWidget(old)
                old.deleteLater()
            setattr(self, name, None)
        self.room = None
        if not win.quran.there:
            return None
        look = dict(lang=self.words_lang(), theme=door_theme, font=self.face(),
                    arabic_font=Fonts.arabic(win.settings.arabic_font),
                    division=self.division())
        self.room = QuranRoom(win.quran.index, self.places, side=win.side is not None, **look)
        self.room.opened.connect(self.open_from_the_room)
        self.room.looked.connect(self._looked)
        self.room.moved.connect(self._moved)
        if win.side is not None:
            self.panel = Panel(win.quran.index, self.places, **look)
            self.panel.opened.connect(self.open_from_the_panel)
            self.panel.bookcase.connect(self._to_the_bookcase)
            self.panel.shelf.connect(self._to_the_shelf_of)
            self.panel.listen.connect(self._listen)
            self.panel.stopped.connect(self._hush)
            self.panel.again.connect(self.start_the_surah_again)
            self.panel.changed.connect(self.save_places)
            self.panel.divisions = [(d, win.t(f"settings.juz_{d}")) for d in DIVISIONS]
            self.panel.divided.connect(self.set_division)
        return self.room

    def division(self) -> str:
        chosen = self.win.settings.juz_division
        return chosen if chosen in DIVISIONS else DIVISIONS[0]

    def set_division(self, division: str) -> None:
        self.win.settings.juz_division = division
        self.win.persist()
        for screen in (self.room, self.panel):
            if screen is not None:
                screen.division = self.division()
                screen.update()

    @property
    def ready(self) -> bool:
        return self.room is not None and self.room.ready

    def enter_the_room(self) -> bool:
        """The Qur'an tile. False where it cannot be drawn: the list opens instead."""
        if not self.ready:
            return False
        win = self.win
        self.room.to_the_shelf()
        if self.panel is not None:
            self.panel.show_choosing()
        self.room.set_sky(*win.the_sky())
        win.corner_screen.setCurrentWidget(self.room)
        win.stack.setCurrentWidget(win.corner_page)
        self.sync()
        return True

    def open_from_the_room(self, surah: int, verse: int = 1) -> None:
        win = self.win
        if win.asleep or win.playing:
            return
        win.stir()
        current = win.corner_screen.currentWidget()
        if current is not win.reader:
            self.came_from = "list" if current is win.surah_list else "room"
        win.open_surah(surah, verse)

    def open_from_the_panel(self, surah: int, verse: int = 1) -> None:
        """Chosen on the 7". With the room on the big screen its book comes down to the stand,
        as if it had been touched there; from anywhere else it just opens."""
        win = self.win
        if win.asleep or win.playing:
            return
        if self.ready and win.showing(self.room):
            self.room.open(surah, verse)
        else:
            self.open_from_the_room(surah, verse)

    def _to_the_bookcase(self, case: int) -> None:
        if self._show_the_room():
            self.room.go_to(case)

    def _to_the_shelf_of(self, view: str) -> None:
        if self._show_the_room():
            self.room.show_shelf(view)

    def _show_the_room(self) -> bool:
        """The shelf was asked for on the 7". The big screen may be on the list of surahs."""
        win = self.win
        if win.asleep or win.playing or not self.ready:
            return False
        win.stir()
        if not win.showing(self.room):
            win.corner_screen.setCurrentWidget(self.room)
        return True

    def open_from_the_list(self, surah: int) -> None:
        self.places.opened(surah)
        self.save_places()
        self.came_from = "list"
        self.win.open_surah(surah, self.places.back_to(surah))

    def leave_the_reader(self) -> None:
        """The reading page's Back: to wherever it was opened from."""
        win = self.win
        self.places.closed()
        if self.came_from != "room" or not self.ready:
            win.open_corner_list()
            return
        win.reader.stop_reciting()
        self.room.refresh()
        if self.panel is not None:
            self.panel.show_choosing(self.room.juz)
        win.corner_screen.setCurrentWidget(self.room)

    def ring_in_the_room(self) -> bool:
        """The ring's middle button: put the volume back, or leave the room. True if it was ours."""
        win = self.win
        if self.room is None or not win.showing(self.room):
            return False
        if not self.room.go_back():
            win.go_home()
        return True

    def _looked(self, juz) -> None:
        if self.panel is not None:
            self.panel.show_choosing(juz)

    def _moved(self, view: str, case: int) -> None:
        """Which shelf the big screen is at, for the 7"."""
        if self.panel is not None:
            self.panel.show_shelf(view, case)

    def _listen(self, repeat) -> None:
        if self.win.showing(self.win.reader):
            self.win.stir()
            self.win.reader.listen(repeat)
        elif self.panel is not None:
            self.panel.set_playing(None)

    def _hush(self) -> None:
        self.win.reader.stop_reciting()

    def stopped_at(self, surah: int, verse: int, seconds: float) -> None:
        """The voice has been stopped part way: where, so that this surah goes on from there (3.48)."""
        self.places.heard_to(surah, verse, seconds)
        self.save_places()

    def said_to_the_end(self, surah: int) -> None:
        self.places.finished(surah)
        self.save_places()

    def start_the_surah_again(self) -> None:
        """"Start again" on the 7": the first verse, and quiet until it is asked for."""
        if not self.win.showing(self.win.reader):
            return
        self.win.stir()
        self.win.reader.start_again()
        self.places.start_again(self.win.reader.number)
        self.save_places()
        self.look_at()

    def playing(self, repeat, turn: bool = False) -> None:
        """What the reader is saying over and over, for the 7"."""
        if self.panel is not None:
            self.panel.set_playing(repeat, turn=turn)

    # ---- the place ----
    def look_at(self) -> None:
        """Write down the verse in front of the reader, and tell the 7"."""
        win = self.win
        reader = getattr(win, "reader", None)
        if reader is None or win.asleep or not win.showing(reader):
            return
        verse = reader.verse_in_front()
        if verse is None:
            return
        if self.places.look(reader.number, verse, time.monotonic()):
            self.save_places()
        if self.panel is not None:
            self.panel.show_reading(reader.number, verse)

    def save_places(self) -> None:
        self.win.settings.quran_places = self.places.dump()
        self.win.persist()

    # ---- the study ----
    def build_study(self):
        """The Hadith page, for the corner's stack; None if there are no hadiths on this mat."""
        win = self.win
        if self.study_panel is not None and win.side is not None:
            win.side.stack.removeWidget(self.study_panel)
            self.study_panel.deleteLater()
        self.study = self.study_panel = None
        try:
            sayings = load_sayings(win.assets / "content" / "hadith" / "hadith.json")
        except (OSError, ValueError, KeyError, TypeError) as why:
            print(f"hadith study: {why!r}; the drawn headings are used", file=sys.stderr)
            return None
        lang = self.words_lang()
        words = win.packs.get(lang, win.english)
        names = {cat: words.t(f"saying.{cat}", win.english) for cat in SAYINGS}
        saved = win.settings.hadith_study or (
            {"kept": [win.settings.hadith_kept]} if win.settings.hadith_kept else None)
        self.study = HadithStudy(sayings, saved=saved, side=win.side is not None, lang=lang,
                                 theme=door_theme, font=self.face(),
                                 arabic_font=Fonts.arabic(win.settings.arabic_font), names=names)
        self.study.changed.connect(self._keep_the_hadith)
        return self.study

    def _keep_the_hadith(self) -> None:
        now = self.study.dump()
        if now != self.win.settings.hadith_study:
            self.win.settings.hadith_study = now
            self.win.settings.hadith_kept = ""      # carried into the list; never brought back
            self.win.persist()

    @property
    def study_ready(self) -> bool:
        return self.study is not None and self.study.ready

    def enter_the_study(self) -> bool:
        """The Hadith tile. False where it cannot be drawn: the drawn headings open instead."""
        if not self.study_ready:
            return False
        win = self.win
        self.study.to_the_room()
        self.study.set_sky(*win.the_sky())
        win.corner_screen.setCurrentWidget(self.study)
        win.stack.setCurrentWidget(win.corner_page)
        self.sync()
        return True

    def ring_in_the_study(self, action: str) -> bool:
        """The ring on the Hadith page. The middle button reads on through the sheets, then puts
        them back one place at a time, then leaves. True if the press was ours."""
        win = self.win
        if self.study is None or action not in (NEXT, BACK) or not win.showing(self.study):
            return False
        if self.study.key is not None:
            moved = self.study.next() if action == NEXT else self.study.before()
            if not moved:
                self.study.go_back()
        elif not self.study.go_back():
            win.go_home()
        return True

    # ---- the house of du'as ----
    def build_house(self):
        """The house, for the corner's stack; None where it cannot be had, and then the du'a menu
        and board are used, as they were."""
        win = self.win
        self.hush_the_house()
        if self.house_panel is not None and win.side is not None:
            win.side.stack.removeWidget(self.house_panel)
            self.house_panel.deleteLater()
        self.house = self.house_panel = None
        lang = self.words_lang()
        words = win.packs.get(lang, win.english)
        names = {kind: words.t(f"dua.{kind}", win.english) for kind in KINDS}
        try:
            duas = load_duas(win.assets / "content" / "duas" / "duas.json", win.assets / "audio")
            if not duas.items:
                return None
            self.house = DuaHouse(duas, Through(win.recitation, Span), lang, theme=door_theme,
                                  font=self.face(),
                                  arabic_font=Fonts.arabic(win.settings.arabic_font), names=names,
                                  repeat=win.settings.dua_repeat,
                                  saved=win.settings.dua_house, side=win.side is not None,
                                  close=win.side is None,      # it is on the 7"
                                  arabic_only=win.settings.lang == "ar")
        except (OSError, ValueError, KeyError, TypeError) as why:
            print(f"house of du'as: {why!r}; the du'a menu is used", file=sys.stderr)
            return None
        self.house.left.connect(win.go_home)
        self.house.installEventFilter(self)
        self.house.changed.connect(self._keep_the_house)
        return self.house

    def _keep_the_house(self) -> None:
        """How often a du'a is repeated, and the ones kept and last opened. The house sends this
        for smaller things too, so it is written only when one of them is different."""
        if self.house is None:
            return
        kept, settings = self.house.dump(), self.win.settings
        unused = kept == {"kept": [], "last": None} and not settings.dua_house
        if settings.dua_repeat != self.house.repeat or (kept != settings.dua_house and not unused):
            settings.dua_repeat = self.house.repeat
            if not unused:
                settings.dua_house = kept
            self.win.persist()

    @property
    def house_ready(self) -> bool:
        return self.house is not None and self.house.ready

    def enter_the_house(self) -> bool:
        """The Du'as tile. False where it cannot be drawn: the menu opens instead."""
        if not self.house_ready:
            return False
        win = self.win
        self.house.to_the_street()
        self.tell_the_house()
        win.corner_screen.setCurrentWidget(self.house)
        win.stack.setCurrentWidget(win.corner_page)
        self.sync()
        return True

    def tell_the_house(self, now: datetime | None = None, times: dict | None = None) -> None:
        """The sky over the house, and which du'as are for now."""
        if self.house is None:
            return
        now = now or datetime.now()
        times = times or self.win.prayer_times(now)
        self.house.set_sky(*theme.evening(*day_fraction(now, times)))
        hours = {name: at.hour + at.minute / 60 for name, at in times.items() if at is not None}
        if all(n in hours for n in ("fajr", "sunrise", "dhuhr", "asr", "maghrib", "isha")):
            self.house.set_times(now.hour + now.minute / 60, hours)

    def hush_the_house(self) -> None:
        """Stop a du'a part way through: leaving, sleeping, the call to prayer."""
        if self.house is not None:
            self.house.voice.stop()

    def azaan(self, on: bool) -> None:
        """Nothing may sound over the call."""
        if self.house is not None:
            self.house.hush(on)
        if on:
            self.hush_the_world()

    @property
    def saying_a_dua(self) -> bool:
        return self.house is not None and self.house.voice.busy

    def eventFilter(self, _who, event) -> bool:
        """A tap on either screen while the house is moving ends the movement, and then does
        whatever the tap was for."""
        if self.house is not None and event.type() == QtCore.QEvent.Type.MouseButtonPress:
            self.house.hurry()
        return False

    def ring_in_the_house(self, action: str) -> bool:
        """The ring in the house: the middle button says the du'a that is open, or stops it; with
        none open it goes one place back, and from the street it leaves. True if the press was ours."""
        win = self.win
        if self.house is None or action not in (NEXT, BACK) or not win.showing(self.house):
            return False
        if action == NEXT and self.house.middle():
            return True
        if not self.house.go_back():
            win.go_home()
        return True

    # ---- Mosques near you, and the World (3.41) ----
    def build_outdoors(self) -> None:
        """Both new pages, or None for one that cannot be had: Local then lands on the holding
        page, and the World is the turning globe it was before."""
        win = self.win
        self.hush_the_world()
        for panel in (self.near_panel, self.world_panel):
            if panel is not None and win.side is not None:
                win.side.stack.removeWidget(panel)
                panel.deleteLater()
        self.near = self.near_panel = self.world = self.world_panel = None
        lang = self.words_lang()
        content = win.assets / "content"
        try:
            near = LocalMosques(MosqueList(content / "local" / "places.json"), lang, theme=door_theme,
                                font=self.face(), ask=self._ask_first,
                                side=win.side is not None)
            near.restore(win.settings.local_mosques)
            near.changed.connect(self._keep_our_mosque)
            near.left.connect(win.go_home)
            self.near = near
        except (OSError, ValueError, KeyError, TypeError) as why:
            print(f"mosques near you: {why!r}; not shown", file=sys.stderr)
        try:
            world = OurWorld(Towns(content / "cities.json"), lang, theme=door_theme,
                             font=self.face(), shadow=self._shadow(), ask=self._ask_first,
                             side=win.side is not None)
            world.calm = lambda: saver.still
            if world.ready and world.towns.all:
                world.restore(win.settings.our_world)
                world.changed.connect(self._keep_the_family)
                world.left.connect(win.go_home)
                self.world = world
            else:
                world.deleteLater()
        except (OSError, ValueError, KeyError, TypeError) as why:
            print(f"the world: {why!r}; the old globe is used", file=sys.stderr)

    def _shadow(self) -> int:
        """Whose Asr the World works out: the school chosen in Settings."""
        return 2 if self.win.settings.school == "hanafi" else 1

    def _ask_first(self, then) -> None:
        """The grown-ups' PIN, where one has been chosen, before our mosque, its time or a
        family's place is changed. The globe stands still first: while it turns it is drawn
        on a window that would lie over the PIN box."""
        self.hush_the_world()
        if not self.win.ask_a_grown_up(then):
            then()

    def _keep_our_mosque(self) -> None:
        self.win.settings.local_mosques = self.near.state()
        self.win.persist()

    def _keep_the_family(self) -> None:
        self.win.settings.our_world = self.world.state()
        self.win.persist()

    def _turn_to(self, page) -> None:
        win = self.win
        win.corner_screen.setCurrentWidget(page)
        win.stack.setCurrentWidget(win.corner_page)
        self.sync()

    def enter_near(self) -> bool:
        """The Local tile."""
        if self.near is None:
            return False
        settings = self.win.settings
        self.near.set_place(settings.latitude, settings.longitude)
        now = datetime.now()
        self.near.set_sky(*theme.evening(*day_fraction(now, self.win.prayer_times(now))))
        self._turn_to(self.near)
        return True

    def enter_world(self) -> bool:
        """The World tile. False where it cannot be drawn: the old globe opens instead."""
        if self.world is None:
            return False
        settings = self.win.settings
        self.world.set_shadow(self._shadow())
        self.world.set_place(settings.latitude, settings.longitude, settings.place,
                             own_timezone())
        self.world.set_mats(*self._mats())
        self._turn_to(self.world)
        return True

    def _mats(self) -> tuple[int, list]:
        """How many mats have checked in, and roughly where the others are. Nothing at all
        unless this mat is on the map itself."""
        settings = self.win.settings
        if not settings.on_the_map:
            return 0, []
        from . import onthemap
        here = (onthemap.whole(settings.latitude), onthemap.whole(settings.longitude))
        others, dropped = [], False
        for north, east in onthemap.remembered():
            if not dropped and (north, east) == here:     # this mat's own row, once
                dropped = True
                continue
            others.append((float(north), float(east)))
        return len(others) + 1, others

    def hush_the_world(self) -> None:
        """Stand the globe still at once: leaving, the call to prayer, shutting down."""
        if self.world is not None:
            self.world.hush()

    def ring_outdoors(self, action: str) -> bool:
        """The ring on either page. Back goes one step and then leaves. The middle button goes
        to the next mosque of the five, or sets the globe going round and stops it."""
        win = self.win
        for page in (self.near, self.world):
            if page is None or action not in (NEXT, BACK) or not win.showing(page):
                continue
            if action == BACK:
                if not page.go_back():
                    win.go_home()
            elif page is self.world:
                page.do(("watch",))
            elif page.shown:
                keys = [place.key for _, _, place in page.shown]
                after = keys.index(page.key) + 1 if page.key in keys else 0
                page.pick(keys[after % len(keys)])
            return True
        return False

    # ---- which panel the 7" has ----
    def sync(self, _index: int = 0) -> None:
        """Called whenever either stack changes page: the 7" goes with what is on the big one."""
        win = self.win
        front = win.stack.currentWidget()
        corner = getattr(win, "corner_screen", None)
        current = None
        if corner is not None and front is getattr(win, "corner_page", None):
            current = corner.currentWidget()
        reading = current is not None and current is win.reader
        if reading and self.room is not None:
            if not self.looking.isActive():
                self.looking.start()
        elif self.looking.isActive():
            self.looking.stop()
            self.places.closed()          # left by any door: a glance next time is a glance
        side = win.side
        if side is None:
            return
        shown = side.stack.currentWidget()
        in_hall = (win.prayer_mosque_is_a_hall() and front is win.pick)
        in_quran = self.ready and current is not None and (
            current is self.room or current is win.reader or current is win.surah_list)
        if self.near is not None and current is self.near:
            if self.near_panel is None:
                self.near_panel = NearPanel(self.near)
            if shown is not self.near_panel:
                side.show_game(self.near_panel)
        elif self.world is not None and current is self.world:
            if self.world_panel is None:
                self.world_panel = WorldPanel(self.world)
            if shown is not self.world_panel:
                side.show_game(self.world_panel)
        elif self.house is not None and current is self.house:
            # Made when first wanted, like the study's.
            if self.house_panel is None:
                self.house_panel = HousePanel(self.house, close=True)
                self.house_panel.installEventFilter(self)
            if shown is not self.house_panel:
                side.show_game(self.house_panel)
        elif self.study is not None and current is self.study:
            # Made when first wanted: a panel with no window of its own yet is a top-level
            # widget, and one made for a study nobody opens would lie about as such.
            if self.study_panel is None:
                self.study_panel = StudyPanel(self.study)
            if shown is not self.study_panel:
                side.show_game(self.study_panel)
        elif in_hall and self.parts is not None:
            if shown is not self.parts:
                side.show_game(self.parts)
        elif in_quran and self.panel is not None:
            if current is not win.reader:
                if self.panel.surah is not None:
                    self.panel.show_choosing(self.room.juz if current is self.room else None)
            if shown is not self.panel:
                side.show_game(self.panel)
            if reading:
                self.look_at()
        elif shown is not None and shown in (
                self.parts, self.panel, self.study_panel, self.house_panel,
                self.near_panel, self.world_panel):
            side.show_idle()

    def set_arabic(self, family: str) -> None:
        for screen in (self.room, self.panel, self.study, self.house):
            if screen is not None:
                screen.arabic = family
                screen.lines = None
                screen.still = None
                screen.update()
        for panel in (self.study_panel, self.house_panel):
            if panel is not None:
                panel.update()

    def follow_theme(self) -> None:
        for screen in (self.parts, self.panel, self.study, self.study_panel,
                       self.house, self.house_panel, self.near, self.near_panel,
                       self.world, self.world_panel):
            if screen is not None:
                screen.follow_theme()
