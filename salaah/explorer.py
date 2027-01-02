"""The nine 3D games, and since 3.39 the Wu'du Guide: Mosque Explorer (3.34); Umrah Explorer, Hajj Explorer and Build upon Five
(3.35); Time Keeper and the Bridge of Salaah (3.36); Living Jigsaws, Light to the Ka'bah and the
Walk to the Mosque (3.37).

Each game itself is a package (salaah/mosque_explorer/ and the eight beside it) that knows nothing
about this app. Everything that joins them is here: what each is told when it opens, and every way
the mat takes the screens back.

Each draws with OpenGL in a window of its own over the big screen. NOTHING THE APP SHOWS CAN BE SEEN
OVER THAT WINDOW, so whatever has something to say -- a prayer time, the sleep warning, the
shutdown question, an update -- closes it first (ui.close_the_explorer).
"""
from __future__ import annotations

import importlib
import sys
from datetime import datetime, timedelta

from . import theme
from .buttons import BACK, NEXT
from .looking import LOOK
from .qt import API, QtCore, QtWidgets
from .render import Fonts

#: How long the graphics have to draw a first frame before the mat gives up and takes the screen
#: back. With nothing drawn there is no Close button to press.
FIRST_FRAME_MS = 8000

#: The prayer clocks on the wall, in the order they hang. Jumu'ah is prayed in Dhuhr's time.
CLOCKS = ("fajr", "dhuhr", "asr", "maghrib", "isha", "dhuhr")


#: The mat's own paintings, for Living Jigsaws: the file in assets/children/ and its title's key.
#: ADD ONLY AT THE END. A saved puzzle remembers its painting by number.
PAINTINGS = (
    ("kaaba-jigsaw.png", "journey_jigsaw.kaaba"),
    ("journey-jigsaw.png", "journey_jigsaw.journey"),
    ("ramadan-iftar-jigsaw.png", "journey_jigsaw.ramadan_iftar"),
    ("eid-prayer-jigsaw.png", "journey_jigsaw.eid_prayer"),
    ("quran-rehal-jigsaw.png", "journey_jigsaw.quran_rehal"),
    ("mosque-fountain-jigsaw.png", "journey_jigsaw.mosque_fountain"),
    ("quran-arches-jigsaw.png", "journey_jigsaw.quran_arches"),
    ("iftar-courtyard-jigsaw.png", "journey_jigsaw.iftar_courtyard"),
)

#: Build upon Five sounds no azaan of its own this close to a real one, either side.
NEAR_A_PRAYER = timedelta(minutes=2)


def load(package: str = "mosque_explorer"):
    """A game's module. Raises ImportError where this Qt cannot do OpenGL."""
    importlib.import_module(API + ".QtOpenGL")
    return importlib.import_module("salaah." + package)


class Explorer(QtCore.QObject):
    """Mosque Explorer, and what the other three share with it."""
    PACKAGE = "mosque_explorer"
    GAME = "MosqueExplorer"
    KEPT = "explorer"              # the field of the settings its progress goes in
    NAME = "mosque explorer"       # for the log

    def __init__(self, window):
        super().__init__(window)
        self.win = window
        self.game = None
        self.is_open = False
        self.back_to = None        # set once, when another game led here (3.37)
        self.came_from = None      # where it went back to the last time it closed (3.43)
        self.blank = None          # what stands where the Knowledge menu was, so its film stops
        self.watch = QtCore.QTimer(self)
        self.watch.setSingleShot(True)
        self.watch.timeout.connect(self._nothing_drawn)
        LOOK.changed.connect(self._look_kept)

    # ---- what it is told ----
    def words_language(self) -> str:
        """An Arabic mat reads this game in English. Harry, 24 December 2026: "arabic, use
        english". The Arabic names on the cards are in every language."""
        lang = self.win.settings.lang
        return "en" if lang == "ar" else lang

    def clock_times(self):
        times = self.win.prayer_times()
        hours = [times.get(name) for name in CLOCKS]
        if any(t is None for t in hours):
            return None
        return [(t.hour, t.minute) for t in hours]

    def level(self) -> int:
        """All of it, or none: the app sets the whole system's volume, so passing its number on
        as well would turn the game down twice."""
        return 100 if self.win.settings.recitation else 0

    def face(self, pack, lang: str) -> str:
        words = []

        def walk(node):
            if isinstance(node, str):
                words.append(node)
            elif isinstance(node, dict):
                for value in node.values():
                    walk(value)
            elif isinstance(node, list):
                for value in node:
                    walk(value)

        walk(pack.load_words(lang))
        return Fonts.for_panel("".join(words))

    def kept(self):
        return dict(getattr(self.win.settings, self.KEPT)) or None

    def azaan(self):
        azaan = self.win.azaan_file
        return str(azaan) if azaan.is_file() else None

    def extra(self) -> dict:
        """What this game is told that the others are not."""
        return {"times": self.clock_times()}

    def _make(self, pack, lang: str, font: str):
        game = getattr(pack, self.GAME)(lang, theme.mode(), font, progress=self.kept(),
                                        azaan=self.azaan(), parent=self, **self.extra())
        game.closed.connect(self._closed)
        game.view.broke.connect(self._broke)
        game.progressChanged.connect(self._keep)
        return game

    def _again(self, game) -> None:
        """Opened a second time: anything that may have changed since it was made."""
        times = self.clock_times()
        if times:
            game.view.set_times(times)

    def menu(self):
        """The menu it was opened from, to go back to: the children's since 3.64."""
        return self.win.children_menu

    def arabic_face(self, pack, family: str) -> None:
        pack.view.ARABIC_FONT = pack.side.ARABIC_FONT = family

    def _loudness(self) -> None:
        self.game.sound.set_volume(self.level())

    # ---- which way a sliding finger turns you: one choice for the five walking games (3.55) ----
    def _look_told(self) -> None:
        win = self.win
        words = win.packs.get(self.words_language(), win.english)
        LOOK.swapped = win.settings.swap_look
        LOOK.words = (words.t("look.picture", win.english), words.t("look.point", win.english))

    def _look_kept(self) -> None:
        if self.is_open:
            self.win.settings.swap_look = LOOK.swapped
            self.win.persist()

    # ---- open and shut ----
    def open(self) -> None:
        if self.is_open:
            return
        win = self.win
        pack = load(self.PACKAGE)
        lang = self.words_language()
        self.arabic_face(pack, Fonts.arabic(win.settings.arabic_font))
        font = self.face(pack, lang)
        if self.game is not None and self.game.view.failed:
            self.game.deleteLater()
            self.game = None
        if self.game is None:
            self.game = self._make(pack, lang, font)
        else:
            self.game.set_look(lang, theme.mode(), font)
            self._again(self.game)
        self._loudness()
        self._look_told()
        self.is_open = True
        # Nothing else is heard or animated while it is up.
        win.quieten()
        win.radio_screen.stop()
        win.effects.stop()
        if self.blank is None or win.corner_screen.indexOf(self.blank) < 0:
            self.blank = QtWidgets.QWidget()
            win.corner_screen.addWidget(self.blank)
        win.corner_screen.setCurrentWidget(self.blank)
        screen = win.screen()
        if win.side is not None:
            self.game.open(screen, lend=win.side.show_game)
        else:
            self.game.open(screen)
        self.watch.start(FIRST_FRAME_MS)

    def close(self) -> None:
        """Take the screens back. Safe to call whether it is open or not."""
        if self.is_open:
            self.game.close()          # ends in _closed

    def _closed(self) -> None:
        if not self.is_open:
            return
        self.is_open = False
        self.watch.stop()
        self.game.sound.stop()
        win = self.win
        if win.side is not None:
            win.side.show_idle()
        # Back to the menu it was opened from, unless something else has already moved on.
        back, self.back_to = self.back_to or self.menu(), None
        self.came_from = back
        if self.blank is not None and win.corner_screen.currentWidget() is self.blank \
                and back is not None:
            win.corner_screen.setCurrentWidget(back)
        win.stir()

    def _keep(self, progress: dict) -> None:
        setattr(self.win.settings, self.KEPT, dict(progress))
        self.win.persist()

    # ---- when it cannot be drawn ----
    def _nothing_drawn(self) -> None:
        if self.is_open and not self.game.view.ready:
            self.game.view.failed = True
            self._broke("nothing was drawn")

    def _broke(self, why: str) -> None:
        print(f"{self.NAME} closed: {why}", file=sys.stderr)
        self.close()
        self.win.say_it_cannot_run()


class Umrah(Explorer):
    PACKAGE, GAME, KEPT, NAME = "umrah_explorer", "UmrahExplorer", "umrah", "umrah explorer"

    def extra(self) -> dict:
        return {}

    def _again(self, game) -> None:
        pass

    def menu(self):
        """On the children's menu since 3.46."""
        return self.win.children_menu


class Hajj(Umrah):
    PACKAGE, GAME, KEPT, NAME = "hajj_explorer", "HajjExplorer", "hajj", "hajj explorer"


class BuildUponFive(Umrah):
    """The children's game. It sounds with the other games' noises: Settings' Game sounds switch
    silences it, which the three walks do not heed."""
    PACKAGE, GAME, KEPT, NAME = "pillars_five", "PillarsFive", "build_five", "build upon five"

    def level(self) -> int:
        return super().level() if self.win.settings.game_sounds else 0

    def may_call(self, near: timedelta = NEAR_A_PRAYER) -> bool:
        """Not an azaan of a game's own this close to a real one, either side."""
        now = datetime.now()
        for day in (-1, 0, 1):
            times = self.win.prayer_times(now + timedelta(days=day))
            for name in CLOCKS:
                at = times.get(name)
                if at is None:
                    continue
                if abs(datetime.combine(now.date() + timedelta(days=day), at) - now) <= near:
                    return False
        return True

    def _make(self, pack, lang: str, font: str):
        game = super()._make(pack, lang, font)
        game.may_call = self.may_call
        return game

    def menu(self):
        return self.win.children_menu


class TimeKeeper(BuildUponFive):
    """The children's game of the prayer times (3.36). It is told where the mat is, the mat's own
    times and which school's Asr, and its azaan is held back near a real one, as above."""
    PACKAGE, GAME, KEPT, NAME = "times_keeper", "TimesKeeper", "time_keeper", "time keeper"

    def asr(self) -> int:
        """The shadow's length at Asr, in sticks: twice for the Hanafi school, once otherwise."""
        return 2 if self.win.settings.school == "hanafi" else 1

    def _place(self, game) -> None:
        """Today's times, every time it opens: the game draws its own sky from the place."""
        times = self.win.prayer_times()
        given = {name: times.get(name) for name in ("fajr", "dhuhr", "asr", "maghrib", "isha")}
        settings = self.win.settings
        game.set_place(settings.latitude, settings.longitude,
                       given if all(given.values()) else None)

    def _make(self, pack, lang: str, font: str):
        self.school = self.asr()
        game = super()._make(pack, lang, font)
        self._place(game)
        return game

    def _again(self, game) -> None:
        self._place(game)

    def extra(self) -> dict:
        return {"asr": self.asr()}

    def open(self) -> None:
        # The school is set when the game is made, so a changed setting means a new one.
        if self.game is not None and not self.is_open and self.school != self.asr():
            self.game.deleteLater()
            self.game = None
        super().open()


class Bridge(BuildUponFive):
    """The children's game of the order of the prayer (3.36). It has no azaan: it comes before the
    prayer. The pictures on its stones are of whoever Settings says is praying."""
    PACKAGE, GAME, KEPT, NAME = "salaah_bridge", "SalaahBridge", "bridge", "bridge of salaah"

    def _make(self, pack, lang: str, font: str):
        game = getattr(pack, self.GAME)(lang, theme.mode(), font, progress=self.kept(),
                                        who=self.win.settings.figure, parent=self)
        game.closed.connect(self._closed)
        game.view.broke.connect(self._broke)
        game.progressChanged.connect(self._keep)
        game.view.set_who(self.win.settings.figure)     # a saved game remembers whose it was
        return game

    def _again(self, game) -> None:
        game.view.set_who(self.win.settings.figure)


class Jigsaws(BuildUponFive):
    """Living Jigsaws (3.37). It has no azaan. The mat's own eight paintings are among its puzzles."""
    PACKAGE, GAME, KEPT, NAME = "living_jigsaws", "LivingJigsaws", "living_jigsaws", "living jigsaws"

    def paintings(self) -> list:
        """(file, title), ALWAYS IN THE SAME ORDER: a saved puzzle remembers its painting by
        number. An Arabic mat reads this game in English, so the titles are English there too."""
        lang = self.words_language()
        packs = self.win.packs
        english = self.win.english
        words = packs.get(lang, english)
        return [(str(self.win.assets / "children" / name), words.t(key, english))
                for name, key in PAINTINGS]

    def _make(self, pack, lang: str, font: str):
        self.made_in = lang
        game = getattr(pack, self.GAME)(lang, theme.mode(), font, progress=self.kept(),
                                        paintings=self.paintings(), parent=self)
        game.closed.connect(self._closed)
        game.view.broke.connect(self._broke)
        game.progressChanged.connect(self._keep)
        return game

    def _again(self, game) -> None:
        pass

    def open(self) -> None:
        # The paintings' titles are given when the game is made, so a new language means a new one.
        if self.game is not None and not self.is_open and self.made_in != self.words_language():
            self.game.deleteLater()
            self.game = None
        super().open()


class KaabaLight(BuildUponFive):
    """Light to the Ka'bah (3.37). It is told where the mat is. The first line of the azaan is its
    ending, held back near a real one."""
    PACKAGE, GAME, KEPT, NAME = "kaaba_light", "KaabaLight", "kaaba_light", "light to the kaaba"

    def home(self):
        settings = self.win.settings
        return settings.latitude, settings.longitude, settings.place or ""

    def _make(self, pack, lang: str, font: str):
        # HOME BEFORE PROGRESS, which the game's own constructor sees to: a saved game can
        # include the user's town.
        game = getattr(pack, self.GAME)(lang, theme.mode(), font, progress=self.kept(),
                                        azaan=self.azaan(), home=self.home(), parent=self)
        game.closed.connect(self._closed)
        game.view.broke.connect(self._broke)
        game.progressChanged.connect(self._keep)
        self._hold_back(game.sound)
        return game

    def _hold_back(self, sound):
        """Asked at the moment of the call, not when the game was opened."""
        real = sound.begin_azaan

        def begin(*whole):
            sound.azaan = self.azaan() if self.may_call() else None
            return real(*whole)

        sound.begin_azaan = begin
        return real, begin

    def _again(self, game) -> None:
        game.set_home(*self.home())


class Walk(KaabaLight):
    """The Walk to the Mosque (3.37). Its azaan is held back for five minutes either side of a real
    one, which is what its brief asks, and its last page can lead on into Mosque Explorer."""
    PACKAGE, GAME, KEPT, NAME = "mosque_walk", "MosqueWalk", "mosque_walk", "walk to the mosque"
    CLEAR_OF_A_PRAYER = timedelta(minutes=5)

    def may_call(self, near: timedelta = None) -> bool:
        return super().may_call(near or self.CLEAR_OF_A_PRAYER)

    def _make(self, pack, lang: str, font: str):
        game = getattr(pack, self.GAME)(lang, theme.mode(), font, progress=self.kept(),
                                        azaan=self.azaan(), can_enter=True, parent=self)
        game.closed.connect(self._closed)
        game.view.broke.connect(self._broke)
        game.progressChanged.connect(self._keep)
        game.enterMosque.connect(self._go_inside)
        real, begin = self._hold_back(game.sound)
        # The view's signal was tied to the sound's own method when the game was made.
        game.view.called.disconnect(real)
        game.view.called.connect(begin)
        return game

    def _again(self, game) -> None:
        pass

    def _go_inside(self) -> None:
        """'Go inside the mosque'. The walk has closed itself; its Close comes back here."""
        self.win.open_a_walk("explorer")
        inside = self.win.walks.get("explorer")
        if inside is not None and inside.is_open:
            inside.back_to = self.came_from or self.menu()


class Guide(BuildUponFive):
    """The Wu'du Guide (3.39), on the second page of the children's menu. It keeps no progress, and
    offers two of its three ways: "At the basin" is left out, because it asks for the mat to be
    running beside somebody washing (Harry, 25 December 2026: "leave out at the basin")."""
    PACKAGE, GAME, KEPT, NAME = "wudu_guide", "WuduGuide", "", "wu'du guide"
    WAYS = ("learn", "own")

    def arabic_face(self, pack, family: str) -> None:
        self.family = family            # given to the guide when it is made

    def _make(self, pack, lang: str, font: str):
        self.made_with = self.family
        content = self.win.assets / "content" / "topics" / "wudu.json"
        game = getattr(pack, self.GAME)(lang, theme.mode(), font, self.family,
                                        content=str(content), parent=self)
        game.view.ways = self.WAYS
        game.closed.connect(self._closed)
        game.view.broke.connect(self._broke)
        game.goToPrayer.connect(self.win.go_to_prayers)
        return game

    def _again(self, game) -> None:
        pass

    def _loudness(self) -> None:
        # On or off, for its sounds are played beside the app: see Explorer.level.
        self.game.sound.on = self.level() > 0

    def open(self) -> None:
        # The Arabic face is given when the guide is made, so a new one means a new guide.
        if (self.game is not None and not self.is_open
                and self.made_with != Fonts.arabic(self.win.settings.arabic_font)):
            self.game.deleteLater()
            self.game = None
        super().open()

    def ring(self, action: str) -> None:
        if action == NEXT:
            self.game.next()
        elif action == BACK:
            self.game.back()

    def menu(self):
        return self.win.children_menu


#: The tile that opens each, by the name the menu gives it. "pillars" is the box the old Five
#: Pillars game had on the children's menu.
BY_TILE = {"explorer": Explorer, "umrahexplorer": Umrah, "hajjexplorer": Hajj, "pillars": BuildUponFive,
           "timekeeper": TimeKeeper, "bridge": Bridge,
           "jigsaw": Jigsaws, "qiblaquest": KaabaLight, "mosque": Walk,
           "wuduguide": Guide}
