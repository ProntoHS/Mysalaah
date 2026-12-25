"""Quiet background sound: the sea all the time, birds until sunset, crickets once it is dark; and small sounds for the stones.
No music, no voice and no recitation.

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

def levels(up):
    """How loud each sound is, 0 to 1. up: how high the sun is, in degrees."""
    return dict(sea=.8, birds=.55*max(0., min(1., (up+1)/6)), night=max(0., min(1., (-up-1.5)/3)))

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
        super().__init__(parent); self.view = view; self.on = True; self.level = 1.; self.players = {}; self.timer = QTimer(self); self.timer.setInterval(80); self.timer.timeout.connect(self._mix); self.can = bool(QStandardPaths.findExecutable(PLAYER))
    def start(self):
        if self.can and self.on and self.level > 0:
            self.timer.start()
            if '' not in self.players: self.players[''] = _Player(self)          # ready before the first stone, so it sounds at once
    def stop(self):
        self.timer.stop()
        for p in self.players.values(): p.end(); p.deleteLater()
        self.players = {}
    def set_on(self, on): self.on = on; self.start() if on else self.stop()
    def set_volume(self, percent):
        """Only for a mat whose volume the app sets player by player. Leave at 100 where the app sets the whole system's volume."""
        self.level = max(0, min(100, percent))/100
        if self.level == 0: self.stop()
        elif self.view.running: self.start()
    def play(self, name, v=.6):
        """A one-off: 'stone', 'nope', 'found', 'lamp' or 'done'."""
        if not self.timer.isActive(): return
        p = self.players.get('') or self.players.setdefault('', _Player(self)); p.volume(v*self.level); p.load(name)
    def _mix(self):
        want = levels(self.view.up_)
        for k, v in want.items():
            v *= LOUD[k]*self.level; p = self.players.get(k)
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
