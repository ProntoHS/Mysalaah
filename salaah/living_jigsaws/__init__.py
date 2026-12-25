"""Living Jigsaws: puzzles whose pictures move. When the last piece is in, the picture comes alive and you go inside it.

    from living_jigsaws import LivingJigsaws
    game = LivingJigsaws(lang='en', theme='colour')
    game.closed.connect(back_to_menu)
    game.open(main_screen, side_screen)          # two QScreen objects

See BRIEF-living-jigsaws.md.
"""
import json, os
from .qt import ASSETS, Qt, QtCore, QtWidgets, Signal
from .view import JigsawView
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

class LivingJigsaws(QtCore.QObject):
    closed = Signal()
    progressChanged = Signal(dict)       # save this for the user if you want the game to remember
    finished = Signal()                  # a whole puzzle is done

    def __init__(self, lang='en', theme='colour', font=None, progress=None, paintings=(), parent=None):
        """paintings: the app's own still pictures, as (file, title in the user's language). Files that are not there are left out."""
        super().__init__(parent); w = load_words(lang); there = [(str(f), t) for f, t in paintings if os.path.isfile(str(f))]; v = self.view = JigsawView(w, font, [f for f, t in there]); s = self.side = SidePanel(w, v, [t for f, t in there], theme, lang in RTL, lang, font); self.box = None; n = self.sound = Sound(v, self)
        v.closed.connect(self.close); v.changed.connect(self._changed); v.chimed.connect(n.play); v.quarterDone.connect(s.show_quarter); v.ended.connect(s.show_end); v.ended.connect(self.finished)
        s.startTapped.connect(self.play); s.onTapped.connect(lambda: self.play('on')); s.menuTapped.connect(self.menu); s.helpTapped.connect(v.help); s.soundTapped.connect(self._sound); self.later = QtCore.QTimer(self); self.later.setSingleShot(True); self.later.setInterval(1500); self.later.timeout.connect(self._save)
        if progress: v.restore(progress.get('game')); n.on = progress.get('sound_on', True); s.set_sound(n.on); s.size = v.game.size or 24
    def progress(self): return dict(game=self.view.progress(), sound_on=self.sound.on)
    def _changed(self): self.side.update(); self.later.start()               # a puzzle is a long list, so it is saved when the hands are still, not at every touch
    def _save(self): self.later.stop(); self.progressChanged.emit(self.progress())
    def _sound(self): self.sound.set_on(self.side.sound); self._save()
    def _can_go_on(self): g = self.view.game; return bool(g.mode) and not g.done
    def play(self, mode, picture='haram', size=24, turned=False):
        """'living', 'pattern' or 'day', and a picture: one of game.SCENES, or 'painting:0' and so on. 'on': carry on with a saved puzzle."""
        if mode == 'on' and not self._can_go_on(): mode = 'living'
        self.view.play(mode, '' if mode == 'pattern' else picture, size, turned); self.side.show_game()
    def menu(self): self._save(); self.view.menu(); self.side.show_menu(self._can_go_on())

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
