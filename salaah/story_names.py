"""Story mode for the 99 names: the saying they begin with, and then every name, read aloud down the long picture.

Harry, 1 January 2027: "i want this to play at the beginning ... this will play before the names start. can you get the text
to change red as it scrolls? for this one lose the top banner and titles but no zoom but keep autoscroll. this only happens
when storyboard is activated."

THE LONG PICTURE HAS THE WHOLE SCREEN, at the size it always has: the banner and the title go under it as it rises, and it
moves down by itself to keep the name that is being said near the middle. What has been said is red and stays red, which is
how the words of every other story are lit; the gold frame is round the one being said, and its card is on the 7".

THE NAMES ARE ONE RECORDING, PLAYED STRAIGHT THROUGH, a second between each and the next. Until 2 January 2027 each was played by
itself, every five seconds, and the mat's loudspeakers, which fall quiet with the sound, woke too late for the first of it:
Al-Malik was heard as "l-Malik". Harry: "the gap between names is too long, shorten it to 1 second gap".

IT GOES BY A CLOCK OF ITS OWN and not by the player, so that with the sound off it runs all the same. said.json says when each
name has its turn.

Which dots are lettering is in ink.png, made by tools/story/names_ink.py; where each word of the saying stands, and when it is
said, is in story.json. A language without a recording of the saying begins with the names.
"""
from __future__ import annotations

import json
import time
from bisect import bisect_right
from pathlib import Path

from . import audio, saver, theme
from .qt import QtCore, QtGui, Qt
from .story import BRICK, LATE, TICK, Button, Story
from .story_wide import SHOWN, STEP, Wide, soft

NAMES = 99
LEAD = 1.2              # seconds before the first word, while the picture grows
BREATH = .6             # seconds after the saying, and then the quiet the recording of the names begins with
SOUNDS = .35 + LATE     # seconds from a name's turn to its turning red: its card opens a little before it, and the player is late
STAY = 2.5              # seconds the last name is left up
GROW = .8               # seconds for the picture to take the screen, and to give it back
GLIDE = 1.4             # seconds to move to the next row


def load(assets: Path) -> dict | None:
    folder = Path(assets) / "content" / "topics" / "names"
    try:
        data = json.loads((folder / "story.json").read_text(encoding="utf-8"))
        data["folder"] = folder
        return data if data["start"]["en"] and (folder / "ink.png").is_file() else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


class NamesStory(Story):
    """The Story that TopicScreen has while the 99 names are open."""
    own_clock = True        # the ring's middle button holds the story itself, sound or no sound

    def __init__(self, screen):
        super().__init__(screen)
        self.button.deleteLater()
        self.button = Corner(self)
        self.opening: dict | None = None
        self.resume = 0             # the name it was closed at, to go on from
        self.said = (0, 0)          # words of the saying, and names, that are red
        self.showing = 0            # the name whose turn it is
        self.speaking = ""          # what the player was last told to say
        self.cue = 0.               # where in the recording of the names it begins

    # ---- what the topic screen says to it ----

    def look(self) -> None:
        """The long picture has been put up."""
        if self.telling:
            return
        self.resume = 0
        self.data = load(self.win.assets)
        if self.data is None or self.screen.scroller.source.isNull():
            self.button.hide()
            return
        lang = self.screen.lang()
        self.names = [self.data[part].get(lang) or self.data[part]["en"] for part in ("start", "pause", "go_on")]
        opening = self.data.get("opening", {}).get(lang)
        from .topics import names_said          # that module has this one in it
        self.file, self.places, self.turns = names_said(self.win.assets) or (None, [], [n * 2. for n in range(NAMES)])
        self.opening = opening if opening and (self.data["folder"] / opening["audio"]).is_file() else None
        self.say_what_it_does()
        self.button.show()
        self.place()
        QtCore.QTimer.singleShot(0, self.place)

    def turned(self) -> None:
        pass                        # the arrows are under the picture while it is told

    # ---- telling ----

    @property
    def first(self) -> float:
        """When name 1 has its turn."""
        return LEAD + (self.opening["to"] + BREATH if self.opening else 0.)

    def press(self) -> None:
        if self.telling:
            return super().press()
        self.win.stir()
        self.tell_from(self.resume)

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

    def tell_from(self, name: int) -> None:
        """From the saying (0), or from a name."""
        if self.data is None:
            return
        self.screen.stop_the_tour()
        self.beginning = True
        self.win.quieten()
        self.beginning = False
        radio = getattr(self.win, "radio_screen", None)
        if radio is not None and radio.saying:
            radio.stop()
        self.telling, self.held_at, self.speaking = True, None, ""
        self.said, self.showing = (len(self.opening["words"]) if name and self.opening else 0, max(0, name - 1)), 0
        if not name:
            self.screen.show_the_title()
        if self.screen.covered:         # a mat with one screen, and a name's card over the picture
            self.screen.leave_the_tile()
        if self.screen.scroller.lit:
            self.screen.scroller.light(0)
        self.wake()
        self.say_what_it_does()
        if self.wide is not None:
            self.wide.vanish()
        self.wide = Reading(self)
        self.wide.grow()
        place = self.places[name - 1] if name and self.places else None
        self.cue = place[0] if place else self.turns[name - 1] if name else 0.
        self.began = time.monotonic() - (self.first + self.cue - LEAD if name else 0.)     # not before the page is drawn
        self.timer.start()

    def where(self) -> float:
        return (time.monotonic() if self.held_at is None else self.held_at) - self.began

    def tick(self) -> None:
        if not self.telling:
            return self.timer.stop()
        if self.held:
            return
        now, first = self.where(), self.first
        if now >= first + self.turns[-1] + SOUNDS + STAY:
            return self.the_end()
        words = len(self.opening["words"]) if self.opening else 0
        if self.opening and now < first:
            if now >= LEAD and not self.speaking:
                self.speaking = "opening"
                if self.aloud:
                    self.win.recitation.play(self.data["folder"] / self.opening["audio"], audio.Span(0., self.opening["to"]))
            words = sum(1 for word in self.opening["words"] if LEAD + word[4] + LATE <= now)
        at = now - first            # how far into the recording of the names
        if self.speaking != "names" and at >= self.cue:
            self.speaking = "names"
            self.say_the_names(at)
        name = bisect_right(self.turns, at)
        if name > self.showing:
            self.showing = self.screen.viewing = name
            self.screen.tell_a_tile(name)
            if not self.win.recitation.playing:     # the sound was off, or something else has had the player
                self.say_the_names(at)
        # It is red from when it is heard, and not from when its card opens.
        red = bisect_right(self.turns, at - SOUNDS)
        self.said = (max(words, self.said[0]), max(red, self.said[1]))

    def say_the_names(self, at: float) -> None:
        """All of them, from [at] in the recording."""
        if self.aloud:
            self.win.recitation.play(self.file, audio.Span(at, next(p[1] for p in reversed(self.places) if p)))

    @property
    def aloud(self) -> bool:
        return self.screen.names_aloud

    def the_end(self) -> None:
        wide, self.wide = self.wide, None
        self.stop()
        self.resume, self.wide = 0, wide
        if wide is not None:
            wide.go_back()

    def stop(self) -> None:
        if self.beginning:
            return
        if self.telling:
            self.resume = self.showing
        super().stop()

    def rest(self) -> None:
        """The page as it is when nobody is telling anything: the name it had reached is the one that is marked."""
        self.timer.stop()
        self.held_at = None
        self.say_what_it_does()
        if self.screen.isVisible() and self.showing:
            self.screen.scroller.light(self.showing)

    def ease(self) -> None:
        pass


class Corner(Button):
    """The button, over the long picture's bottom corner."""

    def place(self) -> None:
        from .story import key_size
        px, picture = self.story.win.px, self.story.screen.scroller
        wide, high = key_size(self, px, self.story.names)
        box = picture.geometry()
        self.setGeometry(QtCore.QRect(box.right() - wide - px(40), box.bottom() - high - px(36), wide, high))


class Reading(Wide):
    """The long picture over the whole screen."""

    def __init__(self, story):
        super().__init__(story)
        self.picture = QtGui.QPixmap()      # with everything that has been said in red
        self.made = None                    # what it was made from
        self.red = (0, 0)
        self.ink = QtGui.QImage(str(story.data["folder"] / "ink.png"))
        self.y = 0.                         # how far down the picture the top of the screen is
        self.leg = (0., 0., 0.)             # the glide it is on: from, to, and when it began

    # ---- the picture ----

    def colour(self) -> QtGui.QColor:
        return QtGui.QColor(theme.palette().highlight if theme.is_night() else BRICK)

    def fresh(self) -> None:
        """The long picture as the page has it now, and what has been said painted over it. Made again only when the
        page's picture is another one: the night look, or a window of another size."""
        scroller = self.story.screen.scroller
        key = (scroller.path, self.width(), self.colour().name())
        if key != self.made and not scroller.source.isNull():
            self.made, self.red = key, (0, 0)
            ready = scroller.label.pixmap()         # the page has made it this size already, when no name is marked on it
            self.picture = QtGui.QPixmap(ready) if not scroller.lit and ready.width() == self.width() \
                else scroller.source.scaledToWidth(self.width(), Qt.TransformationMode.SmoothTransformation)
        if self.red == self.story.said or self.picture.isNull():
            return
        words, names = self.story.said
        boxes = [w[:4] for w in self.story.opening["words"][self.red[0]:words]] if self.story.opening else []
        boxes += [scroller.tile_box(n) for n in range(self.red[1] + 1, names + 1)]
        k = self.picture.width() / scroller.source.width()
        q = QtGui.QPainter(self.picture)
        q.setRenderHint(QtGui.QPainter.RenderHint.SmoothPixmapTransform)
        for x, y, wide, high in boxes:
            letters = QtGui.QImage(wide, high, QtGui.QImage.Format.Format_RGB32)
            letters.fill(self.colour())
            letters.setAlphaChannel(self.ink.copy(x, y, wide, high))
            q.drawImage(QtCore.QRectF(x * k, y * k, wide * k, high * k), letters)
        q.end()
        self.red = self.story.said

    def goal(self) -> float:
        """Where the top of the screen wants to be: the name's row in the middle, and never past either end."""
        scroller, name = self.story.screen.scroller, self.story.showing
        box = scroller.tile_box(name) if name else None
        if box is None or self.picture.isNull():
            return 0.
        k = self.picture.width() / scroller.source.width()
        return min(max(0., (box[1] + box[3] / 2) * k - self.height() / 2), max(0., self.picture.height() - self.height()))

    def glide(self, now: float) -> None:
        goal = self.goal()
        if saver.still:
            self.y, self.leg = goal, (goal, goal, 0.)
        elif goal != self.leg[1]:
            self.leg = (self.y, goal, now)
        start, end, began = self.leg
        self.y = start + (end - start) * soft((now - began) / GLIDE)

    # ---- coming and going ----

    def band(self) -> QtCore.QRect:
        """Where the picture is on the page."""
        view = self.story.screen.scroller.viewport()
        return QtCore.QRect(view.mapTo(self.story.win, QtCore.QPoint(0, 0)), view.size())

    def grow(self) -> None:
        self.wake()
        story = self.story
        story.button.hide()
        self.under = story.win.grab()
        story.button.show()
        self.setGeometry(story.win.rect())
        self.y = float(story.screen.scroller.verticalScrollBar().value())
        self.fresh()
        self.leg = (self.y, self.goal(), time.monotonic())
        self.open, self.going, self.at = 0., 1, time.monotonic()
        self.show()
        self.raise_()
        self.timer.start()

    def go_back(self, then=None) -> None:
        if self.up and self.going >= 0:     # the page is where the reading was, when it comes back
            bar, top = self.story.screen.scroller.verticalScrollBar(), self.band().top()
            bar.setValue(round(self.y + top))
            self.leg = (self.y, float(bar.value()), 0.)
        super().go_back(then)

    def step(self) -> None:
        now = time.monotonic()
        gone, self.at = now - self.at, now
        if self.geometry() != self.story.win.rect():
            self.setGeometry(self.story.win.rect())
        if self.going:
            self.open = min(1., max(0., self.open + self.going * min(gone, .1) / GROW))
            if self.open >= 1.:
                self.going, self.under = 0, None
            elif self.going < 0 and self.open <= 0.:
                return self.vanish()
        if self.going < 0:
            self.y = self.leg[1] + (self.leg[0] - self.leg[1]) * soft(self.open)    # so that it stands still as the page closes round it
        else:
            self.fresh()
            self.glide(now)
        if self.story.held or now - self.woken < SHOWN:
            self.strength = 1.
        elif self.strength:
            self.strength = max(0., self.strength - gone / .6)
        moving = self.going or self.strength not in (0., 1.) or abs(self.y - self.leg[1]) > .01
        wanted = STEP if moving else TICK
        if wanted != self.timer.interval():
            self.timer.setInterval(wanted)
        if self.drawn != self.what():
            self.update()

    def what(self) -> tuple:
        return (self.made, self.red, round(self.y), self.open, self.story.showing, round(self.strength, 2), self.down, self.story.held)

    def paintEvent(self, _event) -> None:
        q = QtGui.QPainter(self)
        self.drawn, o = self.what(), soft(self.open)
        full, band = self.rect(), self.band()
        if self.under is not None:
            q.drawPixmap(0, 0, self.under)
            top, bottom = round(band.top() * (1 - o)), round(band.bottom() + 1 + (full.bottom() - band.bottom()) * o)
            full = QtCore.QRect(0, top, self.width(), bottom - top)
        y = min(round(self.y), max(0, self.picture.height() - full.height()))
        q.setClipRect(full)
        q.drawPixmap(0, full.top(), self.picture, 0, y, self.width(), full.height())
        box = self.story.screen.scroller.tile_box(self.story.showing) if self.story.showing else None
        if box is not None:
            k = self.picture.width() / self.story.screen.scroller.source.width()
            q.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
            q.setPen(QtGui.QPen(QtGui.QColor("#E0A526"), max(3., 9 * k)))
            q.setBrush(Qt.BrushStyle.NoBrush)
            q.drawRoundedRect(QtCore.QRectF(box[0] * k, box[1] * k - y + full.top(), box[2] * k, box[3] * k), 18 * k, 18 * k)
        q.setClipping(False)
        if self.open >= 1.:
            self.keys(q)
        q.end()
