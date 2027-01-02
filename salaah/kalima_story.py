"""The six kalima on two screens, and told aloud one after another.

Harry, 1 January 2027: "this doesnt use the side screen at all ... maybe arabic stays on the main screen and the english stays on
the side screen? or important information / fact on that particular kalima ... storyboard mode, where it goes full screen & they
all play one after another?"

ON THE PAGE (passages.PassageReader, where there is a 7" screen) the Arabic has the frame to itself. What it means, how it is said
and one thing to know about it are on the 7": KalimaWords. A mat with one screen keeps the page it had.

STORY MODE begins on the picture of the six (from the first) or on a kalima's page (from that one). The frame grows over the whole big
screen, each word turns red as it is heard and stays red, and the next kalima follows after a breath. IT RUNS ON A CLOCK OF ITS OWN, as
the 99 names do: between two kalima there is no voice to ask, and with the sound off it goes on in silence.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

from . import parchment, saver, theme
from .qt import QtCore, QtGui, QtWidgets, Qt
from .render import Fonts, TextBox
from .story import LATE, TICK, Button, Story, key_size
from .story_wide import GROW, SHOWN, STEP, Wide, soft
from .topics import SideWords

LEAD, NEXT_LEAD = 1.4, 1.2      # seconds before the first word: while the frame grows, and while one page becomes the next
BREATH = 2.2                    # seconds after the last word of one
MELT = .9                       # seconds for one page to become the next
CAP, FLOOR = 190, 40            # the Arabic's size over the whole screen, at 1080 high: as large as it fits between these

#: Each kalima's own colour, by day and at night, as its frame has always had it.
COLOURS = ("#266864", "#986C28", "#5C7442", "#A4563E", "#46648C", "#7B5C86")
NIGHT_COLOURS = ("#3CA59F", "#C38A33", "#81A35C", "#CA6A4C", "#577CAD", "#876593")


def colour(number: int) -> str:
    return (NIGHT_COLOURS if theme.is_night() else COLOURS)[(number - 1) % 6]


def draw_frame(q: QtGui.QPainter, where: QtCore.QRectF, number: int, k: float, paper: str) -> None:
    """The cream card with its coloured edge and its number, at any size. [k]: screen dots to a dot of the 1280-wide picture."""
    q.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
    line = 5 * k
    q.setPen(QtGui.QPen(QtGui.QColor(colour(number)), line))
    q.setBrush(QtGui.QColor(paper))
    q.drawRoundedRect(where.adjusted(line, line, -line, -line), 30 * k, 30 * k)
    font = QtGui.QFont(Fonts.english_family)
    font.setPixelSize(max(1, round(46 * k)))
    font.setBold(True)
    q.setFont(font)
    q.drawText(QtCore.QRectF(where.x() + 36 * k, where.y() + 20 * k, 90 * k, 64 * k), int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter), str(number))


def about(assets: Path, lang: str) -> str:
    """What the 7" says beside the picture of the six."""
    try:
        said = json.loads((Path(assets) / "content" / "duas" / "kalima.json").read_text(encoding="utf-8")).get("set", {})
        return said.get(lang) or said.get("en", "")
    except (OSError, ValueError, AttributeError):
        return ""


class KalimaWords(SideWords):
    """What goes with the Arabic, on the 7": the name, how it is said, what it means, and one thing to know."""
    REF_PX = 34                 # what there is to know: smaller than what it means, or it would be the larger of the two

    def show_page(self, head: str, arabic: str, how: str, body: str, ref: str, rtl: bool) -> None:
        self.ref_look = " font-style:normal;" if rtl else ""        # Urdu is not slanted to set it apart
        super().show_page(head, arabic, how, body, ref, rtl)


class MenuWords:
    """The 7" beside the picture of the six, lent and given back as a topic's page does it."""

    def __init__(self, window):
        self.win, self.words = window, None

    def lend(self, head: str, how: str, body: str, ref: str, rtl: bool) -> bool:
        side = getattr(self.win, "side", None)
        if side is None or not body:
            return False
        if self.words is None:
            self.words = KalimaWords(self.win)
        self.words.show_page(head, "", how, body, ref, rtl)
        side.show_topic(self.words)
        return True

    def give_back(self) -> None:
        side = getattr(self.win, "side", None)
        try:
            if side is not None and self.words is not None and side.stack.currentWidget() is self.words:
                side.show_idle()
        except RuntimeError:            # the window is closing and the small screen has gone already
            pass


class Key(Button):
    """Story mode, in the bottom corner of the frame, or of the picture of the six."""

    def __init__(self, story, home=None):
        super().__init__(story)
        self.home = home                # the picture of the six, or None for the page
        if home is not None:
            self.setParent(home)

    def place(self) -> None:
        px = self.story.win.px
        wide, high = key_size(self, px, self.story.names)
        if self.home is None:
            box = self.story.screen.frame.geometry()
            self.setGeometry(QtCore.QRect(box.right() - wide - px(34), box.bottom() - high - px(30), wide, high))
            return
        film = self.home.film
        left, top, scale = film.placement()
        spot = film.mapTo(self.home, QtCore.QPoint(0, 0))
        foot = spot.y() + top + film.canvas[1] * scale
        # Under the picture where there is room, and never on a name.
        self.setGeometry(QtCore.QRect(round(spot.x() + left + film.canvas[0] * scale - wide - px(28)),
                                      round(min(foot + px(10), self.home.height() - high - px(6))), wide, high))

    def mouseReleaseEvent(self, event) -> None:
        if self.home is None:
            return super().mouseReleaseEvent(event)
        self.down = False
        self.update()
        event.accept()
        if self.rect().contains(event.position().toPoint()):
            self.story.from_the_first()


class KalimaStory(Story):
    """What tells the six. [screen] is the kalima's PassageReader."""
    own_clock = True            # the ring holds the story itself: see ui.on_button

    def __init__(self, screen):
        super().__init__(screen)
        self.button.deleteLater()
        self.button = Key(self)
        self.data = {}              # there is always something to tell: see ready
        self.speaking = -1          # the kalima the player was last told to say
        self.lead = LEAD

    def look(self) -> None:
        """A kalima's page has just been shown."""
        self.names = self.words()
        if self.names and self.screen.aside and self.ready:
            self.say_what_it_does()
            self.button.show()
            self.place()
            QtCore.QTimer.singleShot(0, self.place)
        else:
            self.stop()
            self.button.hide()

    def words(self) -> list[str]:
        """Story mode, Pause and Carry on, in the mat's language: the 99 names have them."""
        try:
            data = json.loads((self.win.assets / "content" / "topics" / "names" / "story.json").read_text(encoding="utf-8"))
            lang = self.win.settings.lang or "en"
            return [data[part].get(lang) or data[part]["en"] for part in ("start", "pause", "go_on")]
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            return []

    @property
    def items(self) -> list:
        return self.screen.passages.items

    @property
    def ready(self) -> bool:
        return bool(self.items) and all(i.times and i.audio and (self.win.assets / "audio" / i.audio).is_file() for i in self.items)

    # ---- telling ----

    def press(self) -> None:
        if self.telling:
            return super().press()
        self.win.stir()
        self.tell_from(0 if self.finished else self.screen.at)

    def from_the_first(self) -> None:
        """The key under the picture of the six."""
        self.win.chose_a_kalima(1)
        if self.screen.isVisible():
            self.finished = True
            self.press()

    @property
    def held(self) -> bool:
        return self.telling and self.held_at is not None

    def hold(self) -> None:
        self.held_at = time.monotonic()
        self.win.recitation.hold()

    def carry_on(self) -> None:
        self.began += time.monotonic() - self.held_at
        self.held_at = None
        if self.win.recitation.held:
            self.win.recitation.carry_on()

    def turned(self) -> None:
        """< or >, or another kalima chosen, while it is being told."""
        self.finished = False
        if self.telling and not self.beginning:
            self.begin_page(NEXT_LEAD)

    def tell_from(self, page: int) -> None:
        self.beginning = True
        self.win.quieten()
        radio = getattr(self.win, "radio_screen", None)
        if radio is not None and radio.saying:
            radio.stop()
        self.telling, self.finished, self.held_at = True, False, None
        if self.screen.at != page:
            self.screen.at = page
            self.screen.reload()
        self.beginning = False
        if self.wide is not None:
            self.wide.vanish()
        self.begin_page(LEAD)
        self.wide = Aloud(self)
        self.wide.grow()
        self.wake()
        self.say_what_it_does()
        self.timer.start()

    def begin_page(self, lead: float) -> None:
        self.win.recitation.stop()
        self.lead, self.speaking, self.began, self.held_at = lead, -1, time.monotonic(), None
        self.shown = (-1, -1)

    def where(self) -> float:
        """Seconds since this kalima's turn began."""
        return (time.monotonic() if self.held_at is None else self.held_at) - self.began

    def tick(self) -> None:
        if not self.telling:
            return self.timer.stop()
        if self.held:
            return
        item, now = self.items[self.screen.at], self.where()
        if now >= self.lead and self.speaking != self.screen.at:
            self.speaking = self.screen.at
            if self.win.settings.recitation and self.win.recitation.available:
                from .audio import Span
                self.win.recitation.play(self.win.assets / "audio" / item.audio, Span(0., item.times[-1][1] / 1000 + 1.))
        heard = (now - self.lead - LATE) * 1000
        self.shown = (self.screen.at, sum(1 for start, _ in item.times if start <= heard))
        if now >= self.lead + LATE + item.times[-1][1] / 1000 + BREATH:
            if self.screen.at + 1 >= len(self.items):
                return self.the_end()
            self.screen.at += 1
            self.beginning = True
            self.screen.reload()
            self.beginning = False
            self.begin_page(NEXT_LEAD)

    def the_end(self) -> None:
        wide, self.wide = self.wide, None
        self.stop()
        self.finished, self.wide = True, wide
        if wide is not None:
            wide.go_back()

    def rest(self) -> None:
        self.timer.stop()
        self.held_at, self.shown, self.speaking = None, (-1, -1), -1
        self.say_what_it_does()

    def ease(self) -> None:
        pass


class Aloud(Wide):
    """The kalima being said, over the whole screen. Drawn by the processor: nothing moves but a word turning red."""

    def __init__(self, story):
        super().__init__(story)
        self.arabic = TextBox(Fonts.arabic(story.win.settings.arabic_font), FLOOR, CAP, rtl=True, by_word=True)
        self.arabic.setParent(self)
        self.arabic.hide()
        self.arabic.scale = story.win.s
        self.arabic.centred = True
        self.card, self.made = QtGui.QPixmap(), None        # this kalima's card, with nothing said
        self.face, self.drawn_of = QtGui.QPixmap(), None    # the same with what has been said in red
        self.before: QtGui.QPixmap | None = None            # the last card, while it melts into this one
        self.melting = 0.

    # ---- the card ----

    def room(self) -> QtCore.QRect:
        """Where the Arabic goes: clear of the edge, and of the number."""
        return QtCore.QRect(round(self.width() * .075), round(self.height() * .1), round(self.width() * .85), round(self.height() * .8))

    def in_lines(self) -> list[list[str]]:
        """The kalima's words as one piece, or as the lines its file asks for: the first must not break after "Muhammadun"."""
        item = self.story.items[self.story.screen.at]
        words, lines = item.arabic.split(), []
        for many in item.lines if sum(item.lines) == len(words) else (len(words),):
            lines.append(words[:many])
            words = words[many:]
        return lines

    def reached(self, said: int) -> tuple[int, int] | None:
        """The line and the word in it that the [said]th word is."""
        for n, line in enumerate(self.in_lines()):
            if 0 < said <= len(line):
                return n, said - 1
            said -= len(line)
        return None

    def fresh(self) -> None:
        from .passages import frame_colours
        at, said = self.story.screen.at, max(0, self.story.shown[1])
        key = (at, self.width(), self.height(), theme.mode())
        if key != self.made:
            if not self.face.isNull() and self.made is not None and self.made[0] != at and not saver.still:
                self.before, self.melting = QtGui.QPixmap(self.face), time.monotonic()
            self.made, self.drawn_of = key, None
            paper, ink, _, red = frame_colours()
            self.arabic.ink_color, self.arabic.highlight_color = ink, red
            self.arabic.resize(self.room().size())
            self.arabic.set_lines([" ".join(line) for line in self.in_lines()])
            self.card = QtGui.QPixmap(self.page())
            q = QtGui.QPainter(self.card)
            edge = self.story.win.px(18)
            draw_frame(q, QtCore.QRectF(self.rect()).adjusted(edge, edge, -edge, -edge), at + 1, self.width() / 1280, paper)
            q.end()
        if said != self.drawn_of:
            self.drawn_of = said
            self.arabic.set_progress(self.reached(said))
            self.face = QtGui.QPixmap(self.card)
            q = QtGui.QPainter(self.face)
            self.arabic.render(q, self.room().topLeft(), QtGui.QRegion(), QtWidgets.QWidget.RenderFlag.DrawChildren)
            q.end()

    def small(self) -> QtCore.QRectF:
        """The frame on the page."""
        frame = self.story.screen.frame
        return QtCore.QRectF(QtCore.QPointF(frame.mapTo(self.story.win, QtCore.QPoint(0, 0))), QtCore.QSizeF(frame.size()))

    @property
    def melts(self) -> bool:
        return self.before is not None and time.monotonic() - self.melting < MELT

    # ---- coming and going ----

    def grow(self) -> None:
        self.wake()
        story = self.story
        story.button.hide()
        self.under = story.win.grab()
        story.button.show()
        self.setGeometry(story.win.rect())
        self.fresh()
        self.open, self.going, self.at = 0., 1, time.monotonic()
        self.show()
        self.raise_()
        self.timer.start()

    def vanish(self) -> None:
        self.timer.stop()
        self.hide()
        self.under, self.open, self.going = None, 0., 0
        if self.story.wide is self:
            self.story.wide = None
        self.deleteLater()

    def step(self) -> None:
        now = time.monotonic()
        gone, self.at = now - self.at, now
        if self.geometry() != self.story.win.rect():
            self.setGeometry(self.story.win.rect())
        if self.going:
            self.open = min(1., max(0., self.open + self.going * min(gone, .1) / GROW))
            if self.going > 0 and self.open >= 1.:
                self.going, self.under = 0, None
            elif self.going < 0 and self.open <= 0.:
                return self.vanish()
        if self.story.telling:
            self.fresh()
        if self.before is not None and not self.melts:
            self.before, self.drawn = None, None
        if self.story.held or now - self.woken < SHOWN:
            self.strength = 1.
        elif self.strength:
            self.strength = max(0., self.strength - gone / .6)
        wanted = STEP if self.going or self.before is not None or self.strength not in (0., 1.) else TICK
        if wanted != self.timer.interval():
            self.timer.setInterval(wanted)
        if self.drawn != self.what() or self.before is not None:
            self.update()

    def what(self) -> tuple:
        return self.made, self.drawn_of, self.open, round(self.strength, 2), self.down, self.story.held

    def paintEvent(self, _event) -> None:
        q = QtGui.QPainter(self)
        q.setRenderHint(QtGui.QPainter.RenderHint.SmoothPixmapTransform)
        self.drawn, o = self.what(), soft(self.open)
        if self.under is not None:
            q.drawPixmap(0, 0, self.under)
            small, full = self.small(), QtCore.QRectF(self.rect())
            here = QtCore.QRectF(*(a + (b - a) * o for a, b in zip(small.getRect(), full.getRect())))
            q.setOpacity(min(1., o * 2.5))
            q.drawPixmap(here, self.face, QtCore.QRectF(self.face.rect()))
            q.setOpacity(1.)
        else:
            q.drawPixmap(0, 0, self.face)
            if self.melts:
                q.setOpacity(1 - soft((time.monotonic() - self.melting) / MELT))
                q.drawPixmap(0, 0, self.before)
                q.setOpacity(1.)
        if self.open >= 1.:
            self.keys(q)
        q.end()
