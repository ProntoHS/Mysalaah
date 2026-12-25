"""Keeper of the Times: learn when each prayer begins from the sun, the sky and the shadow of a stick.

    from times_keeper import TimesKeeper
    game = TimesKeeper(lang='en', theme='colour')
    game.closed.connect(back_to_menu)
    game.set_place(53.5933, -2.2966, times)      # where the mat is, and today's prayer times
    game.open(main_screen, side_screen)          # two QScreen objects

See BRIEF-times-keeper.md.
"""
import json, os
from datetime import datetime
from .qt import ASSETS, Qt, QtCore, QtWidgets, Signal
from .sky import Day, PRAYERS
from .view import KeeperView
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
def hours(t):
    """13.5 from a datetime.time, a datetime, '13:30', or 13.5"""
    if t is None: return None
    if isinstance(t, str): h, m = t.split(':')[:2]; return int(h)+int(m)/60
    return t.hour+t.minute/60+t.second/3600 if hasattr(t, 'hour') else float(t)

class TimesKeeper(QtCore.QObject):
    closed = Signal()
    progressChanged = Signal(dict)       # save this for the user if you want the game to remember
    finished = Signal()                  # a whole day is done

    def __init__(self, lang='en', theme='colour', font=None, progress=None, azaan=None, azaan_ends=16.2, asr=2, parent=None):
        """asr: 2 for the Hanafi school, 1 for the others"""
        super().__init__(parent); w = load_words(lang); v = self.view = KeeperView(w, font, asr); s = self.side = SidePanel(w, v.game, theme, lang in RTL, lang, font); self.box = None; self.kept = False; n = self.sound = Sound(v, self); n.azaan, n.azaan_ends = azaan and str(azaan), azaan_ends
        v.cardOpened.connect(s.show_card); v.cardClosed.connect(s.show_question); v.closed.connect(self.close); v.changed.connect(self._changed); v.chimed.connect(n.play); v.dayDone.connect(lambda: self.may_call() and n.begin_azaan()); v.dayDone.connect(self.finished)
        s.modeTapped.connect(self.play); s.menuTapped.connect(self.menu); s.backTapped.connect(v.carry_on); s.hintTapped.connect(v.hint); s.soundTapped.connect(self._sound); self.set_place(53.5933, -2.2966)
        self.clock = QtCore.QTimer(self); self.clock.setInterval(100); self.clock.timeout.connect(lambda: s.playing and s.sun_at(v.t))
        if progress: v.restore(progress.get('game')); n.on = progress.get('sound_on', True); s.set_sound(n.on)

    #: The app says no here when a prayer is close, so the two calls cannot be confused.
    may_call = staticmethod(lambda: True)

    def set_place(self, latitude, longitude, times=None, when=None):
        """Today, for 'Keep the day'. times: {'fajr': ..., 'dhuhr': ..., 'asr': ..., 'maghrib': ..., 'isha': ...}, as datetime.time or 'HH:MM'. Without them they are worked out."""
        self.kept = when is not None; now = when or datetime.now().astimezone(); off = now.utcoffset() if now.tzinfo else now.astimezone().utcoffset(); g = self.view.game
        self.where = (latitude, longitude, now.date())
        try: t = {p: hours(times.get(p)) for p in PRAYERS} if times else None
        except (AttributeError, ValueError, TypeError): t = None
        g.today = Day.at(latitude, longitude, now.date(), off.total_seconds()/3600, t, g.asr)
        if g.mode == 'keep' and not self.view.playing: g.day = g.today
    def progress(self): return dict(game=self.view.progress(), sound_on=self.sound.on)
    def _changed(self): self.side.update(); self._save()
    def _save(self): self.progressChanged.emit(self.progress())
    def _sound(self): self.sound.set_on(self.side.sound); self._save()
    def _can_go_on(self): g = self.view.game; return bool(g.mode) and not g.done
    def play(self, mode):
        """'set', 'read' or 'keep', or 'on' to carry on with a saved game."""
        self.view.play(mode if mode != 'on' or self._can_go_on() else 'set'); self.side.show_game()
    def menu(self): self.view.menu(); self.side.show_menu(self._can_go_on())

    def open(self, main, side=None, lend=None):
        """main, side: QScreen. With no side screen, the 7" panel sits on the right of the big screen.
        lend: instead of a second window, hand the 7" panel to the app, which mounts it in its own."""
        v, s = self.view, self.side
        if self.where[2] != datetime.now().date() and not self.kept: self.set_place(*self.where[:2])       # a new day since the times were given
        v.playing = False; v.begin(); s.show_menu(self._can_go_on())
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
