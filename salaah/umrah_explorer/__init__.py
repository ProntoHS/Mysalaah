"""Umrah Explorer: walk through the steps of Umrah, in order, on the MySalaah mat.

    from umrah_explorer import UmrahExplorer
    game = UmrahExplorer(lang='en', theme='colour')
    game.closed.connect(back_to_menu)
    game.open(main_screen, side_screen)          # two QScreen objects

See BRIEF-umrah-explorer.md.
"""
import json, os
from ..qt import Qt, QtCore, QtWidgets, Signal as pyqtSignal
from ..looking import LOOK
from .view import UmrahView, COUNTED, ASSETS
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

class UmrahExplorer(QObject):
    closed = pyqtSignal()
    progressChanged = pyqtSignal(dict)       # save this for the user if you want the game to remember

    def __init__(self, lang='en', theme='colour', font=None, progress=None, azaan=None, azaan_ends=16.2, parent=None):
        super().__init__(parent); w = load_words(lang); self.view = UmrahView(w, font); self.side = SidePanel(w, theme, lang in RTL, lang, font); self.box = None; v, s = self.view, self.side; n = self.sound = Sound(v, self); n.azaan, n.azaan_ends = azaan and str(azaan), azaan_ends
        v.itemOpened.connect(lambda i: i == 'minaret' and n.begin_azaan())
        v.itemOpened.connect(s.show_card); v.itemLeft.connect(s.show_map); v.moved.connect(s.set_you); v.closed.connect(self.close)
        v.changed.connect(self._changed); v.moved.connect(lambda *_: s.set_lap(v.lap)); v.chimed.connect(n.play); s.soundTapped.connect(self._sound); s.lookTapped.connect(self._look)
        s.nextTapped.connect(v.go_next); s.skipTapped.connect(v.skip); s.againTapped.connect(v.restart)
        s.roomTapped.connect(v.go_room); s.backTapped.connect(v.close_card)
        if progress: v.restore(progress); n.on = progress.get('sound_on', True); s.set_sound(n.on)

    def progress(self): return dict(self.view.progress(), sound_on=self.sound.on)
    def _changed(self): v = self.view; self.side.set_state(v.found, v.at, v.on, v.lap); self._save()
    def _save(self): self.progressChanged.emit(self.progress())
    def _look(self):
        """The finger turns you the other way. One that is on the big screen now has to start again, or the view would jump."""
        LOOK.swap(); self.view.drag = None; self.side.update(); self.view.tell(LOOK.say(), 4)
    def _sound(self): self.sound.set_on(self.side.sound); self._save()

    def open(self, main, side=None, lend=None):
        """main, side: QScreen. With no side screen, the map and cards sit on the right of the big screen.
        lend: instead of a second window, hand the 7" panel to the app, which mounts it in its own."""
        v, s = self.view, self.side; v.begin(); s.show_map(); s.set_you(v.x, v.z, v.yaw)
        if lend:
            lend(s); v.setScreen(main); v.setGeometry(main.geometry()); v.showFullScreen()
        elif side:
            s.setGeometry(side.geometry()); s.create(); s.windowHandle().setScreen(side); s.showFullScreen(); v.setScreen(main); v.setGeometry(main.geometry()); v.showFullScreen()
        else:
            b = self.box
            if not b:
                b = self.box = QWidget(); l = QHBoxLayout(b); l.setContentsMargins(0, 0, 0, 0); l.setSpacing(0); l.addWidget(QWidget.createWindowContainer(v, b), 1); s.setFixedWidth(int(main.geometry().height()*600/1024)); l.addWidget(s)
            b.setGeometry(main.geometry()); b.create(); b.windowHandle().setScreen(main); b.showFullScreen(); v.show(); s.show()
        v.requestActivate(); v.tell(v.words['hint'], 8); v.start(); self.sound.start()

    def close(self):
        """Also call this yourself if a prayer time or the prayer steps need the screens."""
        self._save(); self.sound.stop(); self.view.stop(); self.view.hide()
        if not self.side.parentWidget(): self.side.hide()      # a lent panel is the app's to put away
        if self.box: self.box.hide()
        self.closed.emit()

    def set_look(self, lang=None, theme=None, font=None):
        w = load_words(lang) if lang else None; self.side.set_look(w, theme, None if lang is None else lang in RTL, lang, font)
        if w or font: self.view.set_words(w or self.view.words, font)
