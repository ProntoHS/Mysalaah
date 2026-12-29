"""The Walk to the Mosque: get ready at home, choose a town, find your way through streets that are new every time, and do good on the way.

    from mosque_walk import MosqueWalk
    game = MosqueWalk(lang='en', theme='colour', azaan='assets/audio/azaan.mp3')
    game.closed.connect(back_to_menu)
    game.open(main_screen, side_screen)          # two QScreen objects

See BRIEF-walk-three-towns.md.
"""
import json, os
from .qt import ASSETS, Qt, QtCore, QtWidgets, Signal
from ..looking import LOOK
from .view import WalkView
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

class MosqueWalk(QtCore.QObject):
    closed = Signal()
    progressChanged = Signal(dict)       # save this for the user if you want the game to remember
    finished = Signal()                  # the user has reached the mosque
    enterMosque = Signal()               # 'Go inside the mosque' was tapped. This game has closed itself first

    def __init__(self, lang='en', theme='colour', font=None, progress=None, azaan=None, azaan_ends=16.2, can_enter=False, parent=None):
        """can_enter: True if you connect enterMosque to the app's Mosque Explorer. It adds a button to the last page."""
        super().__init__(parent); w = load_words(lang); v = self.view = WalkView(w, font); s = self.side = SidePanel(w, v, theme, lang in RTL, lang, font); s.can_enter = can_enter; self.box = None; n = self.sound = Sound(v, self); n.azaan, n.azaan_ends = azaan and str(azaan), azaan_ends
        v.closed.connect(self.close); v.changed.connect(self._changed); v.moved.connect(self._moved); v.chimed.connect(n.play); v.cardOpened.connect(s.show_card); v.called.connect(n.begin_azaan); n.azaanOver.connect(v.azaan_over); v.ended.connect(s.show_end); v.ended.connect(self.finished)
        s.startTapped.connect(self.play); s.placeTapped.connect(lambda z: QtCore.QTimer.singleShot(60, lambda: v.playing or v.show_place(s.place))); s.onTapped.connect(lambda: self.play('on')); s.menuTapped.connect(self.menu); s.helpTapped.connect(v.help); s.mapTapped.connect(v.walk_to); s.signed.connect(self._signed); s.enterTapped.connect(self._enter); s.soundTapped.connect(self._sound); s.lookTapped.connect(self._look)
        self.clock = QtCore.QTimer(self); self.clock.setInterval(5000); self.clock.timeout.connect(self._save); self.said = None; self.hinted = ''      # a walk is saved every five seconds, and at everything that happens
        if progress: v.restore(progress.get('game')); n.on = progress.get('sound_on', True); s.set_sound(n.on); s.place = v.place

    def progress(self): return dict(game=self.view.progress(), sound_on=self.sound.on)
    def _changed(self): self.side.update(); self._save()
    def _moved(self):
        h = self.side.hint() if self.side.page == 'game' and self.view.game.town else ''
        if h != self.hinted: self.hinted = h; self.side.update()
        else: self.side.walked()
    def _save(self):
        p = self.progress()
        if p != self.said: self.said = p; self.progressChanged.emit(p)
    def _look(self):
        """The finger turns you the other way. One that is on the big screen now has to start again, or the view would jump."""
        LOOK.swap(); self.view.press = None; self.side.update(); self.view.tell(LOOK.say(), 4)
    def _sound(self):
        self.sound.set_on(self.side.sound); v = self.view
        if self.sound.on and v.misty and v.game.out: self.sound.begin_azaan(True)
        self._save()
    def _signed(self, name): self.view.game.sign(name); self._save()
    def _enter(self): self.close(); self.enterMosque.emit()
    def _can_go_on(self): g = self.view.game; return bool(g.town) and not g.arrived
    def play(self, mode, place='east'):
        """'walk', 'azaan' or 'fajr', and 'east', 'england' or 'pakistan'; or 'on' to carry on with a saved walk."""
        if mode == 'on' and not self._can_go_on(): mode = 'walk'
        self.view.play(mode, place); self.side.place = self.view.place; self.side.show_game()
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
        if w or font: self.view.set_words(w or self.view.words, font)
