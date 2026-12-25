"""Quiet background sound: birds and a fountain outside, running water in the wudu room, a clock in the hall,
pages in the library, footsteps, a small chime when something is found, and at the minaret the first line of the
azaan, from the recording the app already uses.

Played through mpg123, which the mat already has. Each sound is one mpg123 left open in remote mode (-R), so it can be
faded up and down and starts at once. If mpg123 is missing the game is simply silent. If the app stops, they stop too.
"""
import math, os, time
from ..qt import QtCore
QObject, QProcess, QStandardPaths, QTimer = QtCore.QObject, QtCore.QProcess, QtCore.QStandardPaths, QtCore.QTimer

SOUNDS = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'assets', 'mosque-explorer', 'sounds'))
PLAYER, ARGS = 'mpg123', []
LOUD = dict(birds=.75, fountain=.8, taps=.75, hall=.9, pages=.45, steps_stone=.6, steps_carpet=.7)     # loudest each one gets, 0 to 1
BACKGROUND = tuple(LOUD)
AZAAN_LOUD = .8; AZAAN_FADE = 1.1      # seconds of fade, in the breath after the first line

def near(x, z, a, b, reach):
    """1 beside (a, b), a half at `reach` metres, then fading away."""
    return 1/(1+((x-a)**2+(z-b)**2)/reach**2)
def levels(x, z, room, card='', walking=False, carpet=False):
    """How loud each sound is from where you stand, 0 to 1."""
    door = near(x, z, 0, 13, 2.5); v = dict.fromkeys(BACKGROUND, 0.)
    v['birds'] = {'yard': 1., 'entrance': .08+.4*door, 'women': .06+.4*near(x, z, -10, 13, 2.5)}.get(room, .03 if room in ('hall', 'library') else 0.)
    v['fountain'] = near(x, z, 0, 20.4, 3.6) if room == 'yard' else .1*door if room == 'entrance' else 0.
    v['taps'] = (1. if card == 'taps' else .55) if room == 'wudu' else .3*near(x, z, 5, 9.5, 2) if room == 'entrance' else 0.
    v['hall'] = {'hall': 1., 'library': .25, 'women': .3}.get(room, 0.); v['pages'] = 1. if room == 'library' else 0.
    if walking: v['steps_carpet' if carpet else 'steps_stone'] = 1.
    return v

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
        """A one-off: 'found', 'finished' or 'shoes'."""
        if not self.timer.isActive(): return
        if self.call: self.later = name if name == 'finished' else self.later; return          # nothing sounds over the azaan
        p = self.players.get('') or self.players.setdefault('', _Player(self)); p.volume(v*self.level); p.load(name)
    def begin_azaan(self):
        """The first line only, then a fade. True if it is sounding."""
        if self.call: return True
        if not (self.timer.isActive() and self.azaan and os.path.isfile(self.azaan)): return False
        self.call = self.players['azaan'] = _Player(self); self.leaving = None; self.call.volume(AZAAN_LOUD*self.level); self.call.load(os.path.abspath(self.azaan)); return True
    def _azaan(self, room):
        p = self.call; now = time.monotonic(); t = now-p.began if p.began else 0
        if room != 'yard' and self.leaving is None: self.leaving = now
        left = 1-(t-self.azaan_ends)/AZAAN_FADE if t > self.azaan_ends else 1.
        if self.leaving is not None: left = min(left, 1-(now-self.leaving)/AZAAN_FADE)
        if left > 0 and p.playing and not p.dead and (p.began or now-p.at < 3): return p.volume(AZAAN_LOUD*self.level*left**1.5)
        p.end(); p.deleteLater(); self.players.pop('azaan', None); self.call = None
        if self.later: n, self.later = self.later, ''; self.play(n)
    def _mix(self):
        from .view import is_carpet
        w = self.view; want = levels(w.x, w.z, w.room, w.card or '', w.walking, is_carpet(w.x, w.z))
        if self.call: self._azaan(w.room)
        hush = .2 if self.call else 1.
        for k, v in want.items():
            v *= LOUD[k]*self.level*hush; p = self.players.get(k)
            if not p:
                if v < .01: continue
                p = self.players[k] = _Player(self, k)
            step = k.startswith('steps'); p.now = v if step else p.now+(v-p.now)*.12
            if v < .004 and p.now < .006:
                p.now = 0.
                if p.playing: p.quiet()
            else:
                p.volume(p.now)
                if not p.playing and not p.dead: p.load(k)
