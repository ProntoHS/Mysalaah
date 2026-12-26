"""Challenge mode (3.25): Star Rally between two mats. No Qt here, so it can all be tested.

Each mat shows ITSELF ON THE LEFT and the friend on the right, and each decides only its own
paddle: whether it met the star or missed it. The other mat is told, and never guesses. So the
two cannot disagree about the score, however slow the line.

While the star is away, this mat slows its picture of it by the time the answer takes to come
back, so it reaches the friend's paddle about when their answer does.

TOGETHER, LANTERN LENGTHS AND FRIENDLY TAPS (3.39) are only for two mats that both have them. Each says
"can" when it is matched. A mat, or a service, from before that says nothing back, and then the two play
the match they always could. So VERSION stays at 1 and nobody has to update first.
"""
from __future__ import annotations

import json
import math

from .star_rally import BALL, FACE, LEFT, LEVELS, REACH, RIGHT, TALL, TO_WIN, WIDE, Rules

VERSION = 1
SERVICE = "wss://salaah-play.square-union-9586.workers.dev/play"
SEND_EVERY = 0.05      # the paddle, at most twenty times a second
PING_EVERY = 1.0
SILENCE = 10.0         # nothing from the friend for this long and the game is over
CODE_WAIT = 5 * 60.0
FIND_WAIT = 60.0
FIND_LEVEL = 1         # Medium
CAN = 2                # what this mat can do: 2 is Together, lantern lengths and taps
WAVES = 4              # the friendly taps there are: a number goes over the line, never words
WAVE_EVERY = 2.0       # one tap at most this often, going out
WAVE_HEARD = 1.0       # and coming in, whatever the other mat is doing


def number(value, low: float, high: float) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        return None
    return float(min(high, max(low, value)))


class OnlineRules(Rules):
    """The same game, where the right-hand paddle belongs to somebody else."""

    def __init__(self, rng=None, level: int = 0):
        self.outbox: list[dict] = []
        self.rtt = 0.0
        super().__init__(rng, level, players=2)

    def restart(self) -> None:
        super().restart()
        self.started = False
        self.serves = False        # whether this mat is the one to serve next
        self.speed = 0.0

    @property
    def stretch(self) -> float:
        """How much slower to show a star that is going away."""
        if self.vx <= 0:
            return 1.0
        journey = (FACE[RIGHT] - FACE[LEFT]) / self.vx
        return journey / (journey + min(1.0, self.rtt))

    def serve(self) -> None:
        if not self.serving or not self.serves or not self.started:
            return
        self.serves = False
        super().serve()
        self.outbox.append(self.ball("serve"))

    def ball(self, kind: str) -> dict:
        return {"t": kind, "x": round(self.x, 1), "y": round(self.y, 1),
                "vx": round(self.vx, 1), "vy": round(self.vy, 1), "speed": round(self.speed, 1)}

    def step(self, dt: float) -> list[tuple]:
        if self.finished:
            return []
        happened: list[tuple] = []
        if self.serving:
            if self.serves and self.started:
                self.wait -= dt
                if self.wait <= 0:
                    self.serve()
            return happened
        dt *= self.stretch
        parts = max(1, int(math.ceil(math.hypot(self.vx, self.vy) * dt / 20.0)))
        for _ in range(parts):
            self._move_ball(dt / parts, happened)
            if self.serving or self.finished:
                break
        return happened

    def _move_ball(self, dt: float, happened: list) -> None:
        going_away = self.vx > 0
        if going_away:
            stop = FACE[RIGHT] - BALL
            if self.x >= stop:
                return                     # at their paddle: their answer says what happened
            self.x = min(stop, self.x + self.vx * dt)
            self.y += self.vy * dt
            if self.y < BALL:
                self.y, self.vy = 2 * BALL - self.y, -self.vy
            elif self.y > TALL - BALL:
                self.y, self.vy = 2 * (TALL - BALL) - self.y, -self.vy
            return
        was_rally = self.rally
        super()._move_ball(dt, happened)
        if self.rally > was_rally:         # my paddle met it
            self.outbox.append({**self.ball("hit"), "rally": self.rally})
        for event in happened:
            if event in (("point", RIGHT), ("oops", LEFT)):  # I missed: tell them, and it is mine to serve again
                self.outbox.append({"t": "miss"})
                self.serves = not self.finished

    def their_ball(self, message: dict) -> list[tuple]:
        """Their "serve" or "hit", turned to face this way. Nothing unless it makes sense."""
        speeds = self.serve_speed
        x = number(message.get("x"), 0, WIDE)
        y = number(message.get("y"), BALL, TALL - BALL)
        vx = number(message.get("vx"), -speeds * 3, speeds * 3)
        vy = number(message.get("vy"), -speeds * 3, speeds * 3)
        speed = number(message.get("speed"), speeds, speeds * 2)
        if None in (x, y, vx, vy, speed) or vx == 0 or self.finished:
            return []
        self.x, self.y, self.vx, self.vy, self.speed = WIDE - x, y, -vx, vy, speed
        self.started = True
        self.serves = False
        if message.get("t") != "hit":
            return []
        self.rally += 1
        self.longest = max(self.longest, self.rally)
        happened = [("hit", RIGHT, self.x, self.y)]
        self._light(happened)
        return happened

    def their_miss(self) -> list[tuple]:
        if self.finished:
            return []
        if self.together:
            happened = []
            self._missed(RIGHT, happened)
            return happened
        happened = [("point", LEFT)]
        self.score[LEFT] += 1
        self.rally = 0
        if self.score[LEFT] >= TO_WIN:
            self.winner = LEFT
            self.vx = self.vy = 0.0
            happened.append(("won", LEFT))
        else:
            self._hold(1)          # theirs to serve: it will arrive as a "serve"
        return happened


class Match:
    """One go at playing somebody, from pressing the button to the last message.

    ``state`` is one of: connecting, code (waiting for the friend to type it), joining,
    finding, ready (matched; the host presses Play), playing, over. ``why`` says how it ended.
    The connection is anything with send(text), poll() and close(): see wsclient.Client.
    """

    def __init__(self, link, how: str, code: str = "", level: int = 0, rng=None):
        self.link = link
        self.how = how             # "host", "join" or "find"
        self.wanted = code
        self.level = level
        self.rules = OnlineRules(rng, level)
        self.state = "connecting"
        self.why = ""
        self.code = ""
        self.host = False
        self.found_by = ""
        self.games = 0             # begun with this friend
        self.friend_can = 0        # what the friend's mat can do
        self.reach = 0             # how long the lantern on this mat is to be
        self.their_reach = 0
        self.waved = self.heard_a_wave = -WAVE_EVERY
        self.quiet = 0.0           # since the friend was last heard
        self.waited = 0.0
        self.since_ping = 0.0
        self.since_paddle = SEND_EVERY
        self.sent_y: float | None = None
        self.clock = 0.0

    @property
    def over(self) -> bool:
        return self.state == "over"

    def say(self, message: dict) -> None:
        self.link.send(json.dumps(message, separators=(",", ":")))

    def end(self, why: str, tell: str | None = None) -> None:
        if self.over:
            return
        if tell:
            self.say({"t": "bye", "why": tell})
        self.state, self.why = "over", why
        self.link.close()

    def leave(self, why: str = "quit") -> None:
        self.end("left", why)

    @property
    def both_can(self) -> bool:
        return self.friend_can >= 2

    def play(self, together: bool = False, picture: int = 0) -> None:
        """The host's Play, and its "again" after a game."""
        if not self.host or self.state not in ("ready", "playing"):
            return
        together = together and self.both_can
        self.begin(self.level, together, picture)
        message = {"t": "start", "level": self.level}
        if together:
            message.update(mode=1, picture=picture)
        self.say(message)

    def set_reach(self, reach: int) -> None:
        self.reach = reach
        if self.both_can and self.found_by == "friend" and self.state in ("ready", "playing"):
            self.say({"t": "reach", "n": reach})

    def wave(self, which: int) -> list[tuple]:
        """A friendly tap. Not more than one every two seconds."""
        if not self.both_can or self.state not in ("ready", "playing") \
                or self.clock - self.waved < WAVE_EVERY:
            return []
        self.waved = self.clock
        self.say({"t": "wave", "n": which})
        return [("wave", LEFT, which)]

    def begin(self, level: int, together: bool = False, picture: int = 0) -> None:
        self.games += 1
        self.level = self.rules.level = level
        self.rules.together, self.rules.picture = together, picture
        # Longer lanterns are between friends who both see them, never against a stranger.
        fair = self.both_can and self.found_by == "friend"
        self.rules.reach = [self.reach, self.their_reach] if fair else [0, 0]
        self.rules.restart()
        self.rules.outbox.clear()
        self.rules.serves = self.host
        self.rules.started = True
        self.sent_y = None
        self.state = "playing"

    def step(self, dt: float) -> list[tuple]:
        """Move on by [dt]: take what has arrived, play, send. Returns what happened."""
        if self.over:
            return []
        self.clock += dt
        happened: list[tuple] = []
        for item in self.link.poll():
            if item[0] == "open":
                self.opened()
            elif item[0] == "text":
                happened += self.heard(item[1])
            elif item[0] == "closed":
                self.end("unreachable" if self.state in ("connecting", "code", "joining",
                                                         "finding") else "lost")
            if self.over:
                return happened
        if self.state in ("connecting", "joining"):
            self.waited += dt
            if self.waited > 12:
                self.end("unreachable")
        elif self.state in ("code", "finding"):
            self.waited += dt
            if self.waited > (CODE_WAIT if self.state == "code" else FIND_WAIT):
                self.end("expired" if self.state == "code" else "nobody", "quit")
        elif self.state in ("ready", "playing"):
            self.quiet += dt
            self.since_ping += dt
            self.since_paddle += dt
            if self.quiet > SILENCE:
                self.end("lost", "quit")
                return happened
            if self.since_ping >= PING_EVERY:
                self.since_ping = 0.0
                self.say({"t": "ping", "n": round(self.clock, 3)})
            if self.state == "playing":
                happened += self.rules.step(dt)
                y = round(self.rules.paddles[LEFT], 1)
                if y != self.sent_y and self.since_paddle >= SEND_EVERY:
                    self.sent_y, self.since_paddle = y, 0.0
                    self.say({"t": "p", "y": y})
                for message in self.rules.outbox:
                    self.say(message)
                self.rules.outbox.clear()
        return happened

    def opened(self) -> None:
        first = {"host": "host", "join": "join", "find": "find"}[self.how]
        message = {"t": first, "v": VERSION}
        if self.how == "join":
            message["code"] = self.wanted
        self.say(message)
        self.state = {"host": "connecting", "join": "joining", "find": "finding"}[self.how]

    def heard(self, text: str) -> list[tuple]:
        try:
            message = json.loads(text)
            kind = message["t"]
        except (ValueError, KeyError, TypeError):
            return []
        if kind == "code" and self.how == "host":
            self.code = str(message.get("code", ""))[:6]
            self.state, self.waited = "code", 0.0
        elif kind == "matched":
            self.host = message.get("host") is True
            self.found_by = "find" if message.get("how") == "find" else "friend"
            self.state, self.quiet = "ready", 0.0
            if self.found_by == "find":
                self.level = self.rules.level = FIND_LEVEL
            self.say({"t": "can", "n": CAN})
            if self.found_by == "find" and self.host:
                self.play()
        elif kind == "no":
            why = message.get("why")
            self.end(why if why in ("code", "wait", "busy", "version", "expired") else "busy")
        elif kind == "gone":
            why = message.get("why")
            self.end({"pray": "friend_pray", "quit": "friend_quit",
                      "sleep": "friend_quit"}.get(why, "friend_lost"))
        elif self.state in ("ready", "playing"):
            self.quiet = 0.0
            if kind == "ping":
                n = number(message.get("n"), 0, 1e9)
                if n is not None:
                    self.say({"t": "pong", "n": n})
            elif kind == "pong":
                n = number(message.get("n"), 0, 1e9)
                if n is not None and n <= self.clock:
                    self.rules.rtt = self.clock - n
            elif kind == "start" and not self.host:
                level = number(message.get("level"), 0, len(LEVELS) - 1)
                if level is not None:
                    mode = number(message.get("mode"), 0, 1)
                    picture = number(message.get("picture"), 0, 99)
                    self.begin(int(level), mode == 1, int(picture or 0))
            elif kind == "can":
                self.friend_can = int(number(message.get("n"), 0, 99) or 0)
                if self.reach:
                    self.set_reach(self.reach)
            elif kind == "reach":
                n = number(message.get("n"), 0, len(REACH) - 1)
                if n is not None:
                    self.their_reach = int(n)
            elif kind == "wave":
                n = number(message.get("n"), 0, WAVES - 1)
                if n is not None and self.clock - self.heard_a_wave >= WAVE_HEARD:
                    self.heard_a_wave = self.clock
                    return [("wave", RIGHT, int(n))]
            elif self.state == "playing":
                if kind == "p":
                    y = number(message.get("y"), 0, TALL)
                    if y is not None:
                        self.rules.move(RIGHT, y)
                elif kind in ("serve", "hit"):
                    return self.rules.their_ball(message)
                elif kind == "miss":
                    return self.rules.their_miss()
        return []
