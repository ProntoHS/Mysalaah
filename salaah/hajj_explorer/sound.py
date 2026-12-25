"""Quiet background sound: birds in Makkah and Mina; wind over Arafah; crickets at Muzdalifah; the animals; scissors at the
barber; doves over the great court; Zamzam running; footsteps; the tick of a pebble; a small chime for each step; and at
Masjid al-Khayf in Mina the first line of the azaan, from the recording the app already uses.

Played through mpg123, which the mat already has. Each sound is one mpg123 left open in remote mode (-R), so it can be
faded up and down and starts at once. If mpg123 is missing the game is simply silent. If the app stops, they stop too.
"""
import math, os, time
from ..qt import QtCore
QObject, QProcess, QStandardPaths, QTimer = QtCore.QObject, QtCore.QProcess, QtCore.QStandardPaths, QtCore.QTimer

SOUNDS = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'assets', 'hajj-explorer', 'sounds'))
PLAYER, ARGS = 'mpg123', []
LOUD = dict(birds=.6, taps=.6, haram=.7, masa=.6, coach=.5, snips=.5, steps_stone=.5, night=.6, animals=.6)     # loudest each one gets, 0 to 1
BACKGROUND = tuple(LOUD)
AZAAN_LOUD = .8; AZAAN_FADE = 1.1      # seconds of fade, in the breath after the first line

def near(x, z, a, b, reach):
    """1 beside (a, b), a half at `reach` metres, then fading away."""
    return 1/(1+((x-a)**2+(z-b)**2)/reach**2)
def levels(x, z, room, card='', walking=False, dusk=False):
    """How loud each sound is from where you stand, 0 to 1. dusk: the sun is going down, or it is night."""
    v = dict.fromkeys(BACKGROUND, 0.); v['birds'] = {'hotel': 1., 'camp': .1 if dusk else .7, 'arafah': .15 if dusk else .6, 'farm': .35}.get(room, 0.)
    v['taps'] = .35*near(x, z, -7, 66, 2.5) if room == 'hotel' else (1. if card == 'zamzam' else near(x, z, 23.5, 42, 3)) if room == 'hall' else 0.
    v['haram'] = {'camp': .35, 'arafah': .45, 'jam': .35, 'farm': .25, 'hall': .6, 'mataf': 1., 'masa': .12}.get(room, 0.); v['masa'] = {'masa': 1., 'jam': .5}.get(room, 0.)
    v['coach'] = near(x, z, 9, 75, 3) if room == 'hotel' else .5*near(x, z, 212, 50, 6) if room == 'muz' else 0.; v['snips'] = 1. if room == 'cut' else 0.
    v['night'] = 1. if room == 'muz' else .5 if room == 'camp' and dusk else 0.; v['animals'] = 1. if room == 'farm' else .5*near(x, z, 97, 60, 9) if room == 'jam' else 0.
    v['steps_stone'] = 1. if walking else 0.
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
        """A one-off: 'found', 'finished' or 'pebble'."""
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
        if room != 'camp' and self.leaving is None: self.leaving = now
        left = 1-(t-self.azaan_ends)/AZAAN_FADE if t > self.azaan_ends else 1.
        if self.leaving is not None: left = min(left, 1-(now-self.leaving)/AZAAN_FADE)
        if left > 0 and p.playing and not p.dead and (p.began or now-p.at < 3): return p.volume(AZAAN_LOUD*self.level*left**1.5)
        p.end(); p.deleteLater(); self.players.pop('azaan', None); self.call = None
        if self.later: n, self.later = self.later, ''; self.play(n)
    def _mix(self):
        w = self.view; want = levels(w.x, w.z, w.room, w.card or '', w.walking, w.sun[0] < .5)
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
