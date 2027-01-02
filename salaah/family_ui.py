"""The family on the screens: their pictures on the home page, "Who prayed?" at the end of a prayer, a child's own page,
the parents' page behind the PIN, and the page that adds or changes somebody. What is remembered is in family.py.

Nothing waits for a name. With nobody chosen the mat is the whole family's, as it always was, and it goes back to that by
itself when it sleeps, so that nobody's time runs on.
"""
from __future__ import annotations

import time
from datetime import datetime

from .family import COLOURS, MOST, PICTURES, PRAYERS, Family
from .prayer_times import current_prayer
from .qt import QtCore, QtGui, QtWidgets, Qt
from .render import Fonts
from .salaah_doors.prayed import Prayed
from . import theme

LOOK_EVERY = 20_000             # milliseconds between looks at the clock
QUIET = 300.                    # seconds with nothing pressed and nothing playing, after which no time is counted
SAVE_EVERY = 300.               # seconds of somebody's time before the card is written to again
ASK_FOR = 180_000               # milliseconds "Who prayed?" waits with nobody touching it
LAMP, LAMP_EDGE, GLOW = "#F3B72F", "#B9791A", "#F8D77A"
BRICK = "#B4443A"


def words_at(p, box, text: str, size: float, colour, align=Qt.AlignmentFlag.AlignCenter, bold: bool = True,
             least: float = 12) -> None:
    """One line of words that fits [box]: written smaller until it does, and cut only past [least]."""
    font = QtGui.QFont(Fonts.for_panel(text))
    font.setBold(bold)
    size = max(int(size), int(least))
    while True:
        font.setPixelSize(size)
        wide = QtGui.QFontMetricsF(font).horizontalAdvance(text)
        if wide <= box.width() or size <= least:
            break
        size = max(int(least), min(size - 1, int(size * box.width() / wide)))
    if wide > box.width():
        text = QtGui.QFontMetricsF(font).elidedText(text, Qt.TextElideMode.ElideRight, box.width())
    p.setFont(font)
    p.setPen(QtGui.QColor(colour))
    # Urdu beginning with a name in our letters is still read from the right.
    urdu = any("\u0600" <= ch <= "\u06ff" for ch in text)
    p.setLayoutDirection(Qt.LayoutDirection.RightToLeft if urdu else Qt.LayoutDirection.LeftToRight)
    p.drawText(box, int(align | Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignAbsolute), text)


class Portraits:
    """The four drawings, each ready at the sizes it has been asked for."""

    def __init__(self, folder):
        self.folder, self.whole, self.ready = folder, {}, {}

    def get(self, name: str, size: int) -> QtGui.QPixmap:
        if (name, size) not in self.ready:
            if name not in self.whole:
                self.whole[name] = QtGui.QPixmap(str(self.folder / f"{name}.png"))
            if len(self.ready) > 60:
                self.ready.clear()
            whole = self.whole[name]
            self.ready[name, size] = whole if whole.isNull() else whole.scaled(
                size, size, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        return self.ready[name, size]

    def draw(self, p, box: QtCore.QRectF, picture: str, colour: str, chosen: bool = False, fade: float = 1.) -> None:
        """A picture in its ring. [chosen]: lit, as a lamp is. [fade]: the whole of it at once, or the ring would be
        seen through the paper."""
        if fade < 1:
            r = p.device().devicePixelRatioF()
            layer = QtGui.QPixmap(int(box.width() * r) + 2, int(box.height() * r) + 2)
            layer.fill(Qt.GlobalColor.transparent)
            layer.setDevicePixelRatio(r)
            q = QtGui.QPainter(layer)
            self.draw(q, QtCore.QRectF(0, 0, box.width(), box.height()), picture, colour, chosen)
            q.end()
            p.save()
            p.setOpacity(p.opacity() * fade)
            p.drawPixmap(box.topLeft(), layer)
            p.restore()
            return
        p.save()
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QtGui.QPainter.RenderHint.SmoothPixmapTransform)
        ring = box.width() * .055
        if chosen:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QtGui.QColor(LAMP))
            p.drawEllipse(box.adjusted(-ring * .9, -ring * .9, ring * .9, ring * .9))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QtGui.QColor(colour))
        p.drawEllipse(box)
        inside = box.adjusted(ring, ring, -ring, -ring)
        p.setBrush(QtGui.QColor("#F1E8D6" if theme.palette().dark else "#FFFFFF"))
        p.drawEllipse(inside)
        r = p.device().devicePixelRatioF() if p.device() is not None else 1.
        drawing = self.get(picture, max(1, round(inside.width() * r)))
        if not drawing.isNull():
            path = QtGui.QPainterPath()
            path.addEllipse(inside)
            p.setClipPath(path)
            p.drawPixmap(inside, drawing, QtCore.QRectF(drawing.rect()))
        p.restore()


def lamp(p, box: QtCore.QRectF, lit: bool, faint: bool = False) -> None:
    """A round lamp: lit, or not. [faint]: that prayer's time has not come yet."""
    c, size = box.center(), min(box.width(), box.height())
    p.save()
    p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
    if lit:
        glow = QtGui.QRadialGradient(c, size * .78)
        near, far = QtGui.QColor(GLOW), QtGui.QColor(GLOW)
        near.setAlphaF(.75)
        far.setAlphaF(0.)
        glow.setColorAt(.5, near)
        glow.setColorAt(1., far)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(glow)
        p.drawEllipse(c, size * .78, size * .78)
    p.setPen(QtGui.QPen(QtGui.QColor(LAMP_EDGE if lit else theme.palette().line), max(1.5, size * .07)))
    p.setBrush(QtGui.QColor(LAMP) if lit else Qt.BrushStyle.NoBrush)
    if faint and not lit:
        p.setOpacity(.35)
    p.drawEllipse(c, size * .46, size * .46)
    p.restore()


class Touched(QtWidgets.QWidget):
    """Something painted with places on it to touch. A paint fills ``spots``: (where, what it does, its name)."""

    def __init__(self, home, parent=None):
        super().__init__(parent)
        self.home, self.win = home, home.win
        self.spots: list[tuple[QtCore.QRectF, object, str]] = []
        self.down = None
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def at(self, where: QtCore.QPointF):
        return next(((box, does, name) for box, does, name in reversed(self.spots) if box.contains(where)), None)

    def mousePressEvent(self, event):
        spot = self.at(event.position())
        self.down = spot[2] if spot else None
        event.setAccepted(spot is not None)      # a press on nothing belongs to whatever is behind
        self.update()

    def mouseReleaseEvent(self, event):
        spot, was, self.down = self.at(event.position()), self.down, None
        self.update()
        if spot is not None and spot[2] == was:
            self.win.stir()
            spot[1]()

    def press(self, name: str) -> bool:
        """What a finger on [name] does. For the tests."""
        self.grab()
        spot = next((s for s in self.spots if s[2] == name), None)
        if spot is not None:
            spot[1]()
        return spot is not None


class Faces(Touched):
    """The family on the home page, in the room to the right of the Kaaba. Touch one to say who is here; touch it again and
    the mat is everybody's. A child's own page is under the pictures once one is chosen."""

    def __init__(self, home, door):
        super().__init__(home, door)
        self.door = door
        self.made = None                # what was painted last, and for what
        self.setObjectName("familyFaces")
        self.place()

    def place(self) -> None:
        door = self.door
        field, film = door.field(), door.film_box()
        if door.special:             # the day has its own page: one row, in the corner across from the mark on its card
            row = int(field.height() * .13)
            tall = row + (int(field.height() * .062) if self.home.person is not None else 0)     # and the key over it
            wide = min(int(door.width() * .335), int(row * .92 * max(2, len(self.home.family.people)) + row * .2))
            box = QtCore.QRect(int(door.width() * .012), field.bottom() - tall - int(field.height() * .052), wide, tall)
        else:
            left = film.left() + int(film.width() * .692)      # clear of the widest of the ten names under the Kaaba
            top = film.top() + int(film.height() * .13)
            box = QtCore.QRect(left, top, int(film.left() + film.width() * .965) - left,
                               int(film.height() * .655))
        if box != self.geometry():
            self.setGeometry(box)
        self.setVisible(bool(self.home.family.people))
        self.update()

    def paintEvent(self, _):
        """The light round the Kaaba reaches under this, so it is asked for many times a second and is the same each time:
        it is made once."""
        r = self.devicePixelRatioF()
        key = (self.size(), r, self.home.here, repr(self.home.family.people), theme.mode(), self.down, self.door.special,
               self.win.settings.lang)
        if self.made is None or self.made[0] != key:
            picture = QtGui.QPixmap(round(self.width() * r), round(self.height() * r))
            picture.setDevicePixelRatio(r)
            picture.fill(Qt.GlobalColor.transparent)
            p = QtGui.QPainter(picture)
            self.make(p)
            p.end()
            self.made = key, picture
        p = QtGui.QPainter(self)
        p.drawPixmap(0, 0, self.made[1])

    def make(self, p) -> None:
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        self.spots = []
        people, here = self.home.family.people, self.home.person
        if not people:
            return
        ink = theme.palette().ink
        w, h = float(self.width()), float(self.height())
        if self.door.special:
            card = QtGui.QColor(theme.palette().paper)
            card.setAlphaF(.86)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(card)
            p.drawRoundedRect(QtCore.QRectF(0, 0, w, h), h * .18, h * .18)
            row = h / 1.477 if here is not None else h          # .13 and .062 of the page: see place
            cell = w / len(people)
            cells = [QtCore.QRectF(n * cell, h - row, cell, row) for n in range(len(people))]
            size = min(cell * .80, row * .66)
        else:
            words_at(p, QtCore.QRectF(0, 0, w, h * .10), here["name"] if here else self.win.t("family.who_here"), h * .058, ink)
            across = 1 if len(people) == 1 else 2
            down = (len(people) + across - 1) // across
            top, each = h * .115, h * .755 / max(2, down)
            cells = []
            for n in range(len(people)):
                row, in_row = n // across, min(across, len(people) - n // across * across)
                wide = w / across
                cells.append(QtCore.QRectF((w - in_row * wide) / 2 + n % across * wide, top + row * each, wide, each))
            size = min(w / 2 * .72, each * .735)
        if self.home.rtl:
            cells = [QtCore.QRectF(w - c.right(), c.y(), c.width(), c.height()) for c in cells]
        for person, cell in zip(people, cells):
            disc = QtCore.QRectF(cell.center().x() - size / 2, cell.y() + size * .07, size, size)
            mine = here is not None and here["id"] == person["id"]
            self.home.portraits.draw(p, disc, person["picture"], person["colour"], mine, 1. if mine or here is None else .5)
            name = QtCore.QRectF(cell.x() + 4, disc.bottom() + size * .05, cell.width() - 8, size * .22)
            words_at(p, name, person["name"], size * .185, ink)
            self.spots.append((cell, lambda who=person["id"]: self.home.choose(who), person["id"]))
        if here is not None:
            box = (QtCore.QRectF(w * .04, h * .04, w * .92, h * .26) if self.door.special
                   else QtCore.QRectF(w * .08, h * .90, w * .84, h * .088))
            self.home.key(p, self, box, self.win.t("family.mine", name=here["name"]), lambda: self.home.show("mine"), "mine")


class Row(Touched):
    """The family in the "Who prayed?" box. Touch everybody who did. With the ring: up and down move along and the middle
    button ticks; past the last of them it is Done."""

    def __init__(self, home, ticked: set[str], size: int):
        super().__init__(home)
        self.ticked, self.size_, self.over = ticked, size, None
        self.setFixedSize(int(size * 1.34 * len(home.family.people)), int(size * 1.5))

    def paintEvent(self, _):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        self.spots = []
        people, size = self.home.family.people, self.size_
        cell = self.width() / max(1, len(people))
        for n, person in enumerate(people):
            x = (self.width() - (n + 1) * cell) if self.home.rtl else n * cell
            disc = QtCore.QRectF(x + (cell - size) / 2, size * .1, size, size)
            lit = person["id"] in self.ticked
            self.home.portraits.draw(p, disc, person["picture"], person["colour"], lit)
            if lit:
                mark = QtCore.QRectF(disc.right() - size * .30, disc.y() - size * .02, size * .32, size * .32)
                p.setPen(QtGui.QPen(QtGui.QColor("#FFFFFF"), size * .02))
                p.setBrush(QtGui.QColor("#2E7D4F"))
                p.drawEllipse(mark)
                pen = QtGui.QPen(QtGui.QColor("#FFFFFF"), size * .045, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
                                 Qt.PenJoinStyle.RoundJoin)
                p.setPen(pen)
                p.drawPolyline(QtGui.QPolygonF([mark.topLeft() + QtCore.QPointF(mark.width() * a, mark.height() * b)
                                                for a, b in ((.27, .52), (.44, .68), (.73, .34))]))
            if self.over == n:
                p.setPen(QtGui.QPen(QtGui.QColor(theme.palette().ink), size * .03, Qt.PenStyle.DashLine))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawRoundedRect(QtCore.QRectF(x + 3, 3, cell - 6, self.height() - 6), size * .12, size * .12)
            words_at(p, QtCore.QRectF(x + 6, disc.bottom() + size * .07, cell - 12, size * .26), person["name"], size * .2,
                     theme.palette().ink)
            self.spots.append((QtCore.QRectF(x, 0, cell, self.height()), lambda who=person["id"]: self.flip(who), person["id"]))

    def flip(self, who: str) -> None:
        self.ticked ^= {who}
        self.home.still_asking()
        self.update()

    def step(self, by: int) -> None:
        stops = len(self.home.family.people) + 1            # and Done
        self.over = (0 if by > 0 else stops - 1) if self.over is None else (self.over + by) % stops
        self.home.still_asking()
        self.update()

    def commit(self) -> bool:
        """False: the ring is on Done, or has not moved."""
        people = self.home.family.people
        if self.over is None or self.over >= len(people):
            return False
        self.flip(people[self.over]["id"])
        return True


class Sheet(Touched):
    """What is painted under the banner: ``kind`` is board (the parents' page), mine, or edit."""

    def __init__(self, home, kind: str):
        super().__init__(home)
        self.kind = kind
        self.setObjectName("familySheet")
        self.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Expanding)

    # ---- helpers: everything is laid out left to right and turned over here for Urdu ----
    def box(self, x, y, w, h) -> QtCore.QRectF:
        return QtCore.QRectF(self.width() - x - w, y, w, h) if self.home.rtl else QtCore.QRectF(x, y, w, h)

    def say(self, p, x, y, w, h, text, size, colour=None, side="left", bold=True, least=12) -> None:
        if self.home.rtl:
            side = {"left": "right", "right": "left"}.get(side, side)
        align = {"left": Qt.AlignmentFlag.AlignLeft, "right": Qt.AlignmentFlag.AlignRight,
                 "middle": Qt.AlignmentFlag.AlignHCenter}[side]
        words_at(p, self.box(x, y, w, h), text, size, colour or theme.palette().ink, align, bold, least)

    def paintEvent(self, _):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QtGui.QPainter.RenderHint.TextAntialiasing)
        self.spots = []
        getattr(self, "paint_" + self.kind)(p)
        p.end()

    def foot(self, p, back, *more) -> float:
        """Back at the far end of the foot, and [more] before it from the near end: (words, what it does, its name, loud)."""
        t, w, h = self.win.t, self.width(), self.height()
        tall = h * .078
        y, edge = h - tall - h * .028, w * .045
        self.home.key(p, self, self.box(w - edge - w * .15, y, w * .15, tall), t("challenge.back"), back, "back", loud=True)
        x = edge
        for words, does, name in more:
            self.home.key(p, self, self.box(x, y, w * .20, tall), words, does, name)
            x += w * .215
        return y

    # ---- the parents' page ----
    def paint_board(self, p) -> None:
        t, home, w, h = self.win.t, self.home, self.width(), self.height()
        soft, children, adults = theme.palette().soft, home.family.children, home.family.adults
        self.say(p, w * .05, h * .018, w * .9, h * .06, t("family.board") if children else t("family.title"), h * .046,
                 side="middle")
        self.say(p, w * .05, h * .076, w * .9, h * .038, t("family.board_note") if children else t("family.empty"), h * .024,
                 soft, "middle", False)
        more = [(t("family.add"), lambda: home.edit(None), "add")] if len(home.family.people) < MOST else []
        foot = self.foot(p, self.win.open_settings, *more)
        # The grown-ups stand in the foot: a picture each, to be touched and changed, and nothing about them.
        size, x = h * .088, w * (.045 + .215 * len(more))
        for person in adults:
            box = self.box(x, foot - h * .012, w * .115, h * .105)
            disc = QtCore.QRectF(box.right() - size if home.rtl else box.x(), box.y(), size, size)
            home.portraits.draw(p, disc, person["picture"], person["colour"])
            self.say(p, x + size * 1.1, foot - h * .012, w * .115 - size * 1.1, size, person["name"], h * .026)
            self.spots.append((box, lambda who=person["id"]: home.edit(who), "edit " + person["id"]))
            x += w * .122
        if not children:
            return
        across = 1 if len(children) <= 2 else 2
        down = max(2, (len(children) + across - 1) // across)
        top, gap = h * .128, h * .02
        tall = (foot - h * .03 - top - gap * (down - 1)) / down
        if len(children) == 1:
            tall = min(foot - h * .03 - top, h * .62)
        wide = (w * .91 - gap * 1.6 * (across - 1)) / across
        for n, person in enumerate(children):
            self.card(p, w * .045 + n % across * (wide + gap * 1.6), top + n // across * (tall + gap), wide, tall, person,
                      change=True)

    # ---- somebody's own page ----
    def paint_mine(self, p) -> None:
        t, home, w, h = self.win.t, self.home, self.width(), self.height()
        person = home.person
        if person is None:
            return
        child = home.family.is_child(person)
        self.say(p, w * .05, h * .02, w * .9, h * .065, t("family.mine", name=person["name"]), h * .05, side="middle")
        self.say(p, w * .05, h * .085, w * .9, h * .042, t("family.mine_note" if child else "family.adult_note"), h * .027,
                 theme.palette().soft, "middle", False)
        foot = self.foot(p, self.win.go_home)
        self.card(p, w * .045, h * .145, w * .91, (foot - h * .03 - h * .145) * (1. if child else .52), person, touch=True)

    def card(self, p, x, y, w, h, person: dict, change: bool = False, touch: bool = False) -> None:
        """One person: the picture, a week of lamps, and the time. [touch]: today's and yesterday's lamps can be touched."""
        t, home, colours = self.win.t, self.home, theme.palette()
        child, family = home.family.is_child(person), home.family
        p.setPen(QtGui.QPen(QtGui.QColor(colours.line), max(2., h * .005)))
        ground = QtGui.QColor(colours.panel if colours.dark else "#FFFFFF")
        ground.setAlphaF(.9 if colours.dark else .55)
        p.setBrush(ground)
        p.drawRoundedRect(self.box(x, y, w, h), self.height() * .025, self.height() * .025)
        # The picture, and the name under it.
        col = w * .175
        size = min(col * .76, h * (.50 if change else .58))
        top = y + (h - size * (1.60 if change else 1.28)) / 2
        home.portraits.draw(p, self.box(x + (col - size) / 2 + w * .008, top, size, size), person["picture"], person["colour"])
        self.say(p, x + w * .016, top + size * 1.05, col - w * .016, size * .25, person["name"], size * .21, side="middle")
        if change:
            does = lambda: home.edit(person["id"])                                          # noqa: E731
            self.spots.append((self.box(x, y, col, h), does, "picture " + person["id"]))    # a touch on the picture as well
            tall = max(size * .25, self.height() * .038)
            self.home.key(p, self, self.box(x + w * .008 + col * .04, top + size * 1.34, col * .92, tall),
                          t("family.change"), does, "edit " + person["id"])
        # The week.
        days = family.week(home.today()) if child else [home.today()]
        left, table = x + w * .20, w * (.565 if child else .76)
        head, names = h * (.115 if child else .30), table * .235
        row = (h - head - h * .05) / len(days)
        each = (table - names) / 5
        for n, prayer in enumerate(PRAYERS):
            self.say(p, left + names + n * each + 3, y + h * .025, each - 6, head - h * .02, t(f"prayer.{prayer}"),
                     min(head * .50, each * .27, self.height() * .032), colours.soft, "middle")
        for k, day in enumerate(days):
            at = y + head + k * row
            words = t("family.today") if k == 0 else t("family.yesterday") if k == 1 else home.weekday(day)
            self.say(p, left, at, names - 8, row, words, min(row * .52, names * .19, self.height() * .034),
                     colours.ink if k == 0 else colours.soft, bold=k == 0)
            lit = family.prayed(person["id"], day)
            for n, prayer in enumerate(PRAYERS):
                spot = self.box(left + names + n * each, at, each, row)
                due = k > 0 or home.due(prayer)
                d = min(row * .80, each * .62, self.height() * .075)
                lamp(p, QtCore.QRectF(spot.center().x() - d / 2, spot.center().y() - d / 2, d, d), prayer in lit, not due)
                if touch and k < 2 and due:
                    self.spots.append((spot, lambda pr=prayer, d_=day, on=prayer not in lit: home.touch(person["id"], pr, d_, on),
                                       f"{prayer} {k}"))
        if touch and child:                      # the two rows that can be touched, in one light frame
            p.setPen(QtGui.QPen(QtGui.QColor(colours.faint), max(1., h * .002)))
            p.drawLine(self.box(left, y + head + 2 * row, table, 0).topLeft(), self.box(left, y + head + 2 * row, table, 0).topRight())
        if not child:
            return
        # The time.
        side, room = x + w * .79, w * .195
        p.setPen(QtGui.QPen(QtGui.QColor(colours.faint), max(1., h * .004)))
        line = self.box(side - w * .012, y + h * .10, 0, h * .80)
        p.drawLine(line.topLeft(), line.bottomLeft())
        third = h * .80 / 3
        for n, (key, seconds) in enumerate((("family.time_today", family.spent(person["id"], days[:1])),
                                            ("family.time_week", family.spent(person["id"], days)),
                                            ("family.time_all", family.total(person["id"])))):
            at = y + h * .10 + n * third
            self.say(p, side, at, room, third * .36, t(key), min(third * .24, self.height() * .028), colours.soft, bold=False)
            self.say(p, side, at + third * .36, room, third * .48, home.length(seconds), min(third * .40, self.height() * .046))

    # ---- adding or changing somebody ----
    def paint_edit(self, p) -> None:
        t, home, w, h = self.win.t, self.home, self.width(), self.height()
        draft, colours = home.draft, theme.palette()
        self.say(p, w * .045, h * .03, w * .62, h * .10, t("family.change" if draft["id"] else "family.add"), h * .085)
        size = min(h * .36, w * .115)
        for n, name in enumerate(PICTURES):
            cell = self.box(w * .045 + n * w * .158, h * .15, w * .15, h * .54)
            disc = QtCore.QRectF(cell.center().x() - size / 2, cell.y() + size * .08, size, size)
            mine = draft["picture"] == name
            home.portraits.draw(p, disc, name, draft["colour"] if mine else colours.faint, mine, 1. if mine else .6)
            words_at(p, QtCore.QRectF(cell.x(), disc.bottom() + size * .07, cell.width(), size * .22), home.word(name),
                     size * .18, colours.ink)
            words_at(p, QtCore.QRectF(cell.x(), disc.bottom() + size * .27, cell.width(), size * .18),
                     t("family.is_child" if name in ("boy", "girl") else "family.is_adult"), size * .125, colours.soft, bold=False)
            self.spots.append((cell, lambda name=name: home.take(picture=name), name))
        dot = min(h * .11, w * .05)
        for n, colour in enumerate(COLOURS):
            box = self.box(w * .045 + n * w * .079, h * .72, w * .072, h * .135)
            c = box.center()
            p.setPen(Qt.PenStyle.NoPen)
            if colour == draft["colour"]:
                p.setBrush(QtGui.QColor(LAMP))
                p.drawEllipse(c, dot * .64, dot * .64)
            p.setBrush(QtGui.QColor(colour))
            p.drawEllipse(c, dot * .5, dot * .5)
            self.spots.append((box, lambda colour=colour: home.take(colour=colour), colour))
        # The name, as it is typed.
        x, wide = w * .70, w * .255
        self.say(p, x, h * .15, wide, h * .08, t("family.name"), h * .05, colours.soft, bold=False)
        field = self.box(x, h * .24, wide, h * .15)
        p.setPen(QtGui.QPen(QtGui.QColor(colours.ink), 3))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(field, h * .025, h * .025)
        if draft["name"]:
            self.say(p, x + w * .012, h * .24, wide - w * .024, h * .15, draft["name"] + "|", h * .085)
        else:                                    # what it will be called if nothing is typed
            self.say(p, x + w * .012, h * .24, wide - w * .024, h * .15, home.word(draft["picture"]), h * .085, colours.faint)
        half = wide / 2 - w * .006
        home.key(p, self, self.box(x, h * .46, wide, h * .15), t("family.save"), home.save_the_draft, "save", loud=True)
        home.key(p, self, self.box(x, h * .65, half if draft["id"] else wide, h * .13), t("wifi.cancel"),
                 lambda: home.show("board"), "cancel")
        if draft["id"]:
            home.key(p, self, self.box(x + half + w * .012, h * .65, half, h * .13), t("family.remove"), home.ask_to_remove,
                     "remove")


class Household(QtCore.QObject):
    """The family, for the window: ``win.family``."""

    def __init__(self, window):
        super().__init__(window)
        self.win = window
        self.family = Family(window.settings)
        self.portraits = Portraits(window.assets / "family")
        self.here: str | None = None        # who is using the mat, or nobody: everybody
        self.faces: Faces | None = None
        self.page = self.sheet = None
        self.draft: dict = {}
        self.box = self.row = self.waiting = None
        self.last, self.unsaved = time.monotonic(), 0.
        self.timer = QtCore.QTimer(self)
        self.timer.setInterval(LOOK_EVERY)
        self.timer.timeout.connect(self.count)

    # ---- small things ----
    @property
    def rtl(self) -> bool:
        return self.win.rooms.words_lang() == "ur"

    @property
    def person(self) -> dict | None:
        return self.family.find(self.here)

    def word(self, picture: str) -> str:
        """Dad, Mum, Boy, Girl: under the picture, and the name if none is typed."""
        return self.win.t(("figure." if picture in ("boy", "girl") else "family.") + picture)

    def times(self, now: datetime) -> dict:
        return self.win.prayer_times(now)

    def today(self, now: datetime | None = None) -> str:
        """The day goes by Fajr, as the lamps of the salaah pages do: Isha prayed late belongs to the evening it was of."""
        now = now or datetime.now()
        return Prayed.day_of(now, self.times(now).get("fajr"))

    def due(self, prayer: str, now: datetime | None = None) -> bool:
        """Whether today's time for it has begun."""
        now = now or datetime.now()
        if self.today(now) != str(now.date()):           # after midnight and before Fajr: all of yesterday's have
            return True
        at = self.times(now).get(prayer)
        at = at.time() if isinstance(at, datetime) else at
        if prayer == "isha" and at is not None and at.hour < 12:        # a summer night: it begins after midnight
            return False
        return at is None or now.time() >= at

    def weekday(self, day: str) -> str:
        lang = self.win.rooms.words_lang()
        said = QtCore.QLocale(lang).standaloneDayName(QtCore.QDate.fromString(day, "yyyy-MM-dd").dayOfWeek())
        return said[:1].upper() + said[1:]

    def length(self, seconds: float) -> str:
        minutes = int(seconds // 60)
        t = self.win.t
        return t("battery.page.m", m=minutes) if minutes < 60 else t("battery.page.hm", h=minutes // 60, m=minutes % 60)

    def key(self, p, on: Touched, box: QtCore.QRectF, words: str, does, name: str, loud: bool = False) -> None:
        """A button, painted, and put among what [on] can be touched on."""
        colours = theme.palette()
        p.save()
        p.setPen(Qt.PenStyle.NoPen if loud else QtGui.QPen(QtGui.QColor(colours.ink), max(2., box.height() * .035)))
        back = QtGui.QColor(BRICK if loud else colours.pressed if on.down == name else colours.paper)
        p.setBrush(back.darker(130) if loud and on.down == name else back)
        p.drawRoundedRect(box, box.height() * .2, box.height() * .2)
        words_at(p, box.adjusted(box.height() * .25, 0, -box.height() * .25, 0), words, box.height() * .46,
                 "#FFFFFF" if loud else colours.ink)
        p.restore()
        on.spots.append((box, does, name))

    # ---- the home page ----
    def put_on(self, door) -> None:
        """The home page has been made, or made again."""
        self.faces = Faces(self, door)
        door.family = self.faces

    def refresh(self) -> None:
        for each in (self.faces, self.sheet):
            if each is not None and not _gone(each):
                each.place() if isinstance(each, Faces) else each.update()

    # ---- who is here, and for how long ----
    def choose(self, who: str | None) -> None:
        """Somebody's picture was touched. The one who was here already: now it is everybody's again."""
        self.count()
        self.here = None if who == self.here or self.family.find(who) is None else who
        self.last = time.monotonic()
        self.timer.start() if self.here else self.timer.stop()
        self.keep()
        self.refresh()

    def sign_out(self) -> None:
        """The mat is going to sleep, or nobody has touched it for a long while."""
        if self.here is not None:
            self.choose(None)

    def count(self) -> None:
        """Time goes to whoever is here, while the mat is being used or something on it is being listened to."""
        now, before = time.monotonic(), self.last
        self.last = now
        if self.here is None or self.win.asleep:
            return
        if now - self.win.stirred > QUIET and not self.win.something_is_sounding():
            return
        # A tick that comes very late is a mat that was held up, not an hour of somebody's time.
        spent = min(now - before, LOOK_EVERY / 1000 * 3)
        self.family.spend(self.here, spent, self.today())
        self.unsaved += spent
        if self.unsaved >= SAVE_EVERY:
            self.keep()
        if self.sheet is not None and not _gone(self.sheet) and self.sheet.isVisible():
            self.sheet.update()

    def keep(self) -> None:
        self.unsaved = 0.
        self.family.let_go_of_old_days(self.today())
        self.win.persist()

    # ---- the lamps ----
    def touch(self, who: str, prayer: str, day: str, lit: bool) -> None:
        """Prayed at school or in the mosque; or it was touched by mistake."""
        self.family.mark(who, prayer, day, lit)
        self.keep()
        self.refresh()

    def ask_who(self, done: tuple[str, str] | None) -> bool:
        """The end of a prayer: "Who prayed?" in place of "End of Salaah". Only for the fardh, and only once its time has
        begun: a child learning Isha in the afternoon has not prayed it. False: there is nothing to ask."""
        if not done or done[1] != "farz" or done[0] not in PRAYERS or not self.family.people or not self.due(done[0]):
            return False
        prayer, day, now, win = done[0], self.today(), datetime.now(), self.win
        before = {p["id"] for p in self.family.people if prayer in self.family.prayed(p["id"], day)}
        ticked = set(before)
        # Whoever is here is ticked already, in that prayer's own time. Out of it they may only be practising.
        if self.here is not None and current_prayer(now, self.times(now)) == prayer:
            ticked.add(self.here)
        win.say("", title="family.who_prayed")
        box = win.notice
        self.box, self.row = box, Row(self, ticked, int(min(win.px(190), win.width() * .78 / 1.34 / len(self.family.people))))
        edge = box.layout().contentsMargins()
        box.least = max(box.least, self.row.width() + edge.left() + edge.right())
        box.layout().insertWidget(box.layout().indexOf(box.notes) + 1, self.row, 0, Qt.AlignmentFlag.AlignHCenter)
        box.finish(win.t("family.who_note", prayer=win.t(f"prayer.{prayer}")), win.t("challenge.done"))
        win.end_box = box

        def over(*_):
            for person in self.family.people:
                who = person["id"]
                if (who in ticked) != (who in before):
                    self.family.mark(who, prayer, day, who in ticked)
            self.box = self.row = self.waiting = None
            self.keep()
            self.refresh()
            QtCore.QTimer.singleShot(0, win.leave_the_ended_prayer)
        box.finished.connect(over)
        self.waiting = QtCore.QTimer(box)                   # gone with the box
        self.waiting.setSingleShot(True)
        self.waiting.timeout.connect(box.accept)
        self.waiting.start(ASK_FOR)
        return True

    def walked_away(self, done: tuple[str, str] | None) -> None:
        """The mat is going to sleep on a fardh that was prayed, with nobody there to ask: it is theirs who is here."""
        if self.here is not None and done and done[1] == "farz" and done[0] in PRAYERS:
            now = datetime.now()
            if current_prayer(now, self.times(now)) == done[0]:
                self.family.mark(self.here, done[0], self.today())

    def still_asking(self) -> None:
        if self.waiting is not None:
            self.waiting.start(ASK_FOR)

    def ring(self, action: str) -> bool:
        """The ring, while "Who prayed?" is up. True if it was for that."""
        from .buttons import LOUDER, NEXT, QUIETER
        if self.box is None or self.row is None or _gone(self.box) or self.box is not self.win.notice:
            return False
        if action in (LOUDER, QUIETER):
            self.row.step(1 if action == LOUDER else -1)
        elif action == NEXT and not self.row.commit():
            self.box.accept()
        return True

    # ---- the pages ----
    def open_board(self) -> None:
        """Settings' "Family". Always behind the PIN; on a mat without one, it is chosen first."""
        from .challenge_ui import GrownUps
        win = self.win
        if not win.settings.parent_pin:
            box = GrownUps(win, win.px, then=lambda: self.show("board"), why="family.pin_why")
            win.online_box = box
            box.open()
        elif not win.ask_a_grown_up(lambda: self.show("board")):
            self.show("board")

    def show(self, kind: str) -> None:
        win = self.win
        if kind == "mine" and self.person is None:
            return
        self.count()
        old = self.page
        self.page = QtWidgets.QWidget()
        lay = QtWidgets.QVBoxLayout(self.page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(win.make_banner(gear=False, home=True))
        self.sheet = Sheet(self, kind)
        lay.addWidget(self.sheet, 11)
        if kind == "edit":
            from .keys import Keyboard
            keys = self.keys = Keyboard(win)
            keys.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
            keys.typed.connect(self.type)
            keys.rubbed_out.connect(lambda: self.take(name=self.draft["name"][:-1]))
            keys.finished.connect(self.save_the_draft)
            if not self.draft["name"]:
                keys.flip_shift()                       # a name begins with a capital
            lay.addWidget(keys, 9)
        win.stack.addWidget(self.page)
        win.stack.setCurrentWidget(self.page)
        if old is not None and not _gone(old):
            win.stack.removeWidget(old)
            old.deleteLater()

    def edit(self, who: str | None) -> None:
        person = self.family.find(who) if who else None
        self.draft = dict(person) if person else {"id": "", "name": "", "picture": "boy", "colour": self.family.next_colour()}
        self.show("edit")

    def take(self, **what) -> None:
        self.draft.update(what)
        if self.sheet is not None and not _gone(self.sheet):
            self.sheet.update()

    def type(self, letter: str) -> None:
        from .family import NAME_LENGTH
        self.take(name=(self.draft["name"] + letter).lstrip()[:NAME_LENGTH])

    def save_the_draft(self) -> None:
        d = self.draft
        name = d["name"].strip() or self.word(d["picture"])
        if d["id"]:
            self.family.change(d["id"], name, d["picture"], d["colour"])
        else:
            self.family.add(name, d["picture"], d["colour"])
        self.keep()
        self.refresh()
        self.show("board")

    def ask_to_remove(self) -> None:
        win, who = self.win, self.draft["id"]
        if win.notice is not None:
            return
        win.say("", title="family.remove")
        box = win.notice
        box.ask(win.t("family.remove_sure", name=self.draft["name"]), win.t("family.remove"), win.t("wifi.cancel"))
        box.accepted.connect(lambda: self.remove(who))

    def remove(self, who: str) -> None:
        if self.here == who:
            self.sign_out()
        self.family.remove(who)
        self.keep()
        self.refresh()
        QtCore.QTimer.singleShot(0, lambda: self.show("board"))


def _gone(widget) -> bool:
    from .ui import sip_deleted
    return sip_deleted(widget)
