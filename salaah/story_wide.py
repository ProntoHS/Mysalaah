"""Story mode over the whole of the big screen.

Harry, 31 December 2026: "when it is activated, the top banner & titles, everything disappears and just the
main animation is left ... zoomed in or cropped to achieve a full screen output. helps with the immersive
experience."

The films are much wider than the screen, so about a quarter of each is past its sides. IT IS NOT LOST: the view
glides from one side to the other while the page is told, and back the other way on the next, so all of it is
seen. The picture grows out of its frame when a story begins and goes back into it when it ends.

NOBODY MAY BE STUCK IN IT. A touch anywhere brings back Pause and Close. Whatever else stops a story -- Home, Back,
the call to prayer, sleep -- takes this away at once.

A PICTURE TO BE TOUCHED, which some topics open with, has names on it and cannot be cut off at the sides. It keeps its
size and its torn frame, and comes to the middle of the bare page: story.menu.

ONLY WHERE THE WORDS ARE ON THE 7". On a mat with one screen they are beside the picture, and stay there.

WHO DRAWS IT. The graphics chip (story_glass.py), for almost nothing. Where there is not one, or it will not come in time,
the processor does it here: each frame of the film is made as big as the screen ONCE, and the glide only copies the part
that is showing. It looks the same, and asks for half as many steps if the machine finds it hard.
"""
from __future__ import annotations

import math
import time

from . import parchment, theme
from .qt import QtCore, QtGui, QtWidgets, Qt
from .story_glass import Light

STEP, SLOW = 33, 66     # milliseconds between steps of the glide; SLOW on a machine that finds it hard
HARD = 20.              # milliseconds of drawing, on average, that count as hard
GROW = 1.0              # seconds to grow out of the frame, and to go back into it
SHOWN = 4.0             # seconds before Pause and Close fade
TOO_SLOW = 45.          # the same, for a chip that is not one: graphics worked out by the processor are slower still
WAIT = .6               # seconds to wait for the chip's window before doing without it
ALL = QtCore.QRectF(0, 0, 1, 1)


def soft(x: float) -> float:
    x = min(1., max(0., x))
    return x * x * (3 - 2 * x)


class Wide(QtWidgets.QWidget):
    direct = True           # False: never ask for the graphics chip
    missed = 0              # how many times running its window did not come

    def __init__(self, story):
        super().__init__(story.win)
        self.story = story
        self.setObjectName("storyWide")
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.under: QtGui.QPixmap | None = None     # the page as it was, while the picture grows or goes back
        self.big, self.key = QtGui.QPixmap(), None  # this frame of the film, as large as it is shown
        self.open = 0.                              # 0 in its frame, 1 over the whole screen
        self.going = 0                              # 1 growing, -1 going back
        self.then = None                            # what is done once it is back in its frame
        self.at = time.monotonic()
        self.woken, self.strength, self.down = 0., 1., ""
        self.effort, self.drawn = 0., None
        self.light: Light | None = None             # the chip, while it is the one that draws
        self.asked: float | None = None             # when its window was asked for, until it comes
        self.was = QtCore.QRectF()                  # where the last page's picture lay on the screen, its hidden sides too
        self.kept: dict[str, tuple] = {}            # what does not change from frame to frame: see keep()
        self.timer = QtCore.QTimer(self)
        self.timer.setInterval(STEP)
        self.timer.timeout.connect(self.step)
        self.hide()

    # ---- coming and going ----

    @property
    def up(self) -> bool:
        return not self.isHidden()

    def grow(self) -> None:
        """Out of the frame. A story that goes on from another page is here already."""
        self.then = None
        self.wake()
        if self.up and self.going >= 0:
            return
        if not self.up:
            self.open, self.key = 0., None
            self.story.button.hide()                # or its edge would show past the picture as that moves
            self.under = self.story.win.grab()
            self.story.button.show()
            self.setGeometry(self.story.win.rect())
            self.story.screen.film_panel.wide = self
            self.show()
            self.raise_()
            light = Light.get() if Wide.direct else None
            if light is not None and light.open(self):
                self.light, self.asked = light, time.monotonic()
        self.going, self.at = 1, time.monotonic()
        self.timer.start()
        self.update()

    def go_back(self, then=None) -> None:
        """Into the frame again, and [then]."""
        if not self.up:
            return then() if then else None
        self.then = then
        if self.going >= 0:
            self.hide()                             # the page as it is NOW: it has turned since
            self.under = self.story.win.grab()
            self.show()
            self.raise_()
        self.going, self.at = -1, time.monotonic()
        self.update()

    def vanish(self) -> None:
        """At once: the page is being left, or something matters more."""
        self.timer.stop()
        self.hide()
        if self.light is not None:
            self.light.close_soon()
            self.light = None
        self.under, self.big, self.key = None, QtGui.QPixmap(), None
        self.open, self.going = 0., 0
        self.story.screen.film_panel.wide = self.story.wide = None
        self.deleteLater()

    def step(self) -> None:
        now = time.monotonic()
        if self.asked is not None and not self.has_come(now):
            return
        gone, self.at = now - self.at, now
        if self.geometry() != self.story.win.rect():
            self.setGeometry(self.story.win.rect())
            self.key = self.drawn = None
            if self.light is not None:
                self.light.fit(self)
        if self.going:
            self.open = min(1., max(0., self.open + self.going * min(gone, .1) / GROW))
            if self.open >= 1.:
                self.going, self.under = 0, None
            elif self.going < 0 and self.open <= 0.:
                then, self.then = self.then, None
                self.vanish()
                self.story.screen.film_panel.update()
                return then() if then else None
            self.drawn = None
        held = self.story.held
        if held or now - self.woken < SHOWN:
            self.strength = 1.
        elif self.strength:
            self.strength = max(0., self.strength - gone / .6)
        wanted = SLOW if self.effort > HARD else STEP if self.effort < HARD / 2 else self.timer.interval()
        if wanted != self.timer.interval():
            self.timer.setInterval(wanted)
        if self.drawn != self.what() or self.story.drift.melts:
            self.show_it()

    def has_come(self, now: float) -> bool:
        """Whether there is an answer about the chip's window. Until there is, the page is seen as it was."""
        try:
            come = self.light.ready()
            if come:
                self.light.draw(self.layers(), self.width(), self.height())
        except Exception as why:                    # noqa: BLE001 - as in show_it
            self.do_without(why)
            come = True
        if not come and now - self.asked < WAIT:
            self.update()                           # under Wayland it joins the page only when the page is next drawn
            return False
        Wide.missed = 0 if come else Wide.missed + 1
        if not come:
            Wide.direct = Wide.missed < 3
            self.do_without()
        self.asked, self.at = None, now
        return True

    def do_without(self, why=None) -> None:
        """The chip will not have it: this widget, which is underneath, draws from here on."""
        light, self.light = self.light, None
        if why is not None:
            Light.give_up(why)
        elif light is not None:
            light.put_away()
        self.update()

    def show_it(self) -> None:
        if self.light is None:
            return self.update()
        try:
            if not self.light.ready():              # told it cannot be seen: it can again once the page is drawn
                self.drawn = None
                return self.update()
            self.drawn, began = self.what(), time.perf_counter()
            self.light.draw(self.layers(), self.width(), self.height())
            self.effort = .9 * self.effort + .1 * (time.perf_counter() - began) * 1000
            if self.effort > TOO_SLOW:
                Wide.direct = False
                self.effort = 0.
                self.do_without()
        except Exception as why:                    # noqa: BLE001 - an error in a timer would close the whole app
            self.do_without(why)

    def wake(self) -> None:
        self.woken, self.strength = time.monotonic(), 1.

    # ---- the picture ----

    def frame(self) -> QtGui.QPixmap:
        panel = self.story.screen.film_panel
        try:
            return panel.film.currentPixmap() if panel.film is not None else QtGui.QPixmap()
        except RuntimeError:                        # Qt has taken the film down on the way out
            return QtGui.QPixmap()

    def enlarge(self) -> bool:
        """This frame of the film, as large as covers the screen. Once for each frame."""
        frame = self.frame()
        if frame.isNull():
            return not self.big.isNull()
        if frame.cacheKey() != self.key:
            self.key = frame.cacheKey()
            if self.story.menu:
                self.big = self.whole(frame)
                return True
            k = max(self.width() / frame.width(), self.height() / frame.height())
            self.big = frame.scaled(max(self.width(), math.ceil(frame.width() * k)), max(self.height(), math.ceil(frame.height() * k)),
                                    Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
        return True

    def cover(self) -> tuple[float, float]:
        """How large the whole picture is when it covers the screen."""
        wide, high = self.story.screen.film_panel.canvas
        if self.story.menu:
            k = self.story.screen.film_panel.placement()[2]
            return wide * k, high * k
        frame = self.frame()
        if not frame.isNull():
            wide, high = frame.width(), frame.height()
        k = max(self.width() / wide, self.height() / high)
        return wide * k, high * k

    def spot(self) -> tuple[float, float]:
        """Which part of the enlarged picture is showing: its left and its top. Never past an edge."""
        k = soft(self.story.along())
        page = self.story.screen.at
        way = self.story.data["pages"][page].get("glide") if self.story.data else None
        across = .5 + ((k if way == "right" or way is None and page % 2 == 0 else 1 - k) - .5) * soft(self.story.drift.share)
        wide, high = self.cover()
        # smaller than the screen, it stands in the middle
        return tuple(more * across if more > 0 else more / 2 for more in (wide - self.width(), high - self.height()))

    def corner(self) -> tuple[int, int]:
        """The same in whole dots, for copying."""
        if self.story.menu:
            return 0, 0
        x, y = self.spot()
        return min(round(x), self.big.width() - self.width()), min(round(y), self.big.height() - self.height())

    def as_it_is(self) -> QtGui.QPixmap | None:
        """The picture showing now, for the next page to melt out of."""
        frame = self.frame()
        if frame.isNull() or self.open < 1.:
            return None
        if self.story.menu:
            self.was = QtCore.QRectF(self.rect())
            return self.whole(frame)
        self.was = self.part_way()
        return frame

    # ---- a picture to be touched, shown whole ----

    def keep(self, name: str, key, make) -> QtGui.QPixmap:
        if self.kept.get(name, (None,))[0] != key:
            self.kept[name] = (key, make())
        return self.kept[name][1]

    def page(self) -> QtGui.QPixmap:
        """The bare page: parchment, black or white, as the theme has it."""
        def make():
            made = QtGui.QPixmap(self.size())
            q = QtGui.QPainter(made)
            if theme.palette().colour:
                parchment.paint(q, made.rect())
            else:
                q.fillRect(made.rect(), QtGui.QColor(theme.palette().paper))
            q.end()
            return made
        return self.keep("page", (self.width(), self.height(), theme.mode()), make)

    def names(self, film: QtCore.QRectF) -> tuple[QtGui.QPixmap, QtCore.QRectF]:
        """What lies over the film, which has only empty cards: its names, and the torn frame round it. And where."""
        panel, k = self.story.screen.film_panel, film.width() / self.story.screen.film_panel.canvas[0]
        rim = parchment.FILM_AT[0] * k
        where = film.adjusted(-rim, -rim, rim, rim)

        def make():
            made = QtGui.QPixmap(math.ceil(where.width()), math.ceil(where.height()))
            made.fill(Qt.GlobalColor.transparent)
            q = QtGui.QPainter(made)
            q.setRenderHint(QtGui.QPainter.RenderHint.SmoothPixmapTransform)
            edge = parchment.frame_for(round(film.width())) if theme.palette().colour else None
            if edge is not None:
                q.drawPixmap(0, 0, edge)
            for name, x, y in panel.labels:
                q.drawPixmap(QtCore.QRectF(rim + x * k, rim + y * k, name.width() * k, name.height() * k), name, QtCore.QRectF(name.rect()))
            q.end()
            return made
        return self.keep("names", (round(film.width()), str(panel.path), theme.mode(), len(panel.labels)), make), where

    def whole(self, frame: QtGui.QPixmap) -> QtGui.QPixmap:
        """All of it on the bare page, as large as the screen: for the processor, and to melt from."""
        made = QtGui.QPixmap(self.page())
        q = QtGui.QPainter(made)
        q.setRenderHint(QtGui.QPainter.RenderHint.SmoothPixmapTransform)
        self.lay(q, frame, self.part_way(1.))
        q.end()
        return made

    def lay(self, q, frame: QtGui.QPixmap, film: QtCore.QRectF) -> None:
        q.drawPixmap(film, frame, QtCore.QRectF(frame.rect()))
        names, where = self.names(film)
        q.drawPixmap(where, names, QtCore.QRectF(names.rect()))

    def what(self) -> tuple:
        """Everything that decides what is drawn. The same again means there is nothing to do."""
        x, y = self.spot()
        fine = 4 if self.light is not None else 1           # the chip can move it by part of a dot
        return self.frame().cacheKey(), round(x * fine), round(y * fine), self.open, round(self.strength, 2), self.down, self.story.held

    def layers(self) -> list[tuple]:
        """What the chip is to draw, the first at the back: see Light.draw."""
        frame, screen, drift, out = self.frame(), QtCore.QRectF(self.rect()), self.story.drift, []
        menu = self.story.menu
        if self.under is not None:
            out.append(("under", self.under.cacheKey(), self.under.toImage, screen, ALL, 1. if menu else 1 - soft(self.open), 1.))
        if menu:
            page = self.page()
            out.append(("page", page.cacheKey(), page.toImage, screen, ALL, 1., soft(self.open)))
        if not frame.isNull() and (self.open > 0 or self.going < 0):
            film = self.part_way()
            out.append(("film", frame.cacheKey(), frame.toImage, film, ALL, 1., 1.))
            if menu:
                names, where = self.names(film)
                out.append(("names", names.cacheKey(), names.toImage, where, ALL, 1., 1.))
        if self.open >= 1.:
            if drift.before is not None and drift.melts:
                out.append(("before", drift.before.cacheKey(), drift.before.toImage, self.was, ALL, 1., self.left_of_it()))
            if self.strength > 0:
                for name, where in self.places().items():
                    words, mark = self.key_says(name)
                    down = self.down == name
                    out.append((name, (words, mark, down, where.width()), lambda w=where, a=words, m=mark, d=down: self.key_picture(w, a, m, d),
                                QtCore.QRectF(where), ALL, 1., 1. if down else self.strength))
        return out

    def left_of_it(self) -> float:
        """How much of the last page is still to be seen."""
        return 1 - soft((time.monotonic() - self.story.drift.melting) / self.story.drift.MELT)

    def paintEvent(self, _event) -> None:
        q = QtGui.QPainter(self)
        if self.light is not None:                  # the chip's window is over this one
            if self.under is not None:
                q.drawPixmap(0, 0, self.under)
            else:
                q.fillRect(self.rect(), QtGui.QColor("#000000"))
            q.end()
            return
        began = time.perf_counter()
        if not self.enlarge():
            q.fillRect(self.rect(), QtGui.QColor("#000000"))
            q.end()
            return
        self.drawn = self.what()
        left, top = self.corner()
        if self.open >= 1. or self.under is None:
            q.drawPixmap(0, 0, self.big, left, top, self.width(), self.height())
            self.melt(q)
            self.keys(q)
        else:
            o = soft(self.open)
            q.drawPixmap(0, 0, self.under)
            if self.story.menu:
                q.setOpacity(o)
                q.drawPixmap(0, 0, self.page())
                q.setOpacity(1.)
                self.lay(q, self.frame(), self.part_way())
            else:
                q.fillRect(self.rect(), QtGui.QColor(0, 0, 0, round(255 * o)))
                q.drawPixmap(self.part_way(), self.big, QtCore.QRectF(self.big.rect()))
        q.end()
        self.effort = .9 * self.effort + .1 * (time.perf_counter() - began) * 1000

    def melt(self, q) -> None:
        before = self.story.drift.before
        if before is not None and self.story.drift.melts:
            q.setOpacity(self.left_of_it())
            q.drawPixmap(self.was, before, QtCore.QRectF(before.rect()))
            q.setOpacity(1.)

    def part_way(self, open_: float | None = None) -> QtCore.QRectF:
        """Where the whole picture lies, from in its frame to over the whole screen and past its sides."""
        o, panel, (wide, high), (left, top) = soft(self.open if open_ is None else open_), self.story.screen.film_panel, self.cover(), self.spot()
        x, y, k = panel.placement()
        spot = panel.mapTo(self.story.win, QtCore.QPoint(0, 0))
        small = QtCore.QRectF(spot.x() + x, spot.y() + y, panel.canvas[0] * k, panel.canvas[1] * k)
        size = small.width() / wide * (1 - o) + o
        # the middle of what is seen: of the whole picture in its frame, of the part that is showing on the screen
        seen = QtCore.QPointF(wide / 2 * (1 - o) + (left + self.width() / 2) * o, high / 2 * (1 - o) + (top + self.height() / 2) * o)
        here = small.center() * (1 - o) + QtCore.QPointF(self.width() / 2, self.height() / 2) * o
        return QtCore.QRectF(here.x() - seen.x() * size, here.y() - seen.y() * size, wide * size, high * size)

    # ---- Pause and Close ----

    def places(self) -> dict[str, QtCore.QRect]:
        from .story import key_size
        px, story = self.story.win.px, self.story
        wide, high = key_size(self, px, story.names)
        shut = key_size(self, px, [story.win.t("update.close")])[0]
        return {"pause": QtCore.QRect(self.width() - wide - px(40), self.height() - high - px(40), wide, high),
                "close": QtCore.QRect(self.width() - shut - px(40), px(40), shut, high)}

    def key_says(self, name: str) -> tuple[str, str]:
        """The words on it, and its mark."""
        if name == "close":
            return self.story.win.t("update.close"), "close"
        return (self.story.names[2], "play") if self.story.held else (self.story.names[1], "pause")

    def keys(self, q) -> None:
        if self.strength <= 0:
            return
        from .story import draw_key
        q.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        for name, where in self.places().items():
            draw_key(q, self, self.story.win.px, where, *self.key_says(name), self.strength, self.down == name)

    def key_picture(self, where: QtCore.QRect, words: str, mark: str, down: bool) -> QtGui.QImage:
        """A key by itself, for the chip."""
        from .story import draw_key
        image = QtGui.QImage(where.size(), QtGui.QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(0)
        q = QtGui.QPainter(image)
        q.setRenderHints(QtGui.QPainter.RenderHint.Antialiasing | QtGui.QPainter.RenderHint.TextAntialiasing)
        draw_key(q, self, self.story.win.px, QtCore.QRect(QtCore.QPoint(0, 0), where.size()), words, mark, 1., down)
        q.end()
        return image

    def key_at(self, event) -> str:
        spot = event.position().toPoint()
        return next((name for name, where in self.places().items() if where.adjusted(-16, -16, 16, 16).contains(spot)), "")

    def mousePressEvent(self, event) -> None:
        event.accept()
        # A touch while they are away only brings them back: nobody can press what they cannot see.
        self.down = self.key_at(event) if self.strength > .3 and not self.going else ""
        self.wake()
        self.update()

    def mouseReleaseEvent(self, event) -> None:
        event.accept()
        down, self.down = self.down, ""
        self.update()
        if down and down == self.key_at(event) and not self.going:
            self.story.press() if down == "pause" else self.story.close()
