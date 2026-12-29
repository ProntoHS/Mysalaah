"""Star Rally: the eighth children's game, and the first for two (3.24).

Old-school bat and ball. A child at each end slides a finger up and down their own half of the screen
to move a lantern paddle, and the two knock a star back and forth. First to seven. With one player
the computer takes the right-hand side, and learns to play about as well as the child does.

TOGETHER (3.39) is the same star with both of them on one side: nobody can lose, every hit lights a few
stars in the sky, and a miss only brings the star back. When the last is lit they make a picture.

TWO FINGERS NEED THE COMPOSITOR'S HELP. Raspberry Pi OS ships each touchscreen with
``mouseEmulation="yes"`` in ~/.config/labwc/rc.xml, and then the app is handed one pointer however
many fingers are down. It has to say "no" for the main screen. With it left at "yes" the game still
plays, one finger at a time, through the mouse events below.

`Rules` is the whole game with no Qt in it, on a field of 1920x1080.
It takes the whole screen: the banner is put away while it is in front. `Screen` only draws it and
feeds it fingers and ring presses. Every picture is drawn here: there is no artwork to go missing.
"""
from __future__ import annotations

import math
import random

from .qt import QtCore, QtGui, QtWidgets, Qt, Signal
from .render import Fonts
from .theme import mode as theme_mode
from .winning import announce_if_won
from . import star_sky
from .star_rally_side import Speaker, Tile, colours, face, framed

WIDE, TALL = 1920, 1080
LEFT, RIGHT = 0, 1
FACE = (112.0, WIDE - 112.0)     # where each paddle's playing face is
PADDLE_WIDE = 40.0
BALL = 26.0                      # the star's reach from its middle
CAP = 24.0                       # a lantern's cap, above and below the part that plays
TO_WIN = 7
SERVE_WAIT = 1.2
STEEP = math.radians(55)         # off the very tip of a paddle
QUICKER = 1.045                  # each time it is hit
FASTEST = 1.8                    # times the speed it was served at
RING_STEP = 150.0

#: name, paddle height, serve speed, how well the computer plays to begin with, hits to a picture
LEVELS = (("easy", 280.0, 650.0, 0.35, 14),
          ("medium", 230.0, 850.0, 0.35, 18),
          ("hard", 190.0, 1050.0, 0.35, 22))

#: Lantern lengths, for a little brother against his big sister: normal, longer, longest.
REACH = (1.0, 1.4, 1.9)
LONGEST = 520.0

#: Together (3.39): the same star, slower and never very steep, because the two are on one side.
GENTLE = 0.78
GENTLE_QUICKER, GENTLE_FASTEST, GENTLE_STEEP = 1.012, 1.2, math.radians(36)

#: The computer gets a little better each time the child wins a point and a little worse each time
#: the child loses one, and remembers it for the next game. How far the score is apart counts too.
LEARNS, LEANS = 0.045, 0.07


class Rules:
    def __init__(self, rng: random.Random | None = None, level: int = 0, players: int = 2,
                 together: bool = False):
        self.rng = rng or random.Random()
        self.level = level
        self.players = players
        self.together = together
        self.reach = [0, 0]
        self.skills = [one[3] for one in LEVELS]
        self.picture = 0
        self.restart()

    @property
    def paddle(self) -> float:
        return LEVELS[self.level][1]

    def span(self, side: int) -> float:
        """How long that side's lantern is."""
        return min(LONGEST, self.paddle * REACH[self.reach[side]])

    @property
    def serve_speed(self) -> float:
        return LEVELS[self.level][2] * (GENTLE if self.together else 1.0)

    @property
    def needed(self) -> int:
        return LEVELS[self.level][4]

    def restart(self) -> None:
        self.paddles = [TALL / 2, TALL / 2]
        self.score = [0, 0]
        self.rally = 0
        self.longest = 0
        self.lit = 0               # Together: hits so far, each of which lights a few stars
        self.winner: int | None = None
        self.started = False        # nothing is served until somebody is ready
        self.aim = TALL / 2
        self._hold(self.rng.choice((-1, 1)))

    @property
    def complete(self) -> bool:
        """Together: the picture is whole."""
        return self.together and self.lit >= self.needed

    @property
    def finished(self) -> bool:
        return self.winner is not None or self.complete

    def _hold(self, toward: int) -> None:
        """The star in the middle, to be served [toward] (-1 left, 1 right)."""
        self.x, self.y = WIDE / 2, TALL / 2
        self.vx = self.vy = 0.0
        self.toward = toward
        self.wait = SERVE_WAIT

    @property
    def serving(self) -> bool:
        return not self.vx and not self.finished

    def move(self, side: int, y: float) -> None:
        half = self.span(side) / 2 + CAP        # the lantern's caps stay on the pitch too
        self.paddles[side] = min(TALL - half, max(half, float(y)))

    def ready(self) -> None:
        self.started = True

    def serve(self) -> None:
        if not self.serving:
            return
        self.started = True
        speed = self.serve_speed
        angle = math.radians(self.rng.uniform(-28, 28)) * (0.6 if self.together else 1.0)
        self.vx = self.toward * speed * math.cos(angle)
        self.vy = speed * math.sin(angle)
        self.speed = speed
        self._think()

    @property
    def skill(self) -> float:
        """How well the computer plays just now, 0 to 1."""
        ahead = self.score[LEFT] - self.score[RIGHT]
        return min(1.0, max(0.0, self.skills[self.level] + LEANS * ahead))

    def _think(self) -> None:
        """The computer picks where to meet the star, not quite exactly."""
        if self.players != 1 or self.vx <= 0:
            return
        time = max(0.0, (FACE[RIGHT] - BALL - self.x) / self.vx)
        span = TALL - 2 * BALL
        at = (self.y - BALL + self.vy * time) % (2 * span)
        at = at if at <= span else 2 * span - at
        meets = self.span(RIGHT) / 2 + BALL * 0.8
        out = meets * (0.45 if self.together else 1.95 - 1.05 * self.skill)
        self.aim = at + BALL + self.rng.uniform(-out, out)

    def _learn(self, scorer: int) -> None:
        if self.players == 1 and not self.together:
            now = self.skills[self.level] + (LEARNS if scorer == LEFT else -LEARNS)
            self.skills[self.level] = min(1.0, max(0.0, now))

    def step(self, dt: float) -> list[tuple]:
        """Move everything on. Returns what happened, for the screen to animate."""
        if self.finished:
            return []
        happened: list[tuple] = []
        if self.players == 1:
            goal = self.aim if self.vx > 0 else TALL / 2
            reach = self.serve_speed * (1.3 if self.together else 0.62 + 0.34 * self.skill) * dt
            here = self.paddles[RIGHT]
            self.move(RIGHT, here + max(-reach, min(reach, goal - here)))
        if self.serving:
            if self.started:
                self.wait -= dt
                if self.wait <= 0:
                    self.serve()
            return happened
        # Small steps, so a fast star cannot pass through a paddle between two frames.
        parts = max(1, int(math.ceil(math.hypot(self.vx, self.vy) * dt / 20.0)))
        for _ in range(parts):
            self._move_ball(dt / parts, happened)
            if self.serving or self.finished:
                break
        return happened

    def _light(self, happened: list) -> None:
        """Together: a hit, by either of them, lights a few more stars."""
        if self.together:
            self.lit += 1
            if self.complete:              # it keeps its speed: the friend's mat has to be told of it
                happened.append(("picture", self.picture))

    def _missed(self, side: int, happened: list) -> None:
        """Together: nobody has lost anything. The star comes back to whoever missed it."""
        self.rally = 0
        happened.append(("oops", side))
        self._hold(-1 if side == LEFT else 1)

    def _move_ball(self, dt: float, happened: list) -> None:
        was = self.x
        self.x += self.vx * dt
        self.y += self.vy * dt
        if self.y < BALL:
            self.y, self.vy = 2 * BALL - self.y, -self.vy
        elif self.y > TALL - BALL:
            self.y, self.vy = 2 * (TALL - BALL) - self.y, -self.vy
        side = LEFT if self.vx < 0 else RIGHT
        way = 1 if side == LEFT else -1          # the way it goes after being hit
        edge = self.x - way * BALL
        crossed = (was - way * BALL - FACE[side]) * way >= 0 >= (edge - FACE[side]) * way
        off = self.y - self.paddles[side]
        half = self.span(side) / 2
        if crossed and abs(off) <= half + BALL * 0.8:
            quicker, fastest, steep = ((GENTLE_QUICKER, GENTLE_FASTEST, GENTLE_STEEP) if self.together
                                       else (QUICKER, FASTEST, STEEP))
            self.speed = min(self.speed * quicker, self.serve_speed * fastest)
            angle = max(-1.0, min(1.0, off / half)) * steep
            self.vx = way * self.speed * math.cos(angle)
            self.vy = self.speed * math.sin(angle)
            self.x = FACE[side] + way * BALL
            self.rally += 1
            self.longest = max(self.longest, self.rally)
            happened.append(("hit", side, self.x, self.y))
            self._light(happened)
            self._think()
        elif self.x < -BALL or self.x > WIDE + BALL:
            if self.together:
                self._missed(side, happened)
                return
            scorer = RIGHT if self.x < 0 else LEFT
            self.score[scorer] += 1
            self.rally = 0
            self._learn(scorer)
            happened.append(("point", scorer))
            if self.score[scorer] >= TO_WIN:
                self.winner = scorer
                self.vx = self.vy = 0.0
                happened.append(("won", scorer))
            else:
                # Served to whoever has just missed it.
                self._hold(-1 if scorer == RIGHT else 1)


# ------------------------------------------------------------------------------- drawing

FRAME = 16                       # ms: the star moves fast, so sixty a second
FLIGHT = 0.55                    # seconds from the lantern to a star's place in the sky
FIRST_WAIT = 2.6                 # before the first star, when it is started from the small screen
SHINE = 4.0                      # how long a finished picture is looked at before Well Done
BUBBLE = 3.0                     # and a friendly tap
SCALE = 7.7                      # a picture's 100 by 100, on the pitch
#: ground, ink, paddle fill, star fill, faint
LOOKS = {"colour": ("#0F2A33", "#FDF8EC", "#E0B04A", "#FFD66B", "#5E7C86"),
         "light": ("#FFFFFF", "#000000", "#FFFFFF", "#000000", "#000000"),
         "dark": ("#000000", "#FFFFFF", "#000000", "#FFFFFF", "#FFFFFF")}
LOOKS["night"] = LOOKS["colour"]
#: Chunky old-school numbers, five rows of three.
DIGITS = {"0": "111101101101111", "1": "010110010010111", "2": "111001111100111",
          "3": "111001111001111", "4": "101101111001001", "5": "111100111001111",
          "6": "111100111101111", "7": "111001001001001", "8": "111101111101111",
          "9": "111101111001111"}


def star_path(cx: float, cy: float, outer: float, inner: float) -> QtGui.QPainterPath:
    path = QtGui.QPainterPath()
    for i in range(10):
        r = outer if i % 2 == 0 else inner
        a = math.radians(-90 + 36 * i)
        at = QtCore.QPointF(cx + r * math.cos(a), cy + r * math.sin(a))
        path.lineTo(at) if i else path.moveTo(at)
    path.closeSubpath()
    return path


def draw_lantern(p, high: float, ink: str, fill: str) -> None:
    """A slim lantern, its flat face the part that plays: PADDLE_WIDE + 24 wide, high + 48 tall."""
    wide = PADDLE_WIDE + 24
    p.setPen(QtGui.QPen(QtGui.QColor(ink), 5))
    p.setBrush(QtGui.QColor(fill))
    p.drawRoundedRect(QtCore.QRectF(12, 24, PADDLE_WIDE, high), 16, 16)
    for y, way in ((24, -1), (24 + high, 1)):
        p.drawPolygon(QtGui.QPolygonF([QtCore.QPointF(14, y), QtCore.QPointF(wide - 14, y),
                                       QtCore.QPointF(wide / 2, y + way * 16)]))
        p.drawEllipse(QtCore.QPointF(wide / 2, y + way * 18), 4, 4)
    # the lantern's glazing bars
    p.drawLine(QtCore.QPointF(wide / 2, 40), QtCore.QPointF(wide / 2, 8 + high))
    for y in (24 + high * 0.25, 24 + high * 0.75):
        p.drawLine(QtCore.QPointF(14, y), QtCore.QPointF(wide - 14, y))


def crescent(x: float, y: float, r: float) -> QtGui.QPainterPath:
    moon, bite = QtGui.QPainterPath(), QtGui.QPainterPath()
    moon.addEllipse(QtCore.QPointF(x, y), r, r)
    bite.addEllipse(QtCore.QPointF(x + r * 0.45, y - r * 0.27), r * 0.86, r * 0.86)
    return moon.subtracted(bite)


def tap_picture(which: int, side: int, ink: str, fill: str):
    """The picture of a friendly tap: salaam, well played, ready, again."""
    picture = QtGui.QPixmap(side, side)
    picture.fill(Qt.GlobalColor.transparent)
    p = QtGui.QPainter(picture)
    p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
    p.scale(side / 100, side / 100)
    pen = QtGui.QPen(QtGui.QColor(ink), 5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
                     Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.setBrush(QtGui.QColor(fill))
    if which == 0:
        p.drawPath(crescent(44, 52, 36))
        p.drawPath(star_path(72, 46, 17, 7.5))
    elif which == 1:
        p.drawPath(star_path(50, 54, 44, 19))
    elif which == 2:
        p.translate(50 - 32 * 0.68, 4)
        p.scale(0.68, 0.68)
        draw_lantern(p, 86, ink, fill)
    else:
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QtGui.QPen(QtGui.QColor(ink), 11, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawArc(QtCore.QRectF(18, 18, 64, 64), 60 * 16, 285 * 16)
        p.setPen(pen)
        p.setBrush(QtGui.QColor(ink))
        p.drawPolygon(QtGui.QPolygonF([QtCore.QPointF(54, 6), QtCore.QPointF(84, 20), QtCore.QPointF(56, 38)]))
    p.end()
    return picture


def _scatter() -> list[tuple]:
    """The faint stars of every pitch, in the order a rally lights them."""
    rng = random.Random(24)
    found: list[tuple] = []
    while len(found) < 84:
        x, y = rng.uniform(210, WIDE - 210), rng.uniform(34, TALL - 170)
        clear = abs(x - WIDE / 2) > 330 or y > 190          # not behind the score
        if clear and all(math.hypot(x - a, y - b) > 74 for a, b, _ in found):
            found.append((x, y, rng.uniform(2, 5)))
    return found


SKY = _scatter()


class Screen(QtWidgets.QWidget):
    """The pitch on the big screen; ``companion`` is the panel on the small one."""

    leave = Signal()
    changed = Signal()
    won = Signal()
    full_screen = True          # no banner over the pitch

    def __init__(self, window):
        super().__init__()
        self.win = window
        self.game = Rules()
        self.setObjectName("starRallyMain")
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_AcceptTouchEvents, True)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, True)
        self.fingers: dict[int, int] = {}      # touch point -> the side it started on
        self.trail: list[tuple] = []
        self.glows = [0.0, 0.0]
        self.now = 0.0
        self.shone = 0.0                       # how long a finished picture has been shown
        self.missed = False                    # Together: since the last hit
        self._pitch: tuple | None = None
        self._sky: tuple | None = None
        self._pictures: dict = {}
        self._was: list = []
        self._dressed: dict = {}
        self._glow_painted = -1
        self._told = None                      # what the strip along the top says
        self._closing: set = set()             # fingers that came down on Close
        self.clear_the_sky()
        self._elapsed = QtCore.QElapsedTimer()
        self._timer = QtCore.QTimer(self)
        self._timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._timer.setInterval(FRAME)
        self._timer.timeout.connect(self._tick)
        # Challenge mode (3.25): the other mat, when there is one. ``connect`` makes the
        # connection, so that a test can stand in for the network.
        self.match = None
        self.alone: Rules = self.game
        self.connect_to = None
        self._heard: tuple = ()
        self.overlay = None
        self._kept: dict = {}
        self.recall()
        self.companion = self._build_companion()
        self.changed.connect(self.retell)
        self.follow_theme()

    # ---------------------------------------------------------------- which side to sit on (3.54)
    @property
    def turned(self) -> bool:
        """Whether the pitch is shown the other way round, for somebody who would rather have the right.

        To the rules, and to the other mat, whoever is here is always LEFT: only what is drawn, and where a finger
        is, are turned. So each of two mats chooses for itself, and a mat from before this knows no different.
        Two children at one mat have a side each, so for them there is nothing to turn."""
        return self.right and (self.match is not None or self.game.players == 1)

    def over(self, x: float) -> float:
        """From the rules' place across the pitch to the one that is seen, and back again."""
        return WIDE - x if self.turned else x

    def seen(self, side: int) -> int:
        """The side of the big screen where [side] is seen, and back again."""
        return 1 - side if self.turned else side

    def sit(self, right: bool) -> None:
        """Left or Right, touched on the small screen. The lantern that is theirs lights up for a moment."""
        self.right = right
        self.remember()
        self.fingers.clear()
        self.trail = []
        self.glows = [1.2, 0.0]
        self.changed.emit()
        self.update()

    # ---------------------------------------------------------------- what is remembered
    def kept(self) -> dict:
        """``settings.star_rally`` where the app has one; otherwise only until the app is closed."""
        there = getattr(self.win.settings, "star_rally", None)
        return there if isinstance(there, dict) else self._kept

    def recall(self) -> None:
        """How well the computer has learned to play, the lanterns, and the next picture."""
        kept, game = self.kept(), self.alone
        whole = lambda v, most: v if isinstance(v, int) and 0 <= v <= most else 0
        skills = kept.get("skills")
        if isinstance(skills, list) and len(skills) == len(LEVELS) \
                and all(isinstance(n, (int, float)) and 0 <= n <= 1 for n in skills):
            game.skills = [float(n) for n in skills]
        reach = kept.get("reach")
        if isinstance(reach, list) and len(reach) == 2:
            game.reach = [whole(n, len(REACH) - 1) for n in reach]
        game.picture = whole(kept.get("picture"), 10 ** 6)
        self.right = kept.get("right") is True

    def remember(self) -> None:
        game = self.alone
        self.kept().update(skills=[round(n, 3) for n in game.skills], reach=list(game.reach),
                           picture=game.picture, right=self.right)
        persist = getattr(self.win, "persist", None)
        if persist is not None and self.kept() is not self._kept:
            persist()

    # ---------------------------------------------------------------- the side screen
    def _build_companion(self):
        """Two pages in one column, like the other games: how to play, and then the game itself.
        ``retell`` shows what belongs to the page there is."""
        win, side = self.win, self.win.side_px
        panel = QtWidgets.QWidget()
        panel.setObjectName("starRallyCompanion")
        whole = QtWidgets.QVBoxLayout(panel)
        whole.setContentsMargins(0, 0, 0, 0)
        whole.setSpacing(0)

        def label(name, wrap=True, where=None):
            w = QtWidgets.QLabel(alignment=Qt.AlignmentFlag.AlignCenter)
            w.setObjectName(name)
            w.setWordWrap(wrap)
            if where is not None:
                where.addWidget(w)
            return w

        self.bar = QtWidgets.QWidget()
        self.bar.setObjectName("starRallyBar")
        self.bar.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.bar.setFixedHeight(side(104))
        line = QtWidgets.QHBoxLayout(self.bar)
        line.setContentsMargins(side(36), 0, side(14), side(4))
        line.setSpacing(0)
        self.title = label("gameTitle", False)
        self.title.setAlignment(Qt.AlignmentFlag.AlignLeading | Qt.AlignmentFlag.AlignVCenter)
        self.speaker = Speaker(win)
        line.addWidget(self.title, 1)
        line.addWidget(self.speaker)
        whole.addWidget(self.bar)

        layout = QtWidgets.QVBoxLayout()
        layout.setContentsMargins(side(30), side(14), side(30), side(20))
        layout.setSpacing(side(10))
        whole.addLayout(layout, 1)

        def row(*widgets, straight=False):
            """Side by side. [straight]: left is left in every language, as on the pitch."""
            box = QtWidgets.QWidget()
            if straight:
                box.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
            line = QtWidgets.QHBoxLayout(box)
            line.setContentsMargins(0, 0, 0, 0)
            line.setSpacing(side(12))
            for w in widgets:
                line.addWidget(w, 1)
            layout.addWidget(box)
            return box

        # ---- how to play
        self.poster_shown = label("starRallyPoster", False, layout)
        self.instruction = label("gameStatus", True, layout)
        # ---- the game
        # The score reads the way the pitch does, left then right, in every language.
        self.board = QtWidgets.QFrame()
        self.board.setObjectName("starRallyBoard")
        self.board.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        grid = QtWidgets.QGridLayout(self.board)
        grid.setContentsMargins(side(12), side(14), side(12), side(8))
        grid.setSpacing(0)
        self.names = [label("starRallyName", False) for _ in range(2)]
        self.left_score, self.dash, self.right_score = (label("starRallyScore", False) for _ in range(3))
        self.dash.setText(":")
        for n, w in ((0, self.names[LEFT]), (2, self.names[RIGHT])):
            grid.addWidget(w, 0, n)
        for n, w in enumerate((self.left_score, self.dash, self.right_score)):
            grid.addWidget(w, 1, n)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(2, 1)
        layout.addWidget(self.board)
        self.sky_shown = label("starRallySky", False, layout)       # Together's picture so far
        self.status = label("gameStatus", True, layout)
        self.rally_shown = label("gameStatus", False, layout)
        self.longest_shown = label("gameStatus", False, layout)
        # ---- both
        self.together_button = Tile(win, "together", 98, 35, lambda: self.choose_mode(True))
        self.match_button = Tile(win, "match", 98, 35, lambda: self.choose_mode(False))
        self.challenge_button = Tile(win, "online", 98, 35, self.open_challenge)
        for w in (self.together_button, self.match_button, self.challenge_button):
            layout.addWidget(w)
        self.space = QtWidgets.QWidget()
        self.space.setSizePolicy(QtWidgets.QSizePolicy.Policy.Preferred, QtWidgets.QSizePolicy.Policy.Expanding)
        layout.addWidget(self.space, 1)
        self.players_button = Tile(win, "box", 66, 28, self.change_players)
        self.level_button = Tile(win, "box", 66, 28, self.cycle_level)
        self.choices_row = row(self.players_button, self.level_button)
        self.side_words = label("gameStatus", False, layout)
        self.side_buttons = [Tile(win, "box", 66, 28, lambda right=right: self.sit(right)) for right in (False, True)]
        self.side_row = row(*self.side_buttons, straight=True)
        self.lantern_words = label("gameStatus", False, layout)
        self.lantern_buttons = [Tile(win, "box", 84, 27, lambda which=which: self.longer(which)) for which in (LEFT, RIGHT)]
        self.lantern_row = row(*self.lantern_buttons, straight=True)
        # The friendly taps, only while playing another mat.
        self.wave_buttons = [Tile(win, "box", 84, 26, lambda n=n: self.wave(n)) for n in range(4)]
        self.wave_rows = [row(*self.wave_buttons[:2]), row(*self.wave_buttons[2:])]
        self.new_button = Tile(win, "go", 70, 30, self.start_again)
        self.exit_button = Tile(win, "leave", 70, 30, self.leave.emit)
        self.last_row = row(self.new_button, self.exit_button)
        return panel

    @property
    def page(self) -> str:
        """The small screen's page: "start" until somebody plays, then "game"."""
        return "start" if self.match is None and not self.game.started and not self.game.finished else "game"

    def said(self) -> str:
        t, game = self.win.t, self.game
        if game.together:
            if game.complete:
                return t("starrally.picture." + star_sky.NAMES[game.picture % len(star_sky.NAMES)])
            if game.serving and not game.started:
                return t("starrally.serve")
            return t("starrally.never_mind" if self.missed else "starrally.what")
        if self.match is not None:
            if not game.finished:
                return ""
            return t("challenge.you_win" if game.winner == LEFT else "challenge.friend_wins")
        if game.finished:
            if game.players == 1:
                return t("starrally.you_win" if game.winner == LEFT else "starrally.computer_wins")
            return t("starrally.left_wins" if game.winner == LEFT else "starrally.right_wins")
        return t("starrally.serve") if game.serving and not game.started else ""

    def dress(self, w, size: int, bold: bool, tone: str = "ink") -> None:
        words = w.text()
        ink = colours()[tone]
        font = face(self.win, words, self.win.side_px(size), bold)
        wanted = (font.family(), font.pixelSize(), bold, ink)
        if self._dressed.get(w) == wanted:          # a style sheet is slow, and this runs at every hit
            return
        self._dressed[w] = wanted
        w.setFont(font)
        # The panel's stylesheet would otherwise hand every one of them the main screen's size.
        w.setStyleSheet(f"font-size: {font.pixelSize()}px; font-weight: {600 if bold else 500}; "
                        f"font-family: '{font.family()}'; color: {ink}; background: transparent; border: none;")

    def retell(self) -> None:
        t, game, match, side = self.win.t, self.game, self.match, self.win.side_px
        together, starting = game.together, self.page == "start"
        # Between games the mat that made the code may change to the other one.
        choosing = match is not None and match.host and match.both_can and game.finished
        waving = match is not None and match.both_can and match.state in ("ready", "playing")
        self.title.setText(t("starrally.title") if starting else t("starrally.together" if together else "starrally.match"))
        self.together_button.say(t("starrally.together"), t("starrally.together_help"))
        self.match_button.say(t("starrally.match"), t("starrally.match_help"))
        self.challenge_button.say(t("challenge.button"), t("challenge.title"))
        for w in (self.together_button, self.match_button):
            w.setVisible(starting or choosing)
            w.setMinimumHeight(side(98 if starting else 82))       # between two games there is more to fit
        self.challenge_button.setVisible(starting and bool(self.win.settings.online_play))
        self.poster_shown.setVisible(starting)
        self.instruction.setText(t("starrally.together_how" if together else "starrally.instruction"))
        self.instruction.setVisible(starting)
        self.board.setVisible(not starting and not together)
        self.left_score.setText(str(game.score[self.seen(LEFT)]))
        self.right_score.setText(str(game.score[self.seen(RIGHT)]))
        other = "starrally.friend" if match else "starrally.computer" if game.players == 1 else "starrally.right"
        self.names[self.seen(LEFT)].setText(t("starrally.left" if other == "starrally.right" else "starrally.you"))
        self.names[self.seen(RIGHT)].setText(t(other))
        self.sky_shown.setVisible(not starting and (together or not choosing))
        self.status.setText(self.said())
        self.rally_shown.setText(t("starrally.rally", n=str(game.rally)))
        self.rally_shown.setVisible(False)          # said inside the little sky
        self.longest_shown.setText(t("starrally.longest", n=str(game.longest)))
        self.longest_shown.setVisible(not starting and not choosing)
        self.status.setVisible(not starting and bool(self.status.text()))
        self.players_button.say(t("starrally.players.%d" % game.players))
        self.level_button.say(t("starrally.level." + LEVELS[game.level][0]))
        for w in (self.choices_row, self.players_button, self.level_button):
            w.setVisible(starting)
        # Which side: before a game, while waiting for a friend, and between two games with one. Never in the
        # middle of a game.
        sitting = starting and game.players == 1 or match is not None and (match.state != "playing" or game.finished)
        self.side_words.setText(t("starrally.side"))
        for right, w in enumerate(self.side_buttons):
            w.choose(bool(right) == self.right)
            w.say(t("starrally.right" if right else "starrally.left"))
        for w in (self.side_words, self.side_row):
            w.setVisible(sitting)
        self.lantern_words.setText(t("starrally.lantern"))
        alone = match is None and game.players == 1
        for which, w in enumerate(self.lantern_buttons):     # one lantern has room for its name inside it
            w.say(t("starrally.lantern.%d" % self.alone.reach[which]), t("starrally.lantern") if alone else "",
                  self.small_lantern(self.alone.reach[which]))
        self.lantern_buttons[RIGHT].setVisible(game.players == 2)
        self.lantern_words.setVisible(match is None and not alone)
        self.lantern_row.setVisible(match is None)
        for w in self.wave_rows:
            w.setVisible(waving)
        if waving:
            c, size = colours(), side(54)
            fill = "#E0B04A" if theme_mode() in ("colour", "night") else c["bg"]
            for n, w in enumerate(self.wave_buttons):
                w.say(t("starrally.tap.%d" % n), "", self.kept_picture(
                    ("tap", n, size, c["ink"]), lambda n=n: tap_picture(n, size, c["ink"], fill)))
        self.new_button.say(t("praise.new_game") if match is None else t("challenge.again"))
        self.new_button.setVisible(match is None and not starting
                                   or match is not None and match.host and game.finished)
        self.exit_button.say(t("starrally.back"))
        self.dress(self.title, 40, True, "barink")      # the size of the other games' titles
        for w, size, bold, tone in ((self.instruction, 26, False, "ink"), (self.names[LEFT], 27, True, "accent"),
                                    (self.names[RIGHT], 27, True, "accent"), (self.left_score, 66 if choosing else 130, True, "ink"),
                                    (self.dash, 46 if choosing else 90, True, "accent"), (self.right_score, 66 if choosing else 130, True, "ink"),
                                    (self.status, 29 if choosing else 40, True, "ink"), (self.rally_shown, 30, False, "ink"),
                                    (self.longest_shown, 28, False, "accent"), (self.lantern_words, 25, True, "accent"),
                                    (self.side_words, 25, True, "accent")):
            self.dress(w, size, bold, tone)
        if starting:
            self.poster_shown.setPixmap(self.poster(side(540), self.left_for(self.poster_shown, side(176), side(96))))
        else:
            self._draw_the_sky(together, side(250 if choosing or waving and not together
                                              else 330 if waving or not together else 440))
        if self._told != self.heading():
            self._told = self.heading()
            self.update(0, 0, self.width(), math.ceil(self.header()[1]) + 2)

    def left_for(self, picture, high: int, least: int) -> int:
        """[high], or as much of it as the words and buttons on the page leave for [picture]."""
        if not picture.isVisibleTo(self.companion):
            return high
        for layout in self.companion.findChildren(QtWidgets.QLayout):
            layout.invalidate()
        others = self.companion.minimumSizeHint().height() - picture.minimumSizeHint().height()
        return max(least, min(high, self.win.side_px(1024) - others))

    def _draw_the_sky(self, together: bool, high: int) -> None:
        """The little sky takes the height it likes, or what the words and buttons leave of the small screen. The mat's
        own faces stand taller than others (Urdu most), and the foot of the page went off the bottom."""
        side = self.win.side_px
        high = self.left_for(self.sky_shown, high, side(120))
        self.sky_shown.setPixmap(self.small_sky(side(540), high) if together else self.rally_sky(side(540), high))

    def follow_theme(self) -> None:
        c, side, plain = colours(), self.win.side_px, theme_mode() not in ("colour", "night")
        under = f"border-bottom: {side(3)}px solid {c['line']};" if plain else ""
        self.companion.setStyleSheet(
            f"QWidget#starRallyCompanion {{ background: {c['bg']}; color: {c['ink']}; }}"
            f"QWidget#starRallyBar {{ background: {c['bar']}; {under} }}"
            f"QFrame#starRallyBoard {{ background: {c['box']}; border: {side(3)}px solid {c['line']}; "
            f"border-radius: {side(20)}px; }}")
        self._pitch = self._sky = None
        self._pictures.clear()
        self._dressed.clear()
        self.retell()
        self.companion.update()
        self.update()

    # ---------------------------------------------------------------- playing
    def clear_the_sky(self) -> None:
        self.landed: list[int] = []            # stars that are in their places
        self.flying: list[tuple] = []          # (star, when it set off, from where)
        self.falling: tuple | None = None      # a shooting star, for a long rally
        self.bubbles: list = [None, None]      # a friendly tap from either side
        self.shone = 0.0
        self.missed = False
        self._sky = None

    def start_again(self) -> None:
        if self.match is not None:
            if self.game.finished:
                self.play_with_the_friend(self.game.together)
            return
        if self.game.complete:
            self.game.picture += 1
            self.remember()
        self.game.restart()
        self.fingers.clear()
        self.trail = []
        self.glows = [0.0, 0.0]
        self.clear_the_sky()
        self.changed.emit()
        announce_if_won(self, False)
        self._run()
        self.update()

    def choose_mode(self, together: bool) -> None:
        """One of the two big buttons: that game, and it begins."""
        if self.match is not None:
            if self.game.finished:
                self.play_with_the_friend(together)
            return
        if self.game.complete:
            self.game.picture += 1
        self.game.together = together
        self.game.restart()                    # so that start_again does not count it twice
        self.start_again()
        self.game.ready()
        self.game.wait = FIRST_WAIT            # time to get from this screen to the big one
        self.changed.emit()

    def cycle_level(self) -> None:
        self.game.level = (self.game.level + 1) % len(LEVELS)
        self.start_again()

    def change_players(self) -> None:
        self.game.players = 1 if self.game.players == 2 else 2
        self.start_again()

    def longer(self, side: int) -> None:
        """That side's lantern: normal, longer, longest, and round again. The game goes on."""
        if self.match is not None:
            return
        game = self.game
        game.reach[side] = (game.reach[side] + 1) % len(REACH)
        game.move(side, game.paddles[side])
        self.remember()
        self.changed.emit()
        self.update()

    def takes_the_arrows(self) -> bool:
        """Whether the ring's up and down belong to the game just now rather than to the volume:
        only with one player, whose paddle is LEFT to the rules on whichever side it is seen. Two children have two fingers."""
        if self._menu_up():
            return False
        if self.match is not None:
            return self.match.state == "playing" and not self.game.finished
        return self.game.players == 1 and not self.game.finished

    def press(self, action="") -> None:
        from .buttons import BACK, LOUDER, QUIETER
        if str(action).lower() in ("back", "exit", "escape") or action == BACK:
            self.leave.emit()
            return
        if self._menu_up() or self.game.finished:
            return
        if not self.game.started:
            self.game.ready()
        if action in (LOUDER, QUIETER):
            self.game.ready()
            self.game.move(LEFT, self.game.paddles[LEFT] + (-RING_STEP if action == LOUDER else RING_STEP))
        elif self.match is None:
            self.game.serve()
        self.changed.emit()
        self.update()

    # ---------------------------------------------------------------- Close, as in the other games
    def header(self) -> tuple[float, float]:
        """(where the strip along the top ends for its words, and in all). Nothing on a screen as
        shallow as the pitch, where Close lies over the corner of it instead."""
        top = self.layout_of()[2]
        return (top - 6, top) if top >= 64 else (0.0, 90.0)

    def heading(self) -> str:
        """The words at the top left: what to do or, when there is nothing to do, which game it is."""
        if self.match is not None and self.match.state != "playing":
            return ""
        return self.said() or self.win.t("starrally.together" if self.game.together else "starrally.match")

    def pill(self, words: str):
        """White words on the other games' dark green."""
        back, ink = {"colour": ("#20463f", "#fdf8ec"), "night": ("#20463f", "#fdf8ec"), "light": ("#ffffff", "#000000"),
                     "dark": ("#000000", "#ffffff")}[theme_mode()]
        px = max(18, min(self.width() // 48, self.height() // 30))

        def make():
            font = face(self.win, words, px)
            wide = QtGui.QFontMetricsF(font).horizontalAdvance(words)
            picture = QtGui.QPixmap(int(wide + px * 2), int(px * 1.95))
            picture.fill(Qt.GlobalColor.transparent)
            p = QtGui.QPainter(picture)
            p.setRenderHints(QtGui.QPainter.RenderHint.Antialiasing | QtGui.QPainter.RenderHint.TextAntialiasing)
            p.setPen(QtGui.QPen(QtGui.QColor(ink if theme_mode() not in ("colour", "night") else "#d99a2b"), 2.5))
            p.setBrush(QtGui.QColor(back))
            p.drawRoundedRect(QtCore.QRectF(picture.rect()).adjusted(2, 2, -2, -2), px * .85, px * .85)
            p.setPen(QtGui.QColor(ink))
            p.setFont(font)
            p.drawText(picture.rect(), Qt.AlignmentFlag.AlignCenter, words)
            p.end()
            return picture
        return self.kept_picture(("pill", theme_mode(), words, px), make)

    def close_box(self) -> QtCore.QRectF:
        """Close, at the top right in every language, where the other games have it."""
        picture, (_, whole) = self.pill(self.win.t("starrally.close")), self.header()
        gap = self.width() * 0.02
        return QtCore.QRectF(self.width() - gap - picture.width(), (whole - picture.height()) / 2,
                             picture.width(), picture.height())

    def on_close(self, point) -> bool:
        return not self._menu_up() and self.close_box().adjusted(-16, -14, 30, 14).contains(QtCore.QPointF(point))

    def close_tapped(self) -> None:
        """Out of the game. In the middle of one it stops and asks, because a sliding finger could
        have done it. A friend on another mat cannot be stopped, so that game goes on behind."""
        if self.game.finished or not self.game.started:
            self.leave.emit()
            return
        from .challenge_ui import Overlay
        if self.overlay is None:
            self.overlay = Overlay(self)
        if self.match is None:
            self._timer.stop()
        self.fingers.clear()
        self.overlay.show_page("leave")

    def carry_on(self) -> None:
        self.overlay.close_page()
        self._run()
        self.update()

    # ---------------------------------------------------------------- another mat (3.25)
    def open_challenge(self) -> None:
        from .challenge_ui import Overlay
        if not self.win.settings.online_play:
            return
        if self.overlay is None:
            self.overlay = Overlay(self)
        self._timer.stop()
        self.fingers.clear()
        self.overlay.show_page("choose")

    def _challenge(self, how: str, code: str = "") -> None:
        from . import challenge
        from .wsclient import Client
        self.end_challenge("quit")
        connect = self.connect_to or Client
        address = getattr(self.win.settings, "challenge_url", "") or challenge.SERVICE
        level = self.alone.level
        self.match = challenge.Match(connect(address), how, code, level)
        self.match.reach = self.alone.reach[LEFT]
        self.game = self.match.rules
        self.trail, self.glows = [], [0.0, 0.0]
        self.clear_the_sky()
        self._heard = ()
        self.after_challenge([])
        self._elapsed.restart()
        self._timer.start()

    def make_a_code(self) -> None:
        self._challenge("host")

    def join_with(self, code: str) -> None:
        self._challenge("join", code)

    def find_a_player(self) -> None:
        if self.win.settings.online_find:
            self._challenge("find")

    def play_the_friend(self) -> None:
        self.play_with_the_friend(False)

    def play_together(self) -> None:
        self.play_with_the_friend(True)

    def play_with_the_friend(self, together: bool) -> None:
        """Only the mat that made the code can start a game, and it says which one."""
        if self.match is None:
            return
        if together and self.match.host:
            self.alone.picture += 1
            self.remember()
        self.match.play(together, self.alone.picture % len(star_sky.NAMES))
        self.after_challenge([])

    def wave(self, which: int) -> None:
        """A friendly tap, shown here as well as there."""
        if self.match is not None:
            self.show_the_waves(self.match.wave(which))

    def show_the_waves(self, happened: list) -> None:
        for event in happened:
            if event[0] == "wave":
                self.bubbles[event[1]] = (self.now, event[2])
                self.win.effects.play("collect")

    def end_challenge(self, why: str = "quit") -> None:
        """Hang up, if there is anything to hang up, and go back to the game on this mat."""
        match, self.match = self.match, None
        if match is None:
            return
        match.leave(why)
        self.game = self.alone
        self.fingers.clear()
        self.trail, self.glows = [], [0.0, 0.0]
        self.clear_the_sky()

    def interrupted(self, why: str) -> None:
        """The call to prayer, or sleep: nothing of a challenge is left on this mat."""
        if self.overlay is not None:
            self.overlay.close_page()
        if self.match is not None:
            self._timer.stop()
            self.end_challenge(why)
            self.game.restart()
            self.changed.emit()

    def close_challenge(self) -> None:
        self.end_challenge("quit")
        if self.overlay is not None:
            self.overlay.close_page()
        self.start_again()

    def play_the_computer(self) -> None:
        self.alone.players = 1
        self.close_challenge()

    def after_challenge(self, happened: list) -> None:
        """Bring the screens up to date with where the match has got to."""
        match, overlay = self.match, self.overlay
        if match is None:
            return
        # Another game with the same friend is news too: [games] counts them.
        now = (match.state, match.why if match.over else match.code, match.both_can, match.games)
        if now != self._heard:
            before, self._heard = self._heard, now
            state = match.state
            if state == "connecting":
                overlay.show_page("connecting")
            elif state == "joining":
                overlay.show_page("connecting")
            elif state == "code":
                overlay.show_page("code", match.code)
            elif state == "finding":
                overlay.show_page("finding")
            elif state == "ready":
                overlay.show_page("joined_host" if match.host else "joined_guest")
                self.win.stir()
            elif state == "playing":
                if before[:1] != ("playing",) or before[3] != match.games:
                    overlay.close_page()
                    self.trail, self.glows = [], [0.0, 0.0]
                    self.clear_the_sky()
                    announce_if_won(self, False)
                    # A Well Done left up from the last game would cover this one.
                    getattr(self.win, "let_go_of_the_praise_box", lambda: None)()
                    self.win.stir()
            elif state == "over":
                why = match.why
                self._timer.stop()
                self.end_challenge()
                self.game.restart()
                if why != "left":
                    overlay.show_page("over", why)
            self.changed.emit()
            self.update()
        elif happened:
            self.changed.emit()

    def _run(self) -> None:
        if self.isVisible() and self.match is None and not self._menu_up() \
                and not self.game.finished:
            self._elapsed.restart()
            self._timer.start()

    def _menu_up(self) -> bool:
        return self.overlay is not None and bool(self.overlay.page)

    def _tick(self) -> None:
        dt = min(0.05, self._elapsed.restart() / 1000.0)
        if not getattr(self.win, "asleep", False):
            self.advance(dt)

    def advance(self, dt: float) -> None:
        """One step of the game. The timer calls it; so can a test."""
        match = self.match
        self.now += dt
        ended = self.game.finished
        if match is None:
            happened = self.game.step(dt)
        else:
            happened = match.step(dt)
            if match.state in ("connecting", "joining", "code", "finding"):
                self.win.stir()          # somebody is waiting at the mat

        self.glows = [max(0.0, g - dt) for g in self.glows]
        everything = False
        for event in happened:
            if event[0] == "hit":
                self.win.effects.play("paddle")
                self.glows[event[1]] = 0.18
                self.missed = False
                self.light_the_sky(self.over(event[2]), event[3])
                if self.fingers:          # fingers held still are still somebody playing
                    self.win.stir()
            elif event[0] in ("point", "oops"):
                self.trail = []
                self.missed = event[0] == "oops"
                if event[0] == "point":
                    self.landed, self.flying, self._sky = [], [], None
                everything = True
                if match is None and self.game.players == 1 and event[0] == "point":
                    self.remember()
            elif event[0] == "won":
                self.win.effects.play("finish")
            elif event[0] == "picture":
                self.win.effects.play("jingle")
        self.show_the_waves(happened)
        if not self.game.serving:
            self.trail = (self.trail + [(self.game.x, self.game.y)])[-9:]
        self.move_the_sky(dt)
        if happened:
            self.changed.emit()
        if self.game.finished:
            self.trail = []
            everything = everything or not ended
            if self.game.together:
                # The picture is looked at before the box goes over it.
                if self.shone >= SHINE:
                    if self.match is None:
                        self._timer.stop()
                    announce_if_won(self, True)
            else:
                if self.match is None:
                    self._timer.stop()
                announce_if_won(self, self.match is None or self.game.winner == LEFT)
        if match is not None:
            self.after_challenge(happened)
        if everything:
            self.update()
        self.touch_up()

    def light_the_sky(self, x: float, y: float) -> None:
        """Stars set off from where the star was hit. Together, to their places in the picture; in a
        match, to anywhere in the sky, which fills as a rally grows and empties when it ends."""
        game = self.game
        known = len(self.landed) + len(self.flying)
        if game.together:
            wanted = star_sky.lit_after(game.picture, game.lit, game.needed)
        else:
            wanted = min(len(SKY), game.rally * 4)
            if game.rally and game.rally % 6 == 0:
                self.falling = (self.now, (game.rally // 6) % 3)
        for n, star in enumerate(range(known, wanted)):
            self.flying.append((star, self.now + n * 0.04, x, y))

    def place_of(self, star: int) -> tuple[float, float]:
        """Where a lit star belongs on the pitch."""
        if self.game.together:
            x, y = star_sky.stars_of(self.game.picture)[star]
            return WIDE / 2 + (x - 50) * SCALE, 510 + (y - 50) * SCALE
        return SKY[star][:2]

    def move_the_sky(self, dt: float) -> None:
        there = [one for one in self.flying if self.now - one[1] >= FLIGHT]
        if there:
            self.flying = [one for one in self.flying if one not in there]
            for star, *_ in there:
                self.landed.append(star)
                if self._sky is not None:
                    self._light_one(self._sky[1], star)
        if self.falling is not None and self.now - self.falling[0] > 1.0:
            self.falling = None
        for side in (LEFT, RIGHT):
            if self.bubbles[side] and self.now - self.bubbles[side][0] > BUBBLE:
                self.bubbles[side] = None
        if self.game.complete and not self.flying:
            self.shone += dt

    # ---------------------------------------------------------------- repainting only what moved
    def spots(self) -> list[tuple]:
        """The parts of the pitch that are moving: (x, y, wide, high), in the pitch's coordinates."""
        game, out = self.game, []
        for side in (LEFT, RIGHT):
            half = game.span(side) / 2 + 46
            out.append((self.over(FACE[side]) - 70, game.paddles[side] - half, 140, 2 * half))
        if not game.finished:
            xs, ys = [self.over(x) for x in (game.x, *(x for x, _ in self.trail))], [game.y, *(y for _, y in self.trail)]
            r = BALL * 1.6
            out.append((min(xs) - r, min(ys) - r, max(xs) - min(xs) + 2 * r, max(ys) - min(ys) + 2 * r))
        for one in self.flying:
            x, y = self.flight(one)
            out.append((x - 30, y - 30, 60, 60))
        for star in self.landed[-8:]:          # one that has just arrived
            x, y = self.place_of(star)
            out.append((x - 40, y - 40, 80, 80))
        if self.falling is not None:
            x, y = self.fall()
            out.append((x - 30, y - 170, 330, 200))
        for side in (LEFT, RIGHT):
            if self.bubbles[side]:
                out.append(self.bubble_box(self.seen(side)))
        if game.complete and self.shone and self.glowing():
            out.append((WIDE / 2 - 53 * SCALE, 510 - 53 * SCALE, 106 * SCALE, 106 * SCALE))
        return out

    def glowing(self) -> bool:
        """Whether this is a frame in which the finished picture is painted again. While its lines are
        coming that is every one; after that its soft light changes slowly, and every fourth will do."""
        turn = int(self.shone * 15)
        return self.shone < 1.4 or turn != self._glow_painted

    def places(self) -> list:
        s, ox, oy = self.layout_of()
        return [QtCore.QRectF(ox + x * s, oy + y * s, w * s, h * s).toAlignedRect().adjusted(-2, -2, 2, 2)
                for x, y, w, h in self.spots()]

    def touch_up(self) -> None:
        """Paint where things are, and where they were when last painted."""
        region = QtGui.QRegion()
        for rect in self.places() + self._was:
            region = region.united(rect)
        self.update(region)

    def showEvent(self, event):
        self.win.effects.arm()
        self.follow_theme()
        super().showEvent(event)
        self._run()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self._menu_up():
            self.overlay.show_page(self.overlay.page, self.overlay.detail)

    def hideEvent(self, event):
        # Left the game, by whatever road: the other mat is told and nothing stays waiting.
        self.interrupted("quit")
        self._timer.stop()
        self.fingers.clear()
        super().hideEvent(event)

    # ---------------------------------------------------------------- fingers
    def layout_of(self) -> tuple[float, float, float]:
        """(scale, x, y) from the pitch's coordinates to this widget's."""
        w, h = max(1, self.width()), max(1, self.height())
        s = min(w / WIDE, h / TALL)
        # At the foot of the screen, so that what is over goes to the strip along the top.
        return s, (w - WIDE * s) / 2, h - TALL * s

    def to_game(self, point) -> tuple[float, float]:
        s, ox, oy = self.layout_of()
        return (point.x() - ox) / s, (point.y() - oy) / s

    def side_of(self, x: float) -> int:
        if self.match is not None:         # one child here, and the whole pitch is theirs
            return LEFT
        return self.seen(LEFT if x < WIDE / 2 else RIGHT)

    def finger(self, side: int, y: float) -> None:
        """A finger at height [y] in one half of the pitch. The computer's half is not to be had."""
        if self._menu_up() or self.game.finished or (self.game.players == 1 and side == RIGHT):
            return
        first = not self.game.started
        self.game.ready()
        self.game.move(side, y)
        if first:
            self.changed.emit()
        self.touch_up()

    def mousePressEvent(self, event):
        if self.on_close(event.position()):
            self._closing.add(-1)
            return
        self.fingers[-1] = self.side_of(self.to_game(event.position())[0])
        self.finger(self.fingers[-1], self.to_game(event.position())[1])

    def mouseMoveEvent(self, event):
        if -1 in self.fingers:
            self.finger(self.fingers[-1], self.to_game(event.position())[1])

    def mouseReleaseEvent(self, event):
        if -1 in self._closing:
            self._closing.discard(-1)
            if self.on_close(event.position()):
                self.close_tapped()
            return
        self.fingers.pop(-1, None)

    def event(self, event):
        kinds = (QtCore.QEvent.Type.TouchBegin, QtCore.QEvent.Type.TouchUpdate,
                 QtCore.QEvent.Type.TouchEnd, QtCore.QEvent.Type.TouchCancel)
        if event.type() in kinds and not self._menu_up():
            if event.type() == QtCore.QEvent.Type.TouchCancel:
                self.fingers.clear()
                self._closing.clear()
            for point in event.points():
                if point.id() in self._closing:
                    if point.state() == QtGui.QEventPoint.State.Released:
                        self._closing.discard(point.id())
                        if self.on_close(point.position()):
                            self.close_tapped()
                            break
                    continue
                if point.state() == QtGui.QEventPoint.State.Pressed and self.on_close(point.position()):
                    self._closing.add(point.id())
                    continue
                x, y = self.to_game(point.position())
                if point.state() == QtGui.QEventPoint.State.Released:
                    self.fingers.pop(point.id(), None)
                    continue
                # A finger keeps the paddle it started on, however far it strays.
                side = self.fingers.setdefault(point.id(), self.side_of(x))
                self.finger(side, y)
            event.accept()
            return True
        return super().event(event)

    # ---------------------------------------------------------------- painting
    def kept_picture(self, key, make):
        if key not in self._pictures:
            self._pictures[key] = make()
        return self._pictures[key]

    def pitch(self):
        """Everything that does not move, drawn once."""
        theme, together = theme_mode(), self.game.together
        key = (theme, together, self.width(), self.height())
        if self._pitch is None or self._pitch[0] != key:
            ground, ink, _, _, faint = LOOKS[theme]
            picture = QtGui.QPixmap(max(1, key[2]), max(1, key[3]))
            picture.fill(QtGui.QColor(ground))
            s, ox, oy = self.layout_of()
            p = QtGui.QPainter(picture)
            p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
            if theme in ("colour", "night"):
                night = QtGui.QLinearGradient(0, 0, 0, key[3])
                for at, tone in ((0, "#0B1B33"), (0.55, "#0F2D3E"), (0.88, "#1B4A52"), (1, "#2A5A58")):
                    night.setColorAt(at, QtGui.QColor(tone))
                p.fillRect(picture.rect(), night)
            p.translate(ox, oy)
            p.scale(s, s)
            if theme in ("colour", "night") or not together:   # in black and white they would hide the picture
                for x, y, r in SKY:
                    p.fillPath(star_path(x, y, r * 1.7, r * 0.6), QtGui.QColor(faint))
            if theme in ("colour", "night"):
                self._draw_town(p)
                p.fillRect(QtCore.QRectF(0, TALL, WIDE, TALL), QtGui.QColor("#0C2430"))
            if not together:                   # the net, with the crescent at the top of it
                for y in range(150, TALL - 20, 66):
                    p.fillRect(QtCore.QRectF(WIDE / 2 - 6, y, 12, 34), QtGui.QColor(faint))
            x, y = (WIDE - 330, 130) if together else (WIDE / 2, 88)
            if theme in ("colour", "night"):
                glow = QtGui.QRadialGradient(x, y, 150)
                glow.setColorAt(0, QtGui.QColor(255, 214, 107, 70))
                glow.setColorAt(1, QtGui.QColor(255, 214, 107, 0))
                p.fillRect(QtCore.QRectF(x - 150, y - 150, 300, 300), glow)
            p.fillPath(crescent(x, y, 44), QtGui.QColor(ink if theme not in ("colour", "night") else "#E0B04A"))
            p.setPen(QtGui.QPen(QtGui.QColor(ink), 6))
            p.drawLine(0, 3, WIDE, 3)
            p.drawLine(0, TALL - 3, WIDE, TALL - 3)
            p.end()
            self._pitch = (key, picture)
            self._sky = None
        return self._pitch[1]

    @staticmethod
    def _draw_town(p) -> None:
        """A sleeping town along the foot of the coloured sky, low enough not to hide the star."""
        rng, wall, x = random.Random(7), QtGui.QColor("#0C2430"), 0.0
        p.setPen(Qt.PenStyle.NoPen)
        while x < WIDE:
            wide, high = rng.uniform(70, 130), rng.uniform(34, 74)
            p.fillRect(QtCore.QRectF(x, TALL - high, wide + 1, high), wall)
            p.setBrush(wall)
            kind = rng.random()
            if kind < 0.3:
                p.drawEllipse(QtCore.QRectF(x + wide * .15, TALL - high - wide * .32, wide * .7, wide * .7))
            elif kind < 0.42:
                p.fillRect(QtCore.QRectF(x + wide * .44, TALL - high - 62, 13, 64), wall)
                p.drawPolygon(QtGui.QPolygonF([QtCore.QPointF(x + wide * .44 - 3, TALL - high - 60),
                                               QtCore.QPointF(x + wide * .44 + 16, TALL - high - 60),
                                               QtCore.QPointF(x + wide * .44 + 6.5, TALL - high - 84)]))
            for at in range(int(x + 16), int(x + wide - 18), 26):
                if rng.random() < 0.5:
                    p.fillRect(QtCore.QRectF(at, TALL - high + 16, 9, 13), QtGui.QColor("#B98A3C"))
            x += wide

    def sky(self):
        """The pitch with the stars that have been lit so far."""
        pitch = self.pitch()
        if self._sky is None:
            picture = QtGui.QPixmap(pitch)
            self._sky = (self._pitch[0], picture)
            for star in self.landed:
                self._light_one(picture, star)
        return self._sky[1]

    def _light_one(self, picture, star: int) -> None:
        s, ox, oy = self.layout_of()
        x, y = self.place_of(star)
        r = 15.0 if self.game.together else 6 + SKY[star][2] * 1.6
        p = QtGui.QPainter(picture)
        self._put_star(p, ox + x * s, oy + y * s, r * s)
        p.end()

    def _put_star(self, p, x: float, y: float, r: float) -> None:
        """A small lit star, with a glow round it in the coloured theme."""
        theme = theme_mode()

        def make():
            _, ink, _, fill, _ = LOOKS[theme]
            side = int(r * 5) + 4
            picture = QtGui.QPixmap(side, side)
            picture.fill(Qt.GlobalColor.transparent)
            q = QtGui.QPainter(picture)
            q.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
            if theme in ("colour", "night"):
                glow = QtGui.QRadialGradient(side / 2, side / 2, side / 2)
                glow.setColorAt(0, QtGui.QColor(255, 214, 107, 130))
                glow.setColorAt(1, QtGui.QColor(255, 214, 107, 0))
                q.fillRect(picture.rect(), glow)
            q.fillPath(star_path(side / 2, side / 2, r, r * 0.45), QtGui.QColor(fill))
            q.end()
            return picture
        made = self.kept_picture(("lit", theme, round(r, 1)), make)
        p.drawPixmap(QtCore.QPointF(x - made.width() / 2, y - made.height() / 2), made)

    def flight(self, one: tuple) -> tuple[float, float]:
        star, began, x0, y0 = one
        part = min(1.0, max(0.0, (self.now - began) / FLIGHT))
        part = part * part * (3 - 2 * part)
        x, y = self.place_of(star)
        return x0 + (x - x0) * part, y0 + (y - y0) * part - 60 * math.sin(math.pi * part)

    def fall(self) -> tuple[float, float]:
        began, which = self.falling
        part = self.now - began
        return 1500 - which * 420 - 620 * part, 150 + which * 60 + 300 * part

    def draw_lines(self, p, picture: int, part: float, pen) -> None:
        """The lines of a picture, drawn in as [part] goes from 0 to 1. In its own 100 by 100."""
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        for line in star_sky.PICTURES[star_sky.NAMES[picture % len(star_sky.NAMES)]]:
            upto = max(2, math.ceil(len(line) * part))
            p.drawPolyline(QtGui.QPolygonF([QtCore.QPointF(x, y) for x, y in line[:upto]]))

    def _night(self, wide: int, high: int, town: bool = True):
        """A piece of the night, for a picture on the small screen."""
        ground, _, _, _, faint = LOOKS[theme_mode()]
        picture = QtGui.QPixmap(wide, high)
        picture.fill(QtGui.QColor(ground))
        p = QtGui.QPainter(picture)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        if theme_mode() in ("colour", "night"):
            night = QtGui.QLinearGradient(0, 0, 0, high)
            for at, tone in ((0, "#0B1B33"), (0.6, "#0F2D3E"), (1, "#1B4A52")):
                night.setColorAt(at, QtGui.QColor(tone))
            p.fillRect(picture.rect(), night)
            scale = wide / 1000
            p.scale(scale, scale)
            for x, y, r in SKY[::2]:
                p.fillPath(star_path(x * 1000 / WIDE, y * high / scale / TALL, r * 1.5, r * 0.6), QtGui.QColor(faint))
            if town:
                p.translate(0, high / scale - TALL)
                self._draw_town(p)
        p.end()
        return picture

    def small_sky(self, wide: int, high: int):
        """Together's picture so far, for the small screen."""
        game, theme = self.game, theme_mode()

        def make():
            star = LOOKS[theme][3]
            picture = self._night(wide, high, False)
            p = QtGui.QPainter(picture)
            p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
            k = high / 112
            p.translate(wide / 2 - 50 * k, 6 * k)
            p.scale(k, k)
            if game.complete:
                self.draw_lines(p, game.picture, 1.0, QtGui.QPen(QtGui.QColor(star), 1.1))
            lit = star_sky.lit_after(game.picture, game.lit, game.needed)
            for n, (x, y) in enumerate(star_sky.stars_of(game.picture)):
                if n < lit:
                    p.fillPath(star_path(x, y, 2.9, 1.3), QtGui.QColor(star))
            p.end()
            return framed(picture, self.win.side_px(20), self.win.side_px(4))
        for key in [k for k in self._pictures if k[0] == "small sky"]:
            if key[2:4] != (game.picture, game.lit):
                del self._pictures[key]
        return self.kept_picture(("small sky", theme, game.picture, game.lit, game.needed, wide, high), make)

    def rally_sky(self, wide: int, high: int):
        """A match has a little sky too: a star for every hit, and the rally counted in the middle."""
        game, theme = self.game, theme_mode()
        words = self.win.t("starrally.rally", n=str(game.rally))

        def make():
            star = LOOKS[theme][3]
            picture = self._night(wide, high)
            p = QtGui.QPainter(picture)
            p.setRenderHints(QtGui.QPainter.RenderHint.Antialiasing | QtGui.QPainter.RenderHint.TextAntialiasing)
            for n in range(min(len(SKY), game.rally * 2)):
                x, y = SKY[n][0] / WIDE * wide, SKY[n][1] / TALL * high
                if abs(y - high * .46) > high * .13:                # not behind the words
                    self._put_star(p, x, y, self.win.side_px(8))
            p.setFont(face(self.win, words, self.win.side_px(44)))
            p.setPen(QtGui.QColor(LOOKS[theme][1]))
            p.drawText(QtCore.QRectF(0, high * .30, wide, high * .32), Qt.AlignmentFlag.AlignCenter, words)
            p.end()
            return framed(picture, self.win.side_px(20), self.win.side_px(4))
        for key in [k for k in self._pictures if k[0] == "rally sky"]:
            del self._pictures[key]
        return self.kept_picture(("rally sky", theme, words, wide, high), make)

    def poster(self, wide: int, high: int):
        """The game in one picture, for the page where it is chosen."""
        def make():
            _, ink, fill, star, faint = LOOKS[theme_mode()]
            picture = self._night(wide, high)
            p = QtGui.QPainter(picture)
            p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
            k = high / 326
            p.scale(k, k)
            across = wide / k
            for x, y in ((40, 40), (across - 104, 90)):
                p.save()
                p.translate(x, y)
                draw_lantern(p, 150, ink, fill)
                p.restore()
            way = QtGui.QPainterPath(QtCore.QPointF(120, 170))
            way.quadTo(QtCore.QPointF(across * .36, -20), QtCore.QPointF(across * .62, 130))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QtGui.QColor(faint))
            for i in range(16):
                at = way.pointAtPercent(i / 17)
                p.drawEllipse(at, 3 + i * .75, 3 + i * .75)
            p.setPen(QtGui.QPen(QtGui.QColor(ink), 4))
            p.setBrush(QtGui.QColor(star))
            at = way.pointAtPercent(1)
            p.drawPath(star_path(at.x(), at.y(), 46, 20))
            p.setPen(Qt.PenStyle.NoPen)
            p.fillPath(crescent(across * .80, 74, 34), QtGui.QColor(ink if theme_mode() not in ("colour", "night") else "#E0B04A"))
            p.end()
            return framed(picture, self.win.side_px(20), self.win.side_px(4))
        return self.kept_picture(("poster", theme_mode(), wide, high), make)

    def small_lantern(self, reach: int):
        c = colours()

        def make():
            wide, tall = self.win.side_px(34), self.win.side_px(76)
            picture = QtGui.QPixmap(wide, tall)
            picture.fill(Qt.GlobalColor.transparent)
            p = QtGui.QPainter(picture)
            p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
            high = 100 * REACH[reach]
            scale = tall / (100 * REACH[-1] + 48)
            p.translate(wide / 2 - (PADDLE_WIDE + 24) * scale / 2, (tall - (high + 48) * scale) / 2)
            p.scale(scale, scale)
            draw_lantern(p, high, c["ink"], "#E0B04A" if theme_mode() in ("colour", "night") else c["bg"])
            p.end()
            return picture
        return self.kept_picture(("small lantern", reach, theme_mode()), make)

    def lantern(self, side: int, scale: float):
        """A paddle as a picture."""
        theme, high = theme_mode(), self.game.span(side)

        def make():
            _, ink, fill, _, _ = LOOKS[theme]
            picture = QtGui.QPixmap(int((PADDLE_WIDE + 24) * scale) + 2, int((high + 48) * scale) + 2)
            picture.fill(Qt.GlobalColor.transparent)
            p = QtGui.QPainter(picture)
            p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
            p.scale(scale, scale)
            draw_lantern(p, high, ink, fill)
            p.end()
            return picture
        return self.kept_picture(("lantern", theme, high, round(scale, 3)), make)

    def star(self, scale: float):
        theme = theme_mode()

        def make():
            _, ink, _, fill, _ = LOOKS[theme]
            side = int(2 * BALL * 1.4 * scale) + 4
            picture = QtGui.QPixmap(side, side)
            picture.fill(Qt.GlobalColor.transparent)
            p = QtGui.QPainter(picture)
            p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
            p.setPen(QtGui.QPen(QtGui.QColor(ink), 3 * scale))
            p.setBrush(QtGui.QColor(fill))
            p.drawPath(star_path(side / 2, side / 2, BALL * 1.3 * scale, BALL * 0.58 * scale))
            p.end()
            return picture
        return self.kept_picture(("star", theme, round(scale, 3)), make)

    @staticmethod
    def bubble_box(side: int) -> tuple:
        wide, high = 470.0, 140.0
        return (180.0 if side == LEFT else WIDE - 180 - wide, 210.0, wide, high)

    def bubble(self, side: int, which: int, scale: float):
        """A friendly tap on the big screen, in this mat's own language."""
        theme, words = theme_mode(), self.win.t("starrally.tap.%d" % which)

        def make():
            _, _, wide, high = self.bubble_box(side)
            back, ink, fill = {"colour": ("#FDF8EC", "#20463F", "#E0B04A"), "night": ("#FDF8EC", "#20463F", "#E0B04A"), "light": ("#FFFFFF", "#000000", "#FFFFFF"),
                               "dark": ("#000000", "#FFFFFF", "#000000")}[theme]
            picture = QtGui.QPixmap(int(wide * scale) + 1, int(high * scale) + 1)
            picture.fill(Qt.GlobalColor.transparent)
            p = QtGui.QPainter(picture)
            p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
            p.scale(scale, scale)
            p.setPen(QtGui.QPen(QtGui.QColor(ink), 5))
            p.setBrush(QtGui.QColor(back))
            p.drawRoundedRect(QtCore.QRectF(4, 4, wide - 8, high - 8), 40, 40)
            size = max(8, int(92 * scale))
            p.drawPixmap(QtCore.QRectF(28, 24, 92, 92), tap_picture(which, size, ink, fill),
                         QtCore.QRectF(0, 0, size, size))
            font = QtGui.QFont(Fonts.arabic("noto") if self.win.pack.lang == "ur" else Fonts.for_text(words))
            font.setBold(True)
            for px in range(46, 17, -2):
                font.setPixelSize(px)
                if QtGui.QFontMetricsF(font).horizontalAdvance(words) <= wide - 170:
                    break
            p.setFont(font)
            p.drawText(QtCore.QRectF(136, 8, wide - 160, high - 16), Qt.AlignmentFlag.AlignCenter, words)
            p.end()
            return picture
        return self.kept_picture(("bubble", theme, which, words, round(scale, 3)), make)

    def paintEvent(self, _):
        game = self.game
        _, ink, fill, star_fill, faint = LOOKS[theme_mode()]
        s, ox, oy = self.layout_of()
        self._was = self.places()
        p = QtGui.QPainter(self)
        p.drawPixmap(0, 0, self.sky())

        def at(x, y):
            return QtCore.QPointF(ox + x * s, oy + y * s)

        # The score, in blocks. Together there is none.
        _, high = self.header()
        close = self.close_box()
        p.drawPixmap(close.topLeft(), self.pill(self.win.t("starrally.close")))
        words = self.heading() if oy >= 64 else ""
        if words:
            picture = self.pill(words)
            p.drawPixmap(QtCore.QPointF(self.width() * 0.02, (high - picture.height()) / 2), picture)
        block = 22.0
        for side, middle in () if game.together else ((LEFT, WIDE / 2 - 200), (RIGHT, WIDE / 2 + 200)):
            text = str(game.score[self.seen(side)])
            left = middle - (len(text) * 4 - 1) * block / 2
            for n, digit in enumerate(text):
                for i, on in enumerate(DIGITS[digit]):
                    if on == "1":
                        x, y = left + (n * 4 + i % 3) * block, 50 + (i // 3) * block
                        p.fillRect(QtCore.QRectF(at(x, y), QtCore.QSizeF((block - 3) * s,
                                                                          (block - 3) * s)),
                                   QtGui.QColor(ink))

        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        if game.complete and self.shone:
            p.save()
            p.translate(at(WIDE / 2 - 50 * SCALE, 510 - 50 * SCALE))
            p.scale(s * SCALE, s * SCALE)
            part = min(1.0, self.shone / 1.3)
            # In the coloured sky the lines come up with a soft light round them.
            if theme_mode() in ("colour", "night"):
                self._glow_painted = int(self.shone * 15)
                breath = 60 + 30 * math.sin(self._glow_painted / 15 * 2.4)
                self.draw_lines(p, game.picture, part, QtGui.QPen(
                    QtGui.QColor(255, 214, 107, int(breath)), 3.2, Qt.PenStyle.SolidLine,
                    Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            self.draw_lines(p, game.picture, part, QtGui.QPen(
                QtGui.QColor(star_fill), 0.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
                Qt.PenJoinStyle.RoundJoin))
            p.restore()

        for side in (LEFT, RIGHT):
            lantern = self.lantern(side, s)
            x = self.over(FACE[side] + (-PADDLE_WIDE / 2 if side == LEFT else PADDLE_WIDE / 2))
            where = at(x, game.paddles[side])
            if self.glows[side] > 0:
                high = game.span(side)
                p.setPen(QtGui.QPen(QtGui.QColor(star_fill), 7 * s))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawRoundedRect(QtCore.QRectF(where.x() - 34 * s, where.y() - (high / 2 + 12) * s,
                                                68 * s, (high + 24) * s), 26 * s, 26 * s)
            p.drawPixmap(QtCore.QPointF(where.x() - lantern.width() / 2,
                                        where.y() - lantern.height() / 2), lantern)

        if self.falling is not None:
            x, y = self.fall()
            tail = QtGui.QLinearGradient(at(x, y), at(x + 250, y - 121))
            tail.setColorAt(0, QtGui.QColor(star_fill))
            tail.setColorAt(1, QtGui.QColor(0, 0, 0, 0))
            p.setPen(QtGui.QPen(QtGui.QBrush(tail), 6 * s))
            p.drawLine(at(x, y), at(x + 250, y - 121))
            self._put_star(p, at(x, y).x(), at(x, y).y(), 13 * s)
        for one in self.flying:
            if self.now >= one[1]:
                where = at(*self.flight(one))
                self._put_star(p, where.x(), where.y(), 11 * s)

        # Under the star, so that a friendly tap never hides it.
        for side in (LEFT, RIGHT):
            if self.bubbles[side]:
                x, y, _, _ = self.bubble_box(self.seen(side))
                p.drawPixmap(at(x, y), self.bubble(side, self.bubbles[side][1], s))
        if not game.finished:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QtGui.QColor(faint))
            for i, (x, y) in enumerate(self.trail[:-1]):
                r = (3 + i * 1.6) * s
                p.drawEllipse(at(self.over(x), y), r, r)
            picture = self.star(s)
            where = at(self.over(game.x), game.y)
            p.drawPixmap(QtCore.QPointF(where.x() - picture.width() / 2,
                                        where.y() - picture.height() / 2), picture)
        p.end()
