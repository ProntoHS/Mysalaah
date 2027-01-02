"""Story mode: a Knowledge topic told aloud, its pages turning by themselves.

Harry, 30 December 2026: "a floating button on main screen that says storymode. this activates an auto
slide & transition aswell as narration of the text on screen ... ambient sound effects throughout".

A topic has it when assets/content/topics/<topic>/story/<lang>.json is there: one recording for the whole
topic, the place in it where each page begins, and when every word is said. ONLY in the language that is
showing, never English over another language's words. Ramadan in English is the first, as a test.

IT IS PLAYED BY win.recitation, the player the Qur'an and the prayers use, and by no other. So the ring's
middle button holds it, the volume moves it, sleep waits for it, and the call to prayer, Home and the 7"
stop it, all without knowing that it exists. The story only watches where that player has got to.

THE PICTURE HAS THE WHOLE OF THE BIG SCREEN while it is told, on a mat with a 7" for the words: story_wide.py.

WITH THE SOUND OFF it is told in silence, on a clock of its own: the pages turn and the words light.
"""
from __future__ import annotations

import html
import json
import math
import time
from pathlib import Path

from . import audio, saver, theme
from .qt import QtCore, QtGui, QtWidgets, Qt
from .render import Fonts
from .story_wide import Wide

BRICK = "#B4443A"
TICK = 60               # milliseconds between looks at where the voice has got to
MELT = 1.0              # seconds for one page's picture to become the next's
NEAR = .07              # how far into the picture the slow movement goes
SETTLE = 1.2            # seconds for the movement to begin, and to come to rest
QUIET_AFTER = 4.0       # seconds before the button steps back

#: HOW LONG THE VOICE OF A STORY TAKES TO BE HEARD, in seconds. Everywhere else on the mat that is audio.LATE, half a
#: second. Harry, by ear on the mat, 1 January 2027: in the stories the red ran half a second ahead all the same, and on the
#: Qur'an's page and in the prayer it did not. The mat is at its busiest as a story begins, with the picture growing over the
#: whole screen, which is the likely reason; it has not been measured. He had it half a second more at first, and the next day a
#: quarter. Words, pages, glows and the glide all go by this. Change THIS for the stories: audio.LATE is the Qur'an and the prayer.
LATE = audio.LATE + .25


def heard(position: float) -> float:
    return position - LATE


def load(assets: Path, topic: str, lang: str, pages: int) -> dict | None:
    """The story for a topic in this language, or None. It must be for these very pages."""
    folder = Path(assets) / "content" / "topics" / topic / "story"
    try:
        data = json.loads((folder / f"{lang}.json").read_text(encoding="utf-8"))
        told = data["pages"]
        if len(told) != pages or any(p["to"] <= p["from"] for p in told):
            return None
        data["file"] = folder / data["audio"]
        return data if data["file"].is_file() else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def lit(words: str, count: int, colour: str) -> str:
    """[words] with the first [count] in [colour]: every word said stays lit, as on the Qur'an's pages."""
    parts = [html.escape(w) for w in words.split()]
    said, rest = " ".join(parts[:count]), " ".join(parts[count:])
    # A tag even with nothing said, so that the lettering is laid out the same way from the first word on.
    return f'<span style="color:{colour}">{said}</span>{" " if said and rest else ""}<span>{rest}</span>'


def at_frame(follow: list, now: float) -> int:
    """Which frame of the film belongs to this moment: [[time, frame], ...], and evenly between them."""
    before = [0., 0]
    for when, frame in follow:
        if now < when:
            return int(before[1] + (frame - before[1]) * (now - before[0]) / (when - before[0]))
        before = [when, frame]
    return before[1]


class Drift:
    """The slow movement over the picture, and the melting of one page into the next. StoryFilm asks it
    how to draw; without one a film is drawn exactly as it always was."""
    MELT = MELT

    def __init__(self):
        self.before: QtGui.QPixmap | None = None
        self.melting = 0.               # when the melting began
        self.share = 0.                 # 0 at rest, 1 when moving in full
        self.way = 0                    # which of the movements this page has
        self.along = 0.                 # how far through the page, 0 to 1

    def part_of(self, frame: QtCore.QRectF) -> QtCore.QRectF:
        """The part of the film that is shown: all of it at rest, and never past its edge."""
        k = self.along * self.along * (3 - 2 * self.along)
        near = self.share * NEAR * (k if self.way == 0 else 1 - k if self.way == 2 else .8)
        w, h = frame.width() * (1 - near), frame.height() * (1 - near)
        across = {0: .5, 1: k, 2: .5, 3: 1 - k}[self.way]
        return QtCore.QRectF((frame.width() - w) * across, (frame.height() - h) * .5, w, h)

    def draw(self, p: QtGui.QPainter, where: QtCore.QRectF, frame: QtGui.QPixmap) -> None:
        p.drawPixmap(where, frame, self.part_of(QtCore.QRectF(frame.rect())))
        gone = (time.monotonic() - self.melting) / MELT
        if self.before is not None and gone < 1:
            p.save()
            p.setOpacity(p.opacity() * (1 - gone * gone * (3 - 2 * gone)))
            p.drawPixmap(where, self.before, QtCore.QRectF(self.before.rect()))
            p.restore()

    @property
    def melts(self) -> bool:
        return self.before is not None and time.monotonic() - self.melting < MELT


def lettering(widget, px, words: str = "") -> QtGui.QFont:
    """The face of a key. [words] decides it: Urdu and Arabic need one that can join their letters (3.62)."""
    font = QtGui.QFont(widget.font())
    family = Fonts.for_panel(words)
    if family == Fonts.arabic("noto") and family:
        font.setFamilies([family])
    font.setBold(True)
    font.setPixelSize(px(32))
    return font


def key_size(widget, px, names: list[str]) -> tuple[int, int]:
    """Room for the longest of these, so that a key does not change its size with its words."""
    wide = max((QtGui.QFontMetrics(lettering(widget, px, w)).horizontalAdvance(w) for w in names), default=0)
    return wide + px(118), px(80)


def draw_key(q, widget, px, where: QtCore.QRect, words: str, mark: str, strength: float, down: bool) -> None:
    """A round-ended key with a mark and its words: on the page, and over the whole screen (story_wide.py)."""
    q.setOpacity(1. if down else strength)
    back = QtGui.QColor(BRICK if mark == "play" else "#12302B")
    back.setAlpha(255 if down else 238 if mark == "play" else 205)
    body = QtCore.QRectF(where).adjusted(1, 1, -1, -1)
    q.setPen(QtGui.QPen(QtGui.QColor(255, 255, 255, 150), max(1, px(2))))
    q.setBrush(back)
    q.drawRoundedRect(body, body.height() / 2, body.height() / 2)
    c, r, white = QtCore.QPointF(where.x() + px(46), body.center().y()), px(16), QtGui.QColor("#FFFFFF")
    if mark == "close":
        q.setPen(QtGui.QPen(white, px(6), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        for way in (-1, 1):
            q.drawLine(QtCore.QPointF(c.x() - r * .7, c.y() - way * r * .7), QtCore.QPointF(c.x() + r * .7, c.y() + way * r * .7))
    q.setPen(Qt.PenStyle.NoPen)
    q.setBrush(white)
    if mark == "pause":
        for x in (-r * .8, r * .2):
            q.drawRoundedRect(QtCore.QRectF(c.x() + x, c.y() - r, r * .6, 2 * r), px(2), px(2))
    elif mark == "play":
        q.drawPolygon(QtGui.QPolygonF([QtCore.QPointF(c.x() - r * .7, c.y() - r), QtCore.QPointF(c.x() + r, c.y()),
                                       QtCore.QPointF(c.x() - r * .7, c.y() + r)]))
    q.setFont(lettering(widget, px, words))
    q.setPen(white)
    q.drawText(QtCore.QRectF(where.x() + px(78), where.y(), where.width() - px(100), where.height()),
               int(Qt.AlignmentFlag.AlignCenter), words)
    q.setOpacity(1.)


class Button(QtWidgets.QWidget):
    """Lying over the foot of the picture: Story mode, then Pause, then Carry on."""

    def __init__(self, story):
        super().__init__(story.screen)
        self.story = story
        self.setObjectName("storyButton")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.words, self.mark, self.strength, self.down = "", "play", 1., False
        self.hide()

    def says(self, words: str, mark: str) -> None:
        if (words, mark) != (self.words, self.mark):
            self.words, self.mark = words, mark
            self.setAccessibleName(words)
            self.update()

    def place(self) -> None:
        """In the bottom right corner of the picture, inside its frame."""
        px, film = self.story.win.px, self.story.screen.film_panel
        wide, high = key_size(self, px, self.story.names)
        left, top, scale = film.placement()
        corner = film.mapTo(self.story.screen, QtCore.QPoint(round(left + film.canvas[0] * scale), round(top + film.canvas[1] * scale)))
        here = QtCore.QRect(corner.x() - wide - px(28), corner.y() - high - px(26), wide, high)
        # On a small picture to be touched it would lie on the last name, so it goes under the picture instead.
        spot = film.mapTo(self.story.screen, QtCore.QPoint(0, 0))
        if any(here.intersects(QtCore.QRectF(spot.x() + left + x * scale, spot.y() + top + y * scale, a * scale, b * scale).toAlignedRect())
               for x, y, a, b in film.taps):
            here.moveTop(min(corner.y() + px(24), self.story.screen.height() - high))
        self.setGeometry(here)

    def fade_to(self, strength: float) -> None:
        if abs(strength - self.strength) > .01:
            self.strength = strength
            self.update()

    def paintEvent(self, _event) -> None:
        q = QtGui.QPainter(self)
        q.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        draw_key(q, self, self.story.win.px, self.rect(), self.words, self.mark, self.strength, self.down)
        q.end()

    def mousePressEvent(self, event) -> None:
        self.down = True
        self.update()
        event.accept()

    def mouseReleaseEvent(self, event) -> None:
        self.down = False
        self.update()
        event.accept()
        if self.rect().contains(event.position().toPoint()):
            self.story.press()


class Story(QtCore.QObject):
    """What tells the topic that is open on [screen], a TopicScreen."""

    def __init__(self, screen):
        super().__init__(screen)
        self.screen, self.win = screen, screen.win
        self.data: dict | None = None
        self.names: list[str] = []
        self.telling = False
        self.finished = False           # told to the end, so the button begins it again from page one
        self.silent = False
        self.from_, self.began, self.held_at = 0., 0., None     # the silent clock
        self.last = 0.                  # where the voice was when it was last asked
        self.shown = (-1, -1, -1)           # the words lit, in the heading and under it
        self.dressed = False            # whether the labels hold lettering with colours in it
        self.woken = 0.
        self.drift = Drift()
        self.wide: Wide | None = None   # over the whole screen while a story is told (story_wide.py)
        self.beginning = False
        self.button = Button(self)
        self.timer = QtCore.QTimer(self)
        self.timer.setInterval(TICK)
        self.timer.timeout.connect(self.tick)

    # ---- what the topic screen says to it ----

    def look(self) -> None:
        """A page has just been shown: is there a story for it, and is there room for the button?"""
        screen = self.screen
        self.data = None
        if screen.data and not screen.data.get("layout"):
            self.data = load(self.win.assets, screen.topic, screen.lang(), len(screen.pages))
        there = self.data is not None and not screen.film_panel.isHidden()
        if there:
            self.names = [self.data["start"], self.data["pause"], self.data["go_on"]]
            self.say_what_it_does()
            self.button.show()
            self.place()
            QtCore.QTimer.singleShot(0, self.place)
        else:
            self.stop()
            self.button.hide()

    @property
    def menu(self) -> bool:
        """Whether the page showing is the picture to be touched that a topic can open with (3.62): it is shown
        whole, with its names on it, and does not move."""
        return bool(self.screen.data and self.screen.data.get("menu") and self.screen.at == 0)

    def place(self) -> None:
        if not self.button.isHidden():
            self.button.place()
            self.button.raise_()

    def turned(self) -> None:
        """Somebody pressed < or >. A story that is being told goes on from that page."""
        self.finished = False
        if self.telling:
            self.tell_from(self.screen.at)

    def stop(self) -> None:
        """No more, now. Leaving the page, the call to prayer and Home all come here."""
        if self.beginning:              # a story quietening everything else before it speaks
            return
        if self.wide is not None:
            self.wide.vanish()
        if not self.telling:
            return
        self.telling = False
        self.win.recitation.stop()
        self.rest()

    def close(self) -> None:
        """Close, on the whole-screen picture: no more, and back to the page it had reached."""
        wide, self.wide = self.wide, None       # so that stop() does not take it away at once
        self.stop()
        self.wide = wide
        if wide is not None:
            wide.go_back()

    # ---- telling ----

    def press(self) -> None:
        self.win.stir()
        if not self.telling:
            at = 0 if self.finished else self.screen.at
            self.finished = False
            if at != self.screen.at:
                self.go_to(at)
            return self.tell_from(at)
        self.carry_on() if self.held else self.hold()
        self.wake()
        self.say_what_it_does()

    @property
    def held(self) -> bool:
        return self.telling and (self.held_at is not None if self.silent else self.win.recitation.held)

    def hold(self) -> None:
        if self.silent:
            self.held_at = time.monotonic()
        else:
            self.win.recitation.hold()

    def carry_on(self) -> None:
        if self.silent:
            self.began += time.monotonic() - self.held_at
            self.held_at = None
        else:
            self.win.recitation.carry_on()

    def tell_from(self, page: int) -> None:
        if self.data is None:
            return
        self.telling, self.beginning = False, True      # so that quieting the others does not come back here
        self.win.quieten()
        self.beginning = False
        radio = getattr(self.win, "radio_screen", None)
        if radio is not None and radio.saying:
            radio.stop()
        self.telling = True
        self.start_at(self.data["pages"][page]["from"])
        self.shown = (-1, -1, -1)
        self.light()
        self.wake()
        self.say_what_it_does()
        self.screen.film_panel.drift = self.drift
        if self.screen.aside:           # the words are on the 7", so the picture can have this screen to itself
            self.wide = self.wide or Wide(self)
            self.wide.grow()
        self.timer.start()

    def start_at(self, when: float) -> None:
        self.last, self.held_at = when, None
        loud = self.win.settings.recitation and self.win.recitation.available
        self.silent = not (loud and self.win.recitation.play(self.data["file"], audio.Span(when, self.data["pages"][-1]["to"])))
        self.from_, self.began = when, time.monotonic()

    def where(self) -> float | None:
        if not self.silent:
            return self.win.recitation.position()
        return self.from_ + (time.monotonic() if self.held_at is None else self.held_at) - self.began

    def heard(self) -> float:
        """What is coming out of the speaker, which is a little behind where the player says it is: the
        pictures and the words go by this. Never earlier than where it was begun, or a story begun at
        page five would open on the end of page four."""
        return self.last if self.silent else max(self.from_, heard(self.last))

    def tick(self) -> None:
        self.ease()
        if not self.telling:
            return
        now, end = self.where(), self.data["pages"][-1]["to"]
        if now is None:
            if self.last >= end - 1.5:
                now = end
            elif not self.win.settings.recitation:
                return self.start_at(self.heard())      # the sound was turned off: go on without it, from what was heard last
            else:
                return self.stop()                      # something else has stopped the voice
        self.last = now
        if now >= end:
            return self.the_end()
        now = self.heard()
        self.say_what_it_does()
        page = next(i for i, p in enumerate(self.data["pages"]) if now < p["to"])
        if page != self.screen.at:
            self.go_to(page)
            if self.silent and self.win.settings.recitation:
                self.start_at(self.last)                      # and with it again, once it is turned up
        p = self.data["pages"][page]
        self.drift.along = min(1., (now - p["from"]) / (p["to"] - p["from"]))
        self.light()
        if "follow" in p:          # in Saver too: which one is being named is the lesson, not decoration
            self.screen.film_panel.turn_to(at_frame(p["follow"], now))

    def along(self) -> float:
        """How far through this page, 0 to 1, as of this moment and not of the last tick: the glide over the
        whole screen moves twice between ticks. "there" is a page's own moment to have got across by, when the last
        thing to be named stands at the far side and there is more to read after it."""
        now = self.where() if self.telling else None
        if now is not None:
            p = self.data["pages"][self.screen.at]
            now = now if self.silent else max(self.from_, heard(now))
            self.drift.along = min(1., max(0., (now - p["from"]) / (p.get("there", p["to"]) - p["from"])))
        return self.drift.along

    def the_end(self) -> None:
        self.telling = False
        self.win.recitation.stop()
        self.finished = True
        self.rest()
        # The game that goes with the topic, as if they had read it: once the picture is back in its frame.
        self.wide.go_back(self.screen.arrived) if self.wide is not None else self.screen.arrived()

    def go_to(self, page: int) -> None:
        """That page, the picture melting from one to the other."""
        film = self.screen.film_panel
        self.drift.before = (self.wide.as_it_is() if self.wide is not None else None) or film.as_it_is()
        self.drift.melting = time.monotonic()
        self.screen.at = page
        self.drift.way, self.drift.along = page % 4, 0.
        self.shown = (-1, -1, -1)
        self.screen.show_page()
        if self.wide is not None:       # over the whole screen it sets off from the picture's edge at once
            self.drift.share = 0. if self.menu else 1.

    def rest(self) -> None:
        """The button, the picture and the words as they are when nobody is telling anything."""
        self.shown = (0, 0, 0)
        self.paint_the_words(0, 0)
        self.wake()
        self.say_what_it_does()
        self.screen.film_panel.start()  # one that was turned by the voice goes on by itself
        if not self.timer.isActive():
            self.timer.start()          # until the picture has come to rest: see ease()

    # ---- what is seen ----

    def ease(self) -> None:
        """The movement begins and ends gently, and the button steps back while the story is told."""
        step = TICK / 1000 / SETTLE
        moving = self.telling and not saver.still and not self.menu
        was, self.drift.share = self.drift.share, min(1., self.drift.share + step) if moving else max(0., self.drift.share - step)
        film = self.screen.film_panel
        if self.drift.melts or was != self.drift.share:
            film.update()               # otherwise the film's own frames are often enough
        back = self.telling and not self.held and time.monotonic() - self.woken > QUIET_AFTER
        self.button.fade_to(max(.45, self.button.strength - .05) if back else 1.)
        if not self.telling and not self.drift.share and not self.drift.melts:
            film.drift = None
            self.drift.before = None
            film.update()
            self.timer.stop()

    def wake(self) -> None:
        self.woken = time.monotonic()
        self.button.fade_to(1.)

    def say_what_it_does(self) -> None:
        if self.data is not None:
            which = 0 if not self.telling else 2 if self.held else 1
            self.button.says(self.names[which], "pause" if which == 1 else "play")

    def light(self) -> None:
        """Every word that has been said by now."""
        p, now = self.data["pages"][self.screen.at], self.heard()
        count = tuple(sum(1 for start, _ in p.get(part, ()) if start <= now) for part in ("head", "body", "arabic"))
        if count != self.shown:
            self.shown = count
            self.paint_the_words(*count)

    def labels(self) -> list[tuple]:
        """(heading, words, Arabic) wherever they are: on the 7", or beside the picture on a mat without one."""
        screen = self.screen
        at = screen.companion if screen.aside and screen.companion is not None else screen
        return [(at.head, at.words, at.arabic)]

    def paint_the_words(self, head: int, body: int, arabic: int = 0) -> None:
        if self.screen.current is None:
            return
        colour = theme.palette().highlight
        first, self.dressed = not self.dressed, True
        for top, under, recitation in self.labels():
            top.setText(lit(self.screen.current[0], head, colour))
            under.setText(lit(self.screen.current[3], body, colour))
            # A page with a recitation in it (the shahada, 3.66): its Arabic turns red as it is said.
            recitation.set_progress((0, arabic - 1) if arabic else None)
        if first:
            self.refit()

    def dress(self, words: str) -> str:
        """What a page's words are set as when it is shown: ready for lighting if it is being told, so
        that the 7" measures them once and not twice."""
        self.dressed = self.telling
        return lit(words, 0, theme.palette().highlight) if self.telling else words

    def refit(self) -> None:
        """Lettering with colours in it is laid out by another road, so it is measured again when it begins."""
        if self.screen.aside and self.screen.companion is not None:
            self.screen.companion.fit()
