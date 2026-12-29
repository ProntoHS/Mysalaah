"""Build upon Five: find the things that belong to the five pillars of Islam, and build the pillars with them.

    from pillars_five import PillarsFive
    game = PillarsFive(lang='en', theme='colour')
    game.closed.connect(back_to_menu)
    game.open(main_screen, side_screen)          # two QScreen objects

See BRIEF-pillars-five.md.
"""
import json, os
from ..qt import Qt, QtCore, QtWidgets, Signal as pyqtSignal
from ..looking import LOOK
from .view import PillarsView, ASSETS
from .side import SidePanel
from .sound import Sound

QObject, QWidget, QHBoxLayout = QtCore.QObject, QtWidgets.QWidget, QtWidgets.QHBoxLayout
RTL = ('ar', 'ur')

def load_words(lang):
    """strings/<lang>.json laid over English, so a missing line shows in English instead of failing."""
    def lay(a, b): return {k: lay(v, b[k]) if isinstance(v, dict) and isinstance(b.get(k), dict) else b.get(k, v) for k, v in a.items()}
    def read(l):
        with open(os.path.join(ASSETS, 'strings', l+'.json'), encoding='utf-8') as f: return json.load(f)
    en = read('en')
    try: return en if lang == 'en' else lay(en, read(lang))
    except FileNotFoundError: return en

class PillarsFive(QObject):
    closed = pyqtSignal()
    progressChanged = pyqtSignal(dict)       # save this for the user if you want the game to remember
    finished = pyqtSignal()                  # all five pillars are built and the dome is on

    def __init__(self, lang='en', theme='colour', font=None, progress=None, azaan=None, azaan_ends=16.2, parent=None):
        super().__init__(parent); w = load_words(lang); v = self.view = PillarsView(w, font); s = self.side = SidePanel(w, v.game, theme, lang in RTL, lang, font); self.box = None; n = self.sound = Sound(v, self); n.azaan, n.azaan_ends = azaan and str(azaan), azaan_ends
        v.cardOpened.connect(s.show_card); v.cardClosed.connect(s.show_map); v.moved.connect(s.set_you); v.closed.connect(self.close); v.changed.connect(self._changed); v.chimed.connect(n.play); v.domeLanded.connect(lambda: self.may_call() and n.begin_azaan()); v.domeLanded.connect(self.finished)
        s.modeTapped.connect(self.play); s.menuTapped.connect(self.menu); s.roomTapped.connect(v.go_room); s.backTapped.connect(v.close_card); s.hintTapped.connect(v.hint); s.otherTapped.connect(v.another); s.soundTapped.connect(self._sound); s.lookTapped.connect(self._look)
        if progress: v.restore(progress.get('game')); n.on = progress.get('sound_on', True); s.set_sound(n.on)

    #: The app says no here when a prayer is close, so the two calls cannot be confused.
    may_call = staticmethod(lambda: True)

    def progress(self): return dict(game=self.view.progress(), sound_on=self.sound.on)
    def _changed(self): self.side.update(); self._save()
    def _save(self): self.progressChanged.emit(self.progress())
    def _look(self):
        """The finger turns you the other way. One that is on the big screen now has to start again, or the view would jump."""
        LOOK.swap(); self.view.press = self.view.carry = None; self.side.update(); self.view.tell(LOOK.say(), 4)
    def _sound(self): self.sound.set_on(self.side.sound); self._save()
    def _can_go_on(self): g = self.view.game; return bool(g.mode) and not g.done
    def play(self, mode):
        """'easy', 'hard', or 'on' to carry on with a saved game."""
        self.view.play(mode if mode != 'on' or self._can_go_on() else 'easy'); self.side.show_game(); v = self.view; self.side.set_you(v.x, v.z, v.yaw)
    def menu(self): self.view.menu(); self.side.show_menu(self._can_go_on())

    def open(self, main, side=None, lend=None):
        """main, side: QScreen. With no side screen, the map and cards sit on the right of the big screen.
        lend: instead of a second window, hand the 7" panel to the app, which mounts it in its own."""
        v, s = self.view, self.side; v.playing = False; v.begin(); s.show_menu(self._can_go_on()); s.set_you(v.x, v.z, v.yaw)
        if lend:
            lend(s); v.setScreen(main); v.setGeometry(main.geometry()); v.showFullScreen()
        elif side:
            s.setGeometry(side.geometry()); s.create(); s.windowHandle().setScreen(side); s.showFullScreen(); v.setScreen(main); v.setGeometry(main.geometry()); v.showFullScreen()
        else:
            b = self.box
            if not b:
                b = self.box = QWidget(); l = QHBoxLayout(b); l.setContentsMargins(0, 0, 0, 0); l.setSpacing(0); l.addWidget(QWidget.createWindowContainer(v, b), 1); s.setFixedWidth(int(main.geometry().height()*600/1024)); l.addWidget(s)
            b.setGeometry(main.geometry()); b.create(); b.windowHandle().setScreen(main); b.showFullScreen(); v.show(); s.show()
        v.requestActivate(); v.tell(v.words['hello'], 12); v.start(); self.sound.start()

    def close(self):
        """Also call this yourself if a prayer time or the prayer steps need the screens."""
        self._save(); self.sound.stop(); self.view.stop(); self.view.hide()
        if not self.side.parentWidget(): self.side.hide()      # a lent panel is the app's to put away
        if self.box: self.box.hide()
        self.closed.emit()

    def set_look(self, lang=None, theme=None, font=None):
        w = load_words(lang) if lang else None; self.side.set_look(w, theme, None if lang is None else lang in RTL, lang, font)
        if w or font: self.view.set_words(w or self.view.words, font)
