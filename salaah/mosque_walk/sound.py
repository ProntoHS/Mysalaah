"""Quiet background sound: birds by day, crickets before dawn, the fountain in the square, and your own steps; small sounds
for what you do; and the azaan, from the recording the app already uses. In 'Follow the azaan' the whole of it is heard, louder
when you face the way to go. In 'The walk' it is only the first line, as you step out of the door. Nothing sounds over the azaan.

Played through mpg123, which the mat already has. Each sound is one mpg123 left open in remote mode (-R), so it can be
faded up and down and starts at once. If mpg123 is missing the game is simply silent. If the app stops, they stop too.
"""
import math, os, time
from .qt import ASSETS, QtCore, Signal
QObject, QProcess, QStandardPaths, QTimer = QtCore.QObject, QtCore.QProcess, QtCore.QStandardPaths, QtCore.QTimer

SOUNDS = os.path.join(ASSETS, 'sounds')
PLAYER, ARGS = 'mpg123', []
LOUD = dict(birds=.42, night=.42, fountain=.5, steps_stone=.38)     # loudest each one gets, 0 to 1
BACKGROUND = tuple(LOUD)
AZAAN_LOUD = .8; AZAAN_FADE = 1.1      # seconds of fade, in the breath after the first line

def levels(view):
    """How loud each sound is, 0 to 1."""
    t = view.town; up = view.up; far = math.dist(t.at(t.square), (view.x, view.z)) if t.square and view.playing and view.final is None else 99.
    return dict(birds=max(0., min(1., (up+3)/6))*(1-.6*view.mist), night=max(0., min(1., (-up-3)/4)), fountain=max(0., 1-far/22)**1.6, steps_stone=1. if view.walking or view.going_in is not None and view.going_in < 2.6 else 0.)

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
    azaanOver = Signal()                 # the whole azaan has been heard
    def __init__(self, view, parent=None):
        super().__init__(parent); self.view = view; self.on = True; self.level = 1.; self.players = {}; self.timer = QTimer(self); self.timer.setInterval(80); self.timer.timeout.connect(self._mix); self.can = bool(QStandardPaths.findExecutable(PLAYER)); self.azaan = None; self.azaan_ends = 16.2; self.call = None; self.leaving = None; self.whole = False
    def start(self):
        if self.can and self.on and self.level > 0:
            self.timer.start()
            if '' not in self.players: self.players[''] = _Player(self)          # ready beforehand, so the first sound comes at once
    def stop(self):
        self.timer.stop(); self.call = self.leaving = None
        for p in self.players.values(): p.end(); p.deleteLater()
        self.players = {}
    def set_on(self, on): self.on = on; self.start() if on else self.stop()
    def set_volume(self, percent):
        """Only for a mat whose volume the app sets player by player. Leave at 100 where the app sets the whole system's volume."""
        self.level = max(0, min(100, percent))/100
        if self.level == 0: self.stop()
        elif self.view.running: self.start()
    def play(self, name, v=.6):
        """A one-off: 'pick', 'water', 'done', 'gate', 'nope' or 'end'."""
        if not self.timer.isActive() or self.call: return                    # nothing sounds over the azaan
        p = self.players.get('') or self.players.setdefault('', _Player(self)); p.volume(v*self.level); p.load(name)
    def begin_azaan(self, whole):
        """whole: all of it, as a guide through the mist. Otherwise the first line, then a fade. True if it is sounding."""
        if self.call: return True
        if not (self.timer.isActive() and self.azaan and os.path.isfile(self.azaan)): return False
        self.whole = whole; self.call = self.players['azaan'] = _Player(self); self.leaving = None; self.call.now = .3 if whole else AZAAN_LOUD; self.call.volume(self.call.now*self.level); self.call.load(os.path.abspath(self.azaan)); return True
    def _azaan(self):
        p = self.call; now = time.monotonic(); t = now-p.began if p.began else 0; v = self.view
        if self.leaving is None and (not v.playing or v.final is not None or v.asking or v.going_in is not None or self.whole and not v.misty and v.mist <= .05): self.leaving = now
        left = 1-(t-self.azaan_ends)/AZAAN_FADE if t > self.azaan_ends and not self.whole else 1.
        if self.leaving is not None: left = min(left, 1-(now-self.leaving)/(AZAAN_FADE*2))
        if left > 0 and p.playing and not p.dead and (p.began or now-p.at < 3): p.now += ((.05+.95*v.hear if self.whole else AZAAN_LOUD)-p.now)*.18; return p.volume(p.now*self.level*left**1.5)
        whole = self.whole and self.leaving is None and t > 3; p.end(); p.deleteLater(); self.players.pop('azaan', None); self.call = None
        if whole: self.azaanOver.emit()
    def _mix(self):
        want = levels(self.view)
        if self.call: self._azaan()
        hush = 0. if self.call else 1.
        for k, v in want.items():
            v *= LOUD[k]*self.level*hush; p = self.players.get(k)
            if not p:
                if v < .01: continue
                p = self.players[k] = _Player(self, k)
            p.now += (v-p.now)*(.12 if k != 'steps_stone' else .45)
            if v < .004 and p.now < .006:
                p.now = 0.
                if p.playing: p.quiet()
            else:
                p.volume(p.now)
                if not p.playing and not p.dead: p.load(k)
