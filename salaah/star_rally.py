"""Star Rally: the eighth children's game, and the first for two (3.24).

Old-school bat and ball. A child at each end slides a finger up and down their own half of the screen
to move a lantern paddle, and the two knock a star back and forth. First to seven. With one player
the computer takes the right-hand side.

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
from .theme import mode as theme_mode, palette
from .winning import announce_if_won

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

#: name, paddle height, serve speed, the computer's speed, how far out the computer may aim
LEVELS = (("easy", 280.0, 650.0, 420.0, 240.0),
          ("medium", 230.0, 850.0, 600.0, 170.0),
          ("hard", 190.0, 1050.0, 860.0, 125.0))


class Rules:
    def __init__(self, rng: random.Random | None = None, level: int = 0, players: int = 2):
        self.rng = rng or random.Random()
        self.level = level
        self.players = players
        self.restart()

    @property
    def paddle(self) -> float:
        return LEVELS[self.level][1]

    def restart(self) -> None:
        self.paddles = [TALL / 2, TALL / 2]
        self.score = [0, 0]
        self.rally = 0
        self.longest = 0
        self.winner: int | None = None
        self.started = False        # nothing is served until somebody is ready
        self.aim = TALL / 2
        self._hold(self.rng.choice((-1, 1)))

    @property
    def finished(self) -> bool:
        return self.winner is not None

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
        half = self.paddle / 2 + CAP        # the lantern's caps stay on the pitch too
        self.paddles[side] = min(TALL - half, max(half, float(y)))

    def ready(self) -> None:
        self.started = True

    def serve(self) -> None:
        if not self.serving:
            return
        self.started = True
        speed = LEVELS[self.level][2]
        angle = math.radians(self.rng.uniform(-28, 28))
        self.vx = self.toward * speed * math.cos(angle)
        self.vy = speed * math.sin(angle)
        self.speed = speed
        self._think()

    def _think(self) -> None:
        """The computer picks where to meet the star, not quite exactly."""
        if self.players != 1 or self.vx <= 0:
            return
        time = max(0.0, (FACE[RIGHT] - BALL - self.x) / self.vx)
        span = TALL - 2 * BALL
        at = (self.y - BALL + self.vy * time) % (2 * span)
        at = at if at <= span else 2 * span - at
        out = LEVELS[self.level][4]
        self.aim = at + BALL + self.rng.uniform(-out, out)

    def step(self, dt: float) -> list[tuple]:
        """Move everything on. Returns what happened, for the screen to animate."""
        if self.finished:
            return []
        happened: list[tuple] = []
        if self.players == 1:
            goal = self.aim if self.vx > 0 else TALL / 2
            reach = LEVELS[self.level][3] * dt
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
        if crossed and abs(off) <= self.paddle / 2 + BALL * 0.8:
            self.speed = min(self.speed * QUICKER, LEVELS[self.level][2] * FASTEST)
            angle = max(-1.0, min(1.0, off / (self.paddle / 2))) * STEEP
            self.vx = way * self.speed * math.cos(angle)
            self.vy = self.speed * math.sin(angle)
            self.x = FACE[side] + way * BALL
            self.rally += 1
            self.longest = max(self.longest, self.rally)
            happened.append(("hit", side, self.x, self.y))
            self._think()
        elif self.x < -BALL or self.x > WIDE + BALL:
            scorer = RIGHT if self.x < 0 else LEFT
            self.score[scorer] += 1
            self.rally = 0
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
#: ground, ink, paddle fill, star fill, faint
LOOKS = {"colour": ("#0F2A33", "#FDF8EC", "#E0B04A", "#FFD66B", "#5E7C86"),
         "light": ("#FFFFFF", "#000000", "#FFFFFF", "#000000", "#000000"),
         "dark": ("#000000", "#FFFFFF", "#000000", "#FFFFFF", "#FFFFFF")}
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
        self._pitch: tuple | None = None
        self._pictures: dict = {}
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
        self._heard = ("", "")
        self.overlay = None
        self.companion = self._build_companion()
        self.changed.connect(self.retell)
        self.follow_theme()

    # ---------------------------------------------------------------- the side screen
    def _build_companion(self):
        panel = QtWidgets.QWidget()
        panel.setObjectName("starRallyCompanion")
        side = self.win.side_px
        layout = QtWidgets.QVBoxLayout(panel)
        layout.setContentsMargins(side(22), side(22), side(22), side(22))
        layout.setSpacing(side(12))

        def label(name, wrap=True):
            w = QtWidgets.QLabel(alignment=Qt.AlignmentFlag.AlignCenter)
            w.setObjectName(name)
            w.setWordWrap(wrap)
            layout.addWidget(w)
            return w

        self.title = label("gameTitle")
        self.instruction = label("gameStatus")
        layout.addStretch(1)
        # The score reads the way the pitch does, left then right, in every language.
        board = QtWidgets.QWidget()
        board.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        row = QtWidgets.QHBoxLayout(board)
        row.setContentsMargins(0, 0, 0, 0)
        self.left_score, self.dash, self.right_score = (
            QtWidgets.QLabel(alignment=Qt.AlignmentFlag.AlignCenter) for _ in range(3))
        self.dash.setText(":")
        row.addStretch(1)
        for w in (self.left_score, self.dash, self.right_score):
            row.addWidget(w)
        row.addStretch(1)
        layout.addWidget(board)
        self.rally_shown = label("gameStatus", False)
        self.longest_shown = label("gameStatus", False)
        self.status = label("gameStatus")
        self.status.setMinimumHeight(side(90))
        layout.addStretch(1)

        def button(press):
            w = QtWidgets.QPushButton()
            w.setObjectName("gameButton")
            w.setCursor(Qt.CursorShape.PointingHandCursor)
            w.setMinimumHeight(side(72))
            w.clicked.connect(press)
            return w

        self.challenge_button = button(self.open_challenge)
        layout.addWidget(self.challenge_button)
        layout.addSpacing(side(10))
        self.players_button = button(self.change_players)
        layout.addWidget(self.players_button)
        layout.addSpacing(side(10))
        self.level_button = button(self.cycle_level)
        layout.addWidget(self.level_button)
        layout.addSpacing(side(10))
        row = QtWidgets.QHBoxLayout()
        row.setSpacing(side(14))
        self.new_button = button(self.start_again)
        self.exit_button = button(self.leave.emit)
        row.addWidget(self.new_button, 1)
        row.addWidget(self.exit_button, 1)
        layout.addLayout(row)
        return panel

    def said(self) -> str:
        t, game = self.win.t, self.game
        if self.match is not None:
            if not game.finished:
                return ""
            return t("challenge.you_win" if game.winner == LEFT else "challenge.friend_wins")
        if game.finished:
            if game.players == 1:
                return t("starrally.you_win" if game.winner == LEFT else "starrally.computer_wins")
            return t("starrally.left_wins" if game.winner == LEFT else "starrally.right_wins")
        return t("starrally.serve") if game.serving and not game.started else ""

    def retell(self) -> None:
        t, game = self.win.t, self.game
        self.title.setText(t("starrally.title"))
        match = self.match
        self.instruction.setText(t("challenge.you" if match else "starrally.instruction"))
        self.left_score.setText(str(game.score[LEFT]))
        self.right_score.setText(str(game.score[RIGHT]))
        self.rally_shown.setText(t("starrally.rally", n=str(game.rally)))
        self.longest_shown.setText(t("starrally.longest", n=str(game.longest)))
        self.status.setText(self.said())
        self.players_button.setText(t("starrally.players.%d" % game.players))
        self.level_button.setText(t("starrally.level." + LEVELS[game.level][0]))
        self.new_button.setText(t("mosque_maze.new_game"))
        self.exit_button.setText(t("mosque_maze.exit"))
        self.challenge_button.setText(t("challenge.button"))
        self.challenge_button.setVisible(match is None and bool(self.win.settings.online_play))
        self.players_button.setVisible(match is None)
        self.level_button.setVisible(match is None)
        self.new_button.setVisible(match is None or (match.host and game.finished))
        if match is not None:
            self.new_button.setText(t("challenge.again"))
        for w, size, bold in ((self.title, 40, True), (self.instruction, 26, False),
                              (self.left_score, 120, True), (self.dash, 80, True),
                              (self.right_score, 120, True), (self.rally_shown, 30, False),
                              (self.longest_shown, 30, False), (self.status, 30, True),
                              (self.challenge_button, 30, True),
                              (self.players_button, 30, True), (self.level_button, 30, True),
                              (self.new_button, 28, True), (self.exit_button, 28, True)):
            # Urdu needs a face that can join its letters; the Latin face's stand-in does not.
            font = QtGui.QFont(Fonts.arabic("noto") if self.win.pack.lang == "ur"
                               else Fonts.for_text(w.text()))
            font.setPixelSize(self.win.side_px(size))
            font.setBold(bold)
            w.setFont(font)
            # The panel's stylesheet would otherwise hand every one of them the main screen's size.
            w.setStyleSheet(f"font-size: {self.win.side_px(size)}px; "
                            f"font-weight: {'bold' if bold else 'normal'}; "
                            f"font-family: '{font.family()}';")

    def follow_theme(self) -> None:
        c = palette()
        radius, edge = self.win.side_px(11), self.win.side_px(3)
        self.companion.setStyleSheet(
            f"QWidget#starRallyCompanion {{ background: {c.paper}; color: {c.ink}; }}"
            f"QLabel {{ color: {c.ink}; background: {c.paper}; }}"
            f"QPushButton#gameButton {{ background: {c.paper}; color: {c.ink}; "
            f"border: {edge}px solid {c.ink}; border-radius: {radius}px; }}"
            f"QPushButton#gameButton:pressed {{ background: {c.pressed}; color: {c.ink}; }}")
        self._pitch = None
        self._pictures.clear()
        self.retell()
        self.update()

    # ---------------------------------------------------------------- playing
    def start_again(self) -> None:
        if self.match is not None:
            if self.game.finished:
                self.match.play()
                self.after_challenge([])
            return
        self.game.restart()
        self.fingers.clear()
        self.trail = []
        self.glows = [0.0, 0.0]
        self.changed.emit()
        announce_if_won(self, False)
        self._run()
        self.update()

    def cycle_level(self) -> None:
        self.game.level = (self.game.level + 1) % len(LEVELS)
        self.start_again()

    def change_players(self) -> None:
        self.game.players = 1 if self.game.players == 2 else 2
        self.start_again()

    def takes_the_arrows(self) -> bool:
        """Whether the ring's up and down belong to the game just now rather than to the volume:
        only with one player, who has the left paddle. Two children have two fingers."""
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
        if action in (LOUDER, QUIETER):
            self.game.ready()
            self.game.move(LEFT, self.game.paddles[LEFT] + (-RING_STEP if action == LOUDER else RING_STEP))
        elif self.match is None:
            self.game.serve()
        self.changed.emit()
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
        self.game = self.match.rules
        self.trail, self.glows = [], [0.0, 0.0]
        self._heard = ("", "")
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
        if self.match is not None:
            self.match.play()
            self.after_challenge([])

    def end_challenge(self, why: str = "quit") -> None:
        """Hang up, if there is anything to hang up, and go back to the game on this mat."""
        match, self.match = self.match, None
        if match is None:
            return
        match.leave(why)
        self.game = self.alone
        self.fingers.clear()
        self.trail, self.glows = [], [0.0, 0.0]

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
        now = (match.state, match.why if match.over else match.code)
        if now != self._heard:
            self._heard = now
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
                overlay.close_page()
                self.trail, self.glows = [], [0.0, 0.0]
                announce_if_won(self, False)
                self.win.stir()
            elif state == "over":
                why = match.why
                self._timer.stop()
                self.end_challenge()
                self.game.restart()
                if why != "left":
                    overlay.show_page("over", why)
            self.changed.emit()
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
        if match is None:
            happened = self.game.step(dt)
        else:
            happened = match.step(dt)
            if match.state in ("connecting", "joining", "code", "finding"):
                self.win.stir()          # somebody is waiting at the mat

        self.glows = [max(0.0, g - dt) for g in self.glows]
        for event in happened:
            if event[0] == "hit":
                self.win.effects.play("paddle")
                self.glows[event[1]] = 0.18
                if self.fingers:          # fingers held still are still somebody playing
                    self.win.stir()
            elif event[0] == "point":
                self.trail = []
            elif event[0] == "won":
                self.win.effects.play("finish")
        if not self.game.serving:
            self.trail = (self.trail + [(self.game.x, self.game.y)])[-9:]
        if happened:
            self.changed.emit()
        if self.game.finished:
            if self.match is None:
                self._timer.stop()
            self.trail = []
            announce_if_won(self, self.match is None or self.game.winner == LEFT)
        if match is not None:
            self.after_challenge(happened)
        self.update()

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
        return s, (w - WIDE * s) / 2, (h - TALL * s) / 2

    def to_game(self, point) -> tuple[float, float]:
        s, ox, oy = self.layout_of()
        return (point.x() - ox) / s, (point.y() - oy) / s

    def side_of(self, x: float) -> int:
        if self.match is not None:         # one child here, and the whole pitch is theirs
            return LEFT
        return LEFT if x < WIDE / 2 else RIGHT

    def finger(self, side: int, y: float) -> None:
        """A finger at height [y] in one half of the pitch. The computer's half is not to be had."""
        if self._menu_up() or self.game.finished or (self.game.players == 1 and side == RIGHT):
            return
        first = not self.game.started
        self.game.ready()
        self.game.move(side, y)
        if first:
            self.changed.emit()
        self.update()

    def mousePressEvent(self, event):
        self.fingers[-1] = self.side_of(self.to_game(event.position())[0])
        self.finger(self.fingers[-1], self.to_game(event.position())[1])

    def mouseMoveEvent(self, event):
        if -1 in self.fingers:
            self.finger(self.fingers[-1], self.to_game(event.position())[1])

    def mouseReleaseEvent(self, event):
        self.fingers.pop(-1, None)

    def event(self, event):
        kinds = (QtCore.QEvent.Type.TouchBegin, QtCore.QEvent.Type.TouchUpdate,
                 QtCore.QEvent.Type.TouchEnd, QtCore.QEvent.Type.TouchCancel)
        if event.type() in kinds and not self._menu_up():
            if event.type() == QtCore.QEvent.Type.TouchCancel:
                self.fingers.clear()
            for point in event.points():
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
    def pitch(self):
        """Everything that does not move, drawn once."""
        theme = theme_mode()
        key = (theme, self.width(), self.height())
        if self._pitch is None or self._pitch[0] != key:
            ground, ink, _, _, faint = LOOKS[theme]
            picture = QtGui.QPixmap(max(1, key[1]), max(1, key[2]))
            picture.fill(QtGui.QColor(ground))
            s, ox, oy = self.layout_of()
            p = QtGui.QPainter(picture)
            p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
            p.translate(ox, oy)
            p.scale(s, s)
            rng = random.Random(24)
            for _ in range(70):
                x, y, r = rng.uniform(30, WIDE - 30), rng.uniform(30, TALL - 30), rng.uniform(2, 5)
                p.fillPath(star_path(x, y, r * 1.7, r * 0.6), QtGui.QColor(faint))
            # the net, with a crescent at the top of it
            for y in range(150, TALL - 20, 66):
                p.fillRect(QtCore.QRectF(WIDE / 2 - 6, y, 12, 34), QtGui.QColor(faint))
            moon = QtGui.QPainterPath()
            moon.addEllipse(QtCore.QPointF(WIDE / 2, 88), 44, 44)
            bite = QtGui.QPainterPath()
            bite.addEllipse(QtCore.QPointF(WIDE / 2 + 20, 76), 38, 38)
            p.fillPath(moon.subtracted(bite), QtGui.QColor(ink if theme != "colour" else "#E0B04A"))
            pen = QtGui.QPen(QtGui.QColor(ink), 6)
            p.setPen(pen)
            p.drawLine(0, 3, WIDE, 3)
            p.drawLine(0, TALL - 3, WIDE, TALL - 3)
            p.end()
            self._pitch = (key, picture)
        return self._pitch[1]

    def lantern(self, scale: float):
        """A paddle as a picture: a slim lantern, its flat face the part that plays."""
        theme = theme_mode()
        high = self.game.paddle
        key = ("lantern", theme, high, round(scale, 3))
        if key not in self._pictures:
            _, ink, fill, _, _ = LOOKS[theme]
            wide, tall = PADDLE_WIDE + 24, high + 48
            picture = QtGui.QPixmap(int(wide * scale) + 2, int(tall * scale) + 2)
            picture.fill(Qt.GlobalColor.transparent)
            p = QtGui.QPainter(picture)
            p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
            p.scale(scale, scale)
            p.setPen(QtGui.QPen(QtGui.QColor(ink), 5))
            p.setBrush(QtGui.QColor(fill))
            body = QtCore.QRectF(12, 24, PADDLE_WIDE, high)
            p.drawRoundedRect(body, 16, 16)
            for y, way in ((24, -1), (24 + high, 1)):
                cap = QtGui.QPolygonF([QtCore.QPointF(14, y), QtCore.QPointF(wide - 14, y),
                                       QtCore.QPointF(wide / 2, y + way * 16)])
                p.drawPolygon(cap)
                p.drawEllipse(QtCore.QPointF(wide / 2, y + way * 18), 4, 4)
            # the lantern's glazing bars
            p.drawLine(QtCore.QPointF(wide / 2, 40), QtCore.QPointF(wide / 2, 8 + high))
            for y in (24 + high * 0.25, 24 + high * 0.75):
                p.drawLine(QtCore.QPointF(14, y), QtCore.QPointF(wide - 14, y))
            p.end()
            self._pictures[key] = picture
        return self._pictures[key]

    def star(self, scale: float):
        theme = theme_mode()
        key = ("star", theme, round(scale, 3))
        if key not in self._pictures:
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
            self._pictures[key] = picture
        return self._pictures[key]

    def paintEvent(self, _):
        game = self.game
        _, ink, fill, star_fill, faint = LOOKS[theme_mode()]
        s, ox, oy = self.layout_of()
        p = QtGui.QPainter(self)
        p.drawPixmap(0, 0, self.pitch())

        def at(x, y):
            return QtCore.QPointF(ox + x * s, oy + y * s)

        # The score, in blocks.
        block = 22.0
        for side, middle in ((LEFT, WIDE / 2 - 200), (RIGHT, WIDE / 2 + 200)):
            text = str(game.score[side])
            left = middle - (len(text) * 4 - 1) * block / 2
            for n, digit in enumerate(text):
                for i, on in enumerate(DIGITS[digit]):
                    if on == "1":
                        x, y = left + (n * 4 + i % 3) * block, 50 + (i // 3) * block
                        p.fillRect(QtCore.QRectF(at(x, y), QtCore.QSizeF((block - 3) * s,
                                                                          (block - 3) * s)),
                                   QtGui.QColor(ink))

        lantern = self.lantern(s)
        for side in (LEFT, RIGHT):
            x = FACE[side] + (-PADDLE_WIDE / 2 if side == LEFT else PADDLE_WIDE / 2)
            where = at(x, game.paddles[side])
            if self.glows[side] > 0:
                p.setPen(QtGui.QPen(QtGui.QColor(star_fill), 7 * s))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawRoundedRect(QtCore.QRectF(where.x() - 34 * s, where.y() - (game.paddle / 2 + 12) * s,
                                                68 * s, (game.paddle + 24) * s), 26 * s, 26 * s)
            p.drawPixmap(QtCore.QPointF(where.x() - lantern.width() / 2,
                                        where.y() - lantern.height() / 2), lantern)

        if not game.finished:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QtGui.QColor(faint))
            for i, (x, y) in enumerate(self.trail[:-1]):
                r = (3 + i * 1.6) * s
                p.drawEllipse(at(x, y), r, r)
            picture = self.star(s)
            where = at(game.x, game.y)
            p.drawPixmap(QtCore.QPointF(where.x() - picture.width() / 2,
                                        where.y() - picture.height() / 2), picture)
        p.end()
