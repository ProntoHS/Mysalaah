"""Light to the Ka'bah: turn a mihrab to face the qibla, and watch a beam of light cross the round Earth to Makkah.

    from kaaba_light import KaabaLight
    game = KaabaLight(lang='en', theme='colour')
    game.closed.connect(back_to_menu)
    game.set_home(53.5933, -2.2966, 'Bury')      # where the mat is
    game.open(main_screen, side_screen)          # two QScreen objects

See BRIEF-kaaba-light.md.
"""
import json, os
from .qt import ASSETS, Qt, QtCore, QtWidgets, Signal
from .view import LightView
from .side import SidePanel
from .sound import Sound

RTL = ('ar', 'ur')
def load_words(lang):
    """strings/<lang>.json laid over English, so a missing line shows in English instead of failing."""
    def lay(a, b): return {k: lay(v, b[k]) if isinstance(v, dict) and isinstance(b.get(k), dict) else b.get(k, v) for k, v in a.items()}
    def read(l):
        with open(os.path.join(ASSETS, 'strings', l+'.json'), encoding='utf-8') as f: return json.load(f)
    en = read('en')
    try: return en if lang == 'en' else lay(en, read(lang))
    except FileNotFoundError: return en

class KaabaLight(QtCore.QObject):
    closed = Signal()
    progressChanged = Signal(dict)       # save this for the user if you want the game to remember
    finished = Signal()                  # a whole game is done

    def __init__(self, lang='en', theme='colour', font=None, progress=None, azaan=None, azaan_ends=16.2, home=None, parent=None):
        """home: (latitude, longitude, name) of the user's own town, or None. See set_home."""
        super().__init__(parent); w = load_words(lang); v = self.view = LightView(w, font); s = self.side = SidePanel(w, v, theme, lang in RTL, lang, font); self.box = None; self.home_name = ''; n = self.sound = Sound(v, self); n.azaan, n.azaan_ends = azaan and str(azaan), azaan_ends
        v.closed.connect(self.close); v.changed.connect(self._changed); v.chimed.connect(n.play); v.landed.connect(s.show_card); v.ended.connect(s.show_end); v.ended.connect(lambda: QtCore.QTimer.singleShot(3200, self._call)); v.ended.connect(self.finished)
        s.modeTapped.connect(self.play); s.menuTapped.connect(self.menu); s.nextTapped.connect(v.carry_on); s.hintTapped.connect(v.hint); s.soundTapped.connect(self._sound)
        self.clock = QtCore.QTimer(self); self.clock.setInterval(66); self.clock.timeout.connect(lambda: s.compass.isVisible() and s.facing(v.way))
        if home: self.set_home(*home)
        if progress: v.restore(progress.get('game')); n.on = progress.get('sound_on', True); s.set_sound(n.on)

    def set_home(self, latitude, longitude, name=''):
        """The user's own town: the first place in 'Light the world'. Call it before open(). None, None for no home."""
        self.home_name = name or ''; self.view.game.set_home(latitude, longitude); self._name()
    def _name(self): self.view.set_words(dict(self.view.words, home_name=self.home_name)); self.side.set_look(self.view.words)
    def _call(self):
        if self.view.finished and self.view.running: self.sound.begin_azaan()
    def progress(self): return dict(game=self.view.progress(), sound_on=self.sound.on)
    def _changed(self):
        if self.side.page == 'card' and not self.view.waiting: self.side.show_game()
        self.side.update(); self._save()
    def _save(self): self.progressChanged.emit(self.progress())
    def _sound(self): self.sound.set_on(self.side.sound); self._save()
    def _can_go_on(self): g = self.view.game; return bool(g.mode) and not g.done
    def play(self, mode):
        """'light', 'where' or 'sky'; or 'on' to carry on with a saved game."""
        self.side.show_game(); self.view.play(mode if mode != 'on' or self._can_go_on() else 'light'); self.side.facing(self.view.way)
    def menu(self): self.view.menu(); self.side.show_menu(self._can_go_on())

    def open(self, main, side=None, lend=None):
        """main, side: QScreen. With no side screen, the 7" panel sits on the right of the big screen.
        lend: instead of a second window, hand the 7" panel to the app, which mounts it in its own."""
        v, s = self.view, self.side; v.playing = False; v.begin(); s.show_menu(self._can_go_on())
        if lend or side:
            if lend: lend(s)
            else: s.setGeometry(side.geometry()); s.create(); s.windowHandle().setScreen(side); s.showFullScreen()
            v.setScreen(main); v.setGeometry(main.geometry()); v.showFullScreen()
        else:
            b = self.box
            if not b:
                b = self.box = QtWidgets.QWidget(); l = QtWidgets.QHBoxLayout(b); l.setContentsMargins(0, 0, 0, 0); l.setSpacing(0); l.addWidget(QtWidgets.QWidget.createWindowContainer(v, b), 1); s.setFixedWidth(int(main.geometry().height()*600/1024)); l.addWidget(s)
            b.setGeometry(main.geometry()); b.create(); b.windowHandle().setScreen(main); b.showFullScreen(); v.show(); s.show()
        v.requestActivate(); v.tell(v.words['hello'], 12); v.start(); self.sound.start(); self.clock.start()

    def close(self):
        """Also call this yourself if a prayer time or the prayer steps need the screens."""
        self._save(); self.clock.stop(); self.sound.stop(); self.view.stop(); self.view.hide()
        if not self.side.parentWidget(): self.side.hide()      # a lent panel is the app's to put away
        if self.box: self.box.hide()
        self.closed.emit()

    def set_look(self, lang=None, theme=None, font=None):
        w = load_words(lang) if lang else None; self.side.set_look(w, theme, None if lang is None else lang in RTL, lang, font)
        if w or font: self.view.set_words(dict(w or self.view.words, home_name=self.home_name), font); self.side.words = self.view.words
