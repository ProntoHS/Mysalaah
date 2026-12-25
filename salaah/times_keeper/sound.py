"""Quiet background sound: the sea all day, birds while the sun is up (loudest at dawn), crickets at night; small sounds for the
lanterns; and when the whole day is done, the first line of the azaan, from the recording the app already uses.

Played through mpg123, which the mat already has. Each sound is one mpg123 left open in remote mode (-R), so it can be
faded up and down and starts at once. If mpg123 is missing the game is simply silent. If the app stops, they stop too.
"""
import math, os, time
from .qt import ASSETS, QtCore
QObject, QProcess, QStandardPaths, QTimer = QtCore.QObject, QtCore.QProcess, QtCore.QStandardPaths, QtCore.QTimer

SOUNDS = os.path.join(ASSETS, 'sounds')
PLAYER, ARGS = 'mpg123', []
LOUD = dict(sea=.55, birds=.6, night=.45)     # loudest each one gets, 0 to 1
BACKGROUND = tuple(LOUD)
AZAAN_LOUD = .8; AZAAN_FADE = 1.1      # seconds of fade, in the breath after the first line

def levels(light, morning):
    """How loud each sound is, 0 to 1. light: how high the sun is, from Day.light(); morning: before noon."""
    up = max(0., min(1., (light+(9 if morning else 1))/8)); return dict(sea=.75, birds=up*(1. if morning and light < 14 else .5), night=max(0., min(1., (-light-7)/7)))

class _Player(QObject):
    """One mpg123, playing one sound over and over, or one-off sounds."""
    def __init__(self, parent, name=''):
        super().__init__(parent); self.name = name; self.now = 0.; self.sent = -1.; self.playing = self.dead = False; self.at = 0.; self.p = QProcess(self); self.p.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self.p.readyReadStandardOutput.connect(self._heard); self.p.errorOccurred.connect(lambda *_: setattr(self, 'dead', True)); self.p.finished.connect(lambda *_: setattr(self, 'dead', True))
        tie = QStandardPaths.findExecutable('setpriv')         # ties the player to the app: if the app is killed, the sound stops with it
        self.began = None
        self.p.start(*((tie, ['--pdeathsig', 'KILL', PLAYER]+ARGS+['-R']) if tie else (PLAYER, ARGS+['-R']))); self.say('SILENCE')
    def say(self, line):
        if not self.dead: self.p.write((line+'\n').encode())
    def load(self, name): self.at = time.monotonic(); self.began = None; self.playing = True; self.say('LOAD '+(name if os.path.isabs(name) else os.path.join(SOUNDS, name+'.mp3')))
    def volume(self, v):
        if abs(v-self.sent) > .004 or (v == 0) != (self.sent == 0): self.sent = v; self.say('VOLUME %.1f' % (100*v))
    def quiet(self): self.playing = False; self.say('STOP')
    def _heard(self):
        for l in self.p.readAllStandardOutput().data().decode(errors='replace').splitlines():
            if l.startswith('@E'): self.playing = False
            elif l.strip() == '@P 2' and self.began is None: self.began = time.monotonic()
            elif l.strip() == '@P 0' and self.name and self.playing: QTimer.singleShot(0 if time.monotonic()-self.at > 1 else 1000, self._again)
    def _again(self):
        if self.playing and time.monotonic()-self.at > .5: self.load(self.name)
    def end(self):
        self.playing = False
        if self.p.state() != QProcess.ProcessState.NotRunning:
            self.p.blockSignals(True); self.p.write(b'QUIT\n'); self.p.closeWriteChannel()
            if not self.p.waitForFinished(300): self.p.kill(); self.p.waitForFinished(300)
        self.dead = True

class Sound(QObject):
    def __init__(self, view, parent=None):
        super().__init__(parent); self.view = view; self.on = True; self.level = 1.; self.players = {}; self.timer = QTimer(self); self.timer.setInterval(80); self.timer.timeout.connect(self._mix); self.can = bool(QStandardPaths.findExecutable(PLAYER)); self.azaan = None; self.azaan_ends = 16.2; self.call = None; self.leaving = None; self.later = ''
    def start(self):
        if self.can and self.on and self.level > 0: self.timer.start()
    def stop(self):
        self.timer.stop(); self.call = self.leaving = None; self.later = ''
        for p in self.players.values(): p.end(); p.deleteLater()
        self.players = {}
    def set_on(self, on): self.on = on; self.start() if on else self.stop()
    def set_volume(self, percent):
        """Only for a mat whose volume the app sets player by player. Leave at 100 where the app sets the whole system's volume."""
        self.level = max(0, min(100, percent))/100
        if self.level == 0: self.stop()
        elif self.view.running: self.start()
    def play(self, name, v=.6):
        """A one-off: 'lamp', 'nope' or 'found'."""
        if not self.timer.isActive(): return
        if self.call: self.later = name if name == 'finished' else self.later; return          # nothing sounds over the azaan
        p = self.players.get('') or self.players.setdefault('', _Player(self)); p.volume(v*self.level); p.load(name)
    def begin_azaan(self):
        """The first line only, then a fade. True if it is sounding."""
        if self.call: return True
        if not (self.timer.isActive() and self.azaan and os.path.isfile(self.azaan)): return False
        self.call = self.players['azaan'] = _Player(self); self.leaving = None; self.call.volume(AZAAN_LOUD*self.level); self.call.load(os.path.abspath(self.azaan)); return True
    def _azaan(self):
        p = self.call; now = time.monotonic(); t = now-p.began if p.began else 0
        if not self.view.finished and self.leaving is None: self.leaving = now
        left = 1-(t-self.azaan_ends)/AZAAN_FADE if t > self.azaan_ends else 1.
        if self.leaving is not None: left = min(left, 1-(now-self.leaving)/AZAAN_FADE)
        if left > 0 and p.playing and not p.dead and (p.began or now-p.at < 3): return p.volume(AZAAN_LOUD*self.level*left**1.5)
        p.end(); p.deleteLater(); self.players.pop('azaan', None); self.call = None
        if self.later: n, self.later = self.later, ''; self.play(n)
    def _mix(self):
        w = self.view; d = w.game.day; want = levels(d.light(w.t), w.t < d.noon)
        if self.call: self._azaan()
        hush = .2 if self.call else 1.
        for k, v in want.items():
            v *= LOUD[k]*self.level*hush; p = self.players.get(k)
            if not p:
                if v < .01: continue
                p = self.players[k] = _Player(self, k)
            p.now += (v-p.now)*.12
            if v < .004 and p.now < .006:
                p.now = 0.
                if p.playing: p.quiet()
            else:
                p.volume(p.now)
                if not p.playing and not p.dead: p.load(k)
