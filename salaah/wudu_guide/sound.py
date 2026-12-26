"""The sound of the tap, of water on the arm, and a small sound when a wash is done.

Played through mpg123, which the mat already has. Each sound is one mpg123 left open in remote mode (-R), so it can be faded up
and down and starts at once. If mpg123 is missing the guide is simply silent. If the app stops, they stop too.
"""
import os, time
from .qt import ASSETS, QtCore
QObject, QProcess, QStandardPaths, QTimer = QtCore.QObject, QtCore.QProcess, QtCore.QStandardPaths, QtCore.QTimer
SOUNDS = os.path.join(ASSETS, 'sounds')
PLAYER, ARGS = 'mpg123', []
LOUD = dict(tap=.45, rub=.55)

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
        super().__init__(parent); self.view = view; self.on = True; self.players = {}; self.timer = QTimer(self); self.timer.setInterval(80); self.timer.timeout.connect(self._mix); self.can = bool(QStandardPaths.findExecutable(PLAYER))
    def start(self):
        if self.can and self.on:
            self.timer.start()
            if '' not in self.players: self.players[''] = _Player(self)          # ready beforehand, so the first sound comes at once
    def stop(self):
        self.timer.stop()
        for p in self.players.values(): p.end()
        self.players = {}
    def set_on(self, on): self.on = bool(on); self.start() if on else self.stop()
    def play(self, name):
        p = self.players.get('')
        if p: p.volume(.6 if name == 'done' else .45); p.load(name)
    def _mix(self):
        for name, want in self.view.levels().items():
            p = self.players.get(name)
            if p is None:
                if want <= 0: continue
                p = self.players[name] = _Player(self, name)
            want *= LOUD[name]; p.now += max(-.09, min(.09, want-p.now))
            if p.now > 0 and not p.playing and not p.dead: p.load(name)
            p.volume(p.now)
            if p.now <= 0 and p.playing: p.quiet()
