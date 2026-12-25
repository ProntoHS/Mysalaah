"""Mosque Explorer (3.34): the walk round a mosque, on the Knowledge menu.

The game itself is salaah/mosque_explorer/, which knows nothing about this app. Everything that
joins the two is here: what it is told when it opens, and every way the mat takes the screens back.

It draws with OpenGL in a window of its own over the big screen. NOTHING THE APP SHOWS CAN BE SEEN
OVER THAT WINDOW, so whatever has something to say -- a prayer time, the sleep warning, the
shutdown question, an update -- closes it first (ui.close_the_explorer).
"""
from __future__ import annotations

import importlib
import sys

from . import theme
from .qt import API, QtCore, QtWidgets
from .render import Fonts

#: How long the graphics have to draw a first frame before the mat gives up and takes the screen
#: back. With nothing drawn there is no Close button to press.
FIRST_FRAME_MS = 8000

#: The prayer clocks on the wall, in the order they hang. Jumu'ah is prayed in Dhuhr's time.
CLOCKS = ("fajr", "dhuhr", "asr", "maghrib", "isha", "dhuhr")


def load():
    """The game's module. Raises ImportError where this Qt cannot do OpenGL."""
    importlib.import_module(API + ".QtOpenGL")
    return importlib.import_module("salaah.mosque_explorer")


class Explorer(QtCore.QObject):
    def __init__(self, window):
        super().__init__(window)
        self.win = window
        self.game = None
        self.is_open = False
        self.blank = None          # what stands where the Knowledge menu was, so its film stops
        self.watch = QtCore.QTimer(self)
        self.watch.setSingleShot(True)
        self.watch.timeout.connect(self._nothing_drawn)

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

    def _make(self, pack, lang: str, font: str):
        azaan = self.win.azaan_file
        game = pack.MosqueExplorer(
            lang, theme.mode(), font, times=self.clock_times(),
            progress=dict(self.win.settings.explorer) or None,
            azaan=str(azaan) if azaan.is_file() else None, parent=self)
        game.closed.connect(self._closed)
        game.view.broke.connect(self._broke)
        game.progressChanged.connect(self._keep)
        return game

    # ---- open and shut ----
    def open(self) -> None:
        if self.is_open:
            return
        win = self.win
        pack = load()
        lang = self.words_language()
        arabic = Fonts.arabic(win.settings.arabic_font)
        pack.view.ARABIC_FONT = pack.side.ARABIC_FONT = arabic
        font = self.face(pack, lang)
        if self.game is not None and self.game.view.failed:
            self.game.deleteLater()
            self.game = None
        if self.game is None:
            self.game = self._make(pack, lang, font)
        else:
            self.game.set_look(lang, theme.mode(), font)
            times = self.clock_times()
            if times:
                self.game.view.set_times(times)
        self.game.sound.set_volume(self.level())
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
        if self.blank is not None and win.corner_screen.currentWidget() is self.blank \
                and win.knowledge_menu is not None:
            win.corner_screen.setCurrentWidget(win.knowledge_menu)
        win.stir()

    def _keep(self, progress: dict) -> None:
        self.win.settings.explorer = dict(progress)
        self.win.persist()

    # ---- when it cannot be drawn ----
    def _nothing_drawn(self) -> None:
        if self.is_open and not self.game.view.ready:
            self.game.view.failed = True
            self._broke("nothing was drawn")

    def _broke(self, why: str) -> None:
        print(f"mosque explorer closed: {why}", file=sys.stderr)
        self.close()
        self.win.say_it_cannot_run()
