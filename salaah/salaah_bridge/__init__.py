"""The Bridge of Salaah: put the steps of the prayer in order, for 2, 3 or 4 rakaat. Every step is a stone in a bridge to the mosque.

    from salaah_bridge import SalaahBridge
    game = SalaahBridge(lang='en', theme='colour')
    game.closed.connect(back_to_menu)
    game.open(main_screen, side_screen)          # two QScreen objects

See BRIEF-salaah-bridge.md.
"""
import json, os
from .qt import ASSETS, Qt, QtCore, QtWidgets, Signal
from .view import BridgeView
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

class SalaahBridge(QtCore.QObject):
    closed = Signal()
    progressChanged = Signal(dict)       # save this for the user if you want the game to remember
    finished = Signal()                  # a whole game is done

    def __init__(self, lang='en', theme='colour', font=None, progress=None, who='boy', parent=None):
        """who: whose pictures to start with, 'boy' or 'girl'. The user can change it on the menu, and progress remembers it."""
        super().__init__(parent); w = load_words(lang); v = self.view = BridgeView(w, font); v.set_who(who); s = self.side = SidePanel(w, v, theme, lang in RTL, lang, font); self.box = None; n = self.sound = Sound(v, self)
        v.closed.connect(self.close); v.changed.connect(self._changed); v.chimed.connect(n.play); v.found.connect(s.show_found); v.ended.connect(s.show_end); v.ended.connect(self.finished)
        s.modeTapped.connect(self.play); s.menuTapped.connect(self.menu); s.nextTapped.connect(v.carry_on); s.hintTapped.connect(v.hint); s.whoTapped.connect(v.set_who); s.soundTapped.connect(self._sound)
        if progress: v.restore(progress.get('game')); n.on = progress.get('sound_on', True); s.set_sound(n.on); s.n = v.game.n
    def progress(self): return dict(game=self.view.progress(), sound_on=self.sound.on)
    def _changed(self):
        if self.side.page == 'found' and not self.view.waiting: self.side.show_game()
        self.side.update(); self._save()
    def _save(self): self.progressChanged.emit(self.progress())
    def _sound(self): self.sound.set_on(self.side.sound); self._save()
    def _can_go_on(self): g = self.view.game; return bool(g.mode) and not g.done
    def play(self, mode, n=2):
        """'build', 'find' or 'memory', and how many rakaat; or 'on' to carry on with a saved game."""
        self.side.show_game(); self.view.play(mode if mode != 'on' or self._can_go_on() else 'build', n)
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
