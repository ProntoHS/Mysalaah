"""Wu'du, by hand: eight steps in 3D. Learn with me, On my own, or At the basin.

    from wudu_guide import WuduGuide
    guide = WuduGuide(lang='en', theme='colour', content='assets/content/topics/wudu.json')
    guide.closed.connect(back_to_menu)
    guide.open(main_screen, side_screen)          # two QScreen objects

See BRIEF-wudu-guide.md.
"""
import json, os
from .qt import ASSETS, Qt, QtCore, QtWidgets, Signal
from .view import WuduView
from .panel import Panel
from .sound import Sound

RTL = ('ar', 'ur')
def load_words(lang, content=None):
    """strings/<lang>.json laid over English, so a missing line shows in English instead of failing. content: the app's own wudu.json.
    The names of the steps and their words are taken from there, in that language, so that both places say the same."""
    def read(l):
        with open(os.path.join(ASSETS, 'strings', l+'.json'), encoding='utf-8') as f: return json.load(f)
    en = read('en')
    try: w = en if lang == 'en' else {**en, **read(lang)}
    except (OSError, ValueError): w = en
    try:
        with open(content, encoding='utf-8') as f: l = [i for i in json.load(f)['items'] if not i.get('wide')]
        if len(l) == 8: say = lambda d: d.get(lang) or d['en']; w = {**w, 'names': [say(i['head']) for i in l], 'texts': [say(i['body']) for i in l]}
    except (OSError, ValueError, KeyError, TypeError): pass
    return w

class WuduGuide(QtCore.QObject):
    closed = Signal()
    finished = Signal()                  # the whole of wu'du has been done and the tap is off
    goToPrayer = Signal()                # 'Go to prayer' was tapped. The guide has closed itself first

    def __init__(self, lang='en', theme='colour', font=None, arabic_font=None, content=None, samples=0, parent=None):
        """content: the path of the app's topics/wudu.json. samples: 4 for smoother edges, on a faster computer than a Raspberry Pi 4."""
        super().__init__(parent); self.lang = lang; self.content = content and str(content); w = load_words(lang, self.content); v = self.view = WuduView(w, font, arabic_font, samples); s = self.side = Panel(w, v, theme, font or '', arabic_font or font or '', lang in RTL); n = self.sound = Sound(v, self); self.box = None; self.is_open = False
        v.closed.connect(self.close); v.changed.connect(s.update); v.chimed.connect(n.play); v.finished.connect(self.finished); v.broke.connect(lambda _: self.close()); v.pray.connect(self._pray); s.tapped.connect(self._tapped)
    def _tapped(self, k):
        v = self.view; c = v.course
        if k in ('learn', 'own', 'basin'): v.play(k)
        elif k == 'menu': v.begin()
        elif k == 'show': c.show()
        elif k == 'again': c.again()
        elif k == 'next': c.next()
        elif k == 'back': c.back()
        elif k == 'auto': c.auto_next = not c.auto_next
        elif k == 'pray': self._pray()
        elif k.startswith('pick'): c.choose(int(k[4:]))
        self.side.update()
    def _pray(self): self.close(); self.goToPrayer.emit()
    def play(self, mode): """'learn', 'own' or 'basin', without the menu."""; self.view.play(mode)
    def next(self): """The ring: on to the next step."""; self.view.course.next()
    def back(self): """The ring: the step before."""; self.view.course.back()

    def open(self, main, side=None, lend=None):
        """main, side: QScreen. With no side screen, the 7" panel sits on the right of the big screen.
        lend: instead of a second window, hand the 7" panel to the app, which mounts it in its own."""
        v, s = self.view, self.side; v.begin(); self.is_open = True
        if lend or side:
            if lend: lend(s)
            else: s.setGeometry(side.geometry()); s.create(); s.windowHandle().setScreen(side); s.showFullScreen()
            v.setScreen(main); v.setGeometry(main.geometry()); v.showFullScreen()
        else:
            b = self.box
            if not b:
                b = self.box = QtWidgets.QWidget(); l = QtWidgets.QHBoxLayout(b); l.setContentsMargins(0, 0, 0, 0); l.setSpacing(0); l.addWidget(QtWidgets.QWidget.createWindowContainer(v, b), 1); s.setFixedWidth(int(main.geometry().height()*600/1024)); l.addWidget(s)
            b.setGeometry(main.geometry()); b.create(); b.windowHandle().setScreen(main); b.showFullScreen(); v.show(); s.show()
        v.requestActivate(); v.start(); self.sound.start(); s.update()

    def close(self):
        """Also call this yourself if a prayer time or the prayer steps need the screens."""
        if not self.is_open: return
        self.is_open = False; self.sound.stop(); self.view.stop(); self.view.hide()
        if not self.side.parentWidget(): self.side.hide()      # a lent panel is the app's to put away
        if self.box: self.box.hide()
        self.closed.emit()

    def set_look(self, lang=None, theme=None, font=None):
        self.lang = lang or self.lang; w = load_words(self.lang, self.content) if lang else None; self.side.set_look(w, theme, None if lang is None else lang in RTL, font)
        if w or font: self.view.set_words(w or self.view.words, font)
