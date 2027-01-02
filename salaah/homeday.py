"""What the home page shows in Ramadan, on the two Eids and in the first ten days of Dhul Hijjah (3.47).

A town at its hour, the Islamic date, the one thing worth knowing (how long until Iftar, when Suhoor ends) and Harry's own
mark, still turning over in the corner. FrontDoor owns one of these and draws it in place of the full-size mark.

THE LANTERNS ARE THE DAYS OF THE MONTH, one more alight each evening, whether or not anybody opened the mat. They are not a
score: nothing here knows or asks what a family did. The moon is the shape it really is that night.

Drawn once into a picture and kept until something in it changes. The mark, and the few small things that move in Harry's
own pictures (3.49, homelife.py), are the only parts drawn again and again.
"""
from __future__ import annotations

import json
import math
import re
from datetime import datetime
from pathlib import Path

from .homelife import Life
from .qt import QtCore, QtGui, Qt
from .render import Fonts
from .special import Now
from .theme import palette

RTL = ("ar", "ur")
CREAM, INK, GOLD = "#fdf8ec", "#20463f", "#ffe9ae"
TIME_RED = "#B4443A"                                    # the buttons' red (ui.BRICK): the time on the date line (3.51)
DATE_SIZE = 0.037                                       # that line's letters on the home page, of the screen's height
WIDE, GROUND = 1920.0, 170.0                            # the pictures' width, and how much ground is at the foot of them
MARK = QtCore.QRectF(303, 258, 1314, 688)               # Harry's mark in its film, every name, the Ka'bah in the middle
TOPIC = {"eid_fitr": "eidfitr", "eid_adha": "eidadha", "hijjah": "hajj", "arafah": "hajj"}
MONTHS_ON = 30


def load_words(assets: Path, lang: str) -> dict:
    """The words of these pages, over English, so that a missing one is in English and not missing."""
    folder = Path(assets) / "special-days" / "strings"
    words = json.loads((folder / "en.json").read_text(encoding="utf-8"))
    theirs = folder / f"{lang}.json"
    if lang not in ("en", "ar") and theirs.is_file():
        words.update(json.loads(theirs.read_text(encoding="utf-8")))
    return words


def rightly(text: str) -> str:
    """Urdu with a number or a Latin word in it, held right to left whatever it is drawn into."""
    return f"\u200f{text}\u200f" if any("\u0600" <= ch <= "\u06ff" for ch in text) else text


def say_date(words: dict, hijri: tuple[int, int, int]) -> str:
    year, month, day = hijri
    return rightly(words["hdate"].format(d=day, month=words["months"][month - 1], y=year))


def say_day(words: dict, hijri: tuple[int, int, int], when: datetime) -> str:
    """The home page's line: the Islamic date and the western date. The time between them (3.49) moved up
    beside the place on the top strip at 3.64."""
    year, month, day = hijri
    said = words["hdate"].format(d=day, month=words["months"][month - 1], y=year)
    return rightly(f"{said} - {when:%d/%m/%Y}")


def draw_day_line(p, box, text: str, font, ink, red=None) -> None:
    """The date line, centred in its box, with the time in `red`. One layout for the whole line, so that it keeps its
    order in a language written from the right."""
    layout = QtGui.QTextLayout(text, font)
    option = QtGui.QTextOption(Qt.AlignmentFlag.AlignHCenter)
    option.setTextDirection(Qt.LayoutDirection.RightToLeft if text.startswith("\u200f")
                            else Qt.LayoutDirection.LeftToRight)
    layout.setTextOption(option)
    times = list(re.finditer(r"(?<![0-9])[0-9]{2}:[0-9]{2}(?![0-9])", text))
    if red is not None and times:
        span = QtGui.QTextLayout.FormatRange()
        span.start, span.length = times[-1].start(), len(times[-1].group())
        span.format.setForeground(QtGui.QBrush(QtGui.QColor(red)))
        layout.setFormats([span])
    layout.beginLayout()
    line = layout.createLine()
    line.setLineWidth(box.width())
    layout.endLayout()
    p.setFont(font)
    p.setPen(QtGui.QColor(ink))
    layout.draw(p, QtCore.QPointF(box.x(), box.y() + (box.height() - line.height()) / 2))


def say_span(words: dict, minutes: int) -> str:
    hours, left = divmod(max(0, minutes), 60)
    return words["hm"].format(h=hours, m=left) if hours else words["m"].format(m=left)


def big_words(words: dict, now: Now) -> str:
    """The large line: one thing, the one that matters at this hour."""
    if now.count == "breaking":
        return words["iftar_now"]
    if now.count == "iftar":
        return words["iftar_in"].format(t=say_span(words, now.minutes))
    if now.count == "suhoor":
        return words["suhoor_in"].format(t=say_span(words, now.minutes))
    if now.count == "suhoor_at":
        return words["suhoor_at"].format(t=now.at.strftime("%H:%M"))
    return {"eid_fitr": words["eid"], "eid_adha": words["eid"], "hijjah": words["ten"],
            "arafah": words["arafah"]}.get(now.kind, "")


def scene_for(now: Now, when: datetime, times: dict, night: bool) -> str:
    """Which picture. [night]: the mat is in its night colours, and then no picture may be pale."""
    minute = when.hour * 60 + when.minute
    at = {n: t.hour * 60 + t.minute for n, t in times.items() if t is not None}
    fajr, sunrise, maghrib = at.get("fajr", 300), at.get("sunrise", 400), at.get("maghrib", 1100)
    isha = at.get("isha", maghrib + 90)
    isha = isha if isha > maghrib else 1440
    dark = night or minute < fajr or minute >= maghrib
    if now.kind == "ramadan" or now.count == "breaking":
        if now.count == "suhoor":                           # the last three hours of the night: a lamp lit, and food out
            return "ramadan-suhoor"
        if now.count == "breaking":                         # the moment the day is for, so it has its picture in the dark too
            return "ramadan-dusk-night" if night else "ramadan-dusk"
        if night:
            return "ramadan-night"
        if minute < fajr or minute >= isha:
            return "ramadan-night"
        if minute >= maghrib - 60:
            return "ramadan-dusk"
        return "ramadan-dawn" if minute < sunrise + 30 else "ramadan-day"
    name = "eid" if now.kind.startswith("eid") else "hijjah"
    return name + ("-night" if dark else "")


def moon(p: QtGui.QPainter, centre: QtCore.QPointF, r: float, day: int, south: bool) -> None:
    """The moon as it is on this evening of the month: lit from the right until it is full, seen from the north."""
    turn = 2 * math.pi * (day + 0.4) / 29.53                # 0 is new, pi is full
    box = QtCore.QRectF(centre.x() - r, centre.y() - r, 2 * r, 2 * r)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QtGui.QColor(255, 255, 255, 22))
    p.drawEllipse(box)
    waxing = turn < math.pi
    right = waxing != south
    half = QtGui.QPainterPath()
    half.moveTo(centre.x(), box.top())
    half.arcTo(box, 90, -180 if right else 180)
    across = abs(math.cos(turn)) * r                        # the edge of the light is half an ellipse
    edge = QtGui.QPainterPath()
    edge.addEllipse(centre, across, r)
    lit = half.united(edge) if math.cos(turn) < 0 else half.subtracted(edge)
    p.setBrush(QtGui.QColor(GOLD))
    p.drawPath(lit)


def lantern(p: QtGui.QPainter, x: float, y: float, s: float, on: bool) -> None:
    p.save()
    p.translate(x, y)
    p.scale(s, s)
    if on:
        glow = QtGui.QRadialGradient(0, 34, 60)
        glow.setColorAt(0, QtGui.QColor(255, 207, 90, 150))
        glow.setColorAt(1, QtGui.QColor(255, 207, 90, 0))
        p.fillRect(QtCore.QRectF(-60, -26, 120, 120), glow)
    body, rim, flame = (("#f6b73c", "#7a4b12", "#fff1b8") if on else ("#3a5b6c", "#8ba4ae", "#4c6d7e"))
    p.setPen(QtGui.QPen(QtGui.QColor("#8fa6ad"), 2.5))
    p.drawLine(QtCore.QPointF(0, -12), QtCore.QPointF(0, 5))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QtGui.QColor(rim))
    cap = QtGui.QPainterPath(QtCore.QPointF(-12, 13))
    cap.quadTo(0, -6, 12, 13)
    p.drawPath(cap)
    p.drawPolygon(QtGui.QPolygonF([QtCore.QPointF(*q) for q in ((-13, 53), (13, 53), (9, 61), (-9, 61))]))
    p.setPen(QtGui.QPen(QtGui.QColor(rim), 2.6))
    p.setBrush(QtGui.QColor(body))
    p.drawPolygon(QtGui.QPolygonF([QtCore.QPointF(*q) for q in ((-14, 12), (14, 12), (19, 32), (12, 54), (-12, 54), (-19, 32))]))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QtGui.QColor(flame))
    light = QtGui.QPainterPath(QtCore.QPointF(0, 19))
    light.quadTo(10, 33, 0, 46)
    light.quadTo(-10, 33, 0, 19)
    p.drawPath(light)
    p.restore()


class HomeDay:
    """The page of a special day. Not a widget: FrontDoor draws it and passes on where it was touched."""

    def __init__(self, assets: Path):
        self.assets = Path(assets)
        self.words, self.lang, self.titles = load_words(assets, "en"), "en", {}
        self.now: Now | None = None
        self.scene, self.south, self.thanks = "", False, ""
        self.boxes: dict[str, QtCore.QRectF] = {}
        self.card = QtCore.QRectF()
        self._kept, self._key, self._art = None, None, {}
        self.life = Life(self.assets / "special-days" / "life")
        self.when: datetime | None = None            # the minute the line at the top says

    @property
    def on(self) -> bool:
        """Whether today has a page of its own; otherwise the home page is Harry's mark, as ever."""
        return self.now is not None and bool(self.now.kind or self.now.count) and self.art() is not None

    def art(self) -> QtGui.QPixmap | None:
        if self.scene not in self._art:
            picture = QtGui.QPixmap(str(self.assets / "special-days" / f"{self.scene}.webp")) if self.scene else QtGui.QPixmap()
            self._art = {self.scene: picture}              # one at a time: they are 9 MB each
        picture = self._art[self.scene]
        return None if picture.isNull() else picture

    def speak(self, lang: str, titles: dict | None = None) -> None:
        """[titles]: the names of the knowledge topics a day can lead to, in this language."""
        self.lang, self.words, self.titles = lang, load_words(self.assets, lang), titles or {}
        self._key = None

    def set(self, now: Now | None, when: datetime, times: dict, night: bool, south: bool = False) -> bool:
        """True if there is something new to draw."""
        scene = scene_for(now, when, times, night) if now is not None and (now.kind or now.count) else ""
        minute = when.replace(second=0, microsecond=0)      # the line at the top says the time
        if (now, scene, south, minute) == (self.now, self.scene, self.south, self.when):
            return False
        self.now, self.scene, self.south, self.when = now, scene, south, minute
        self.life.show(scene)
        return True

    @property
    def pale(self) -> bool:
        """Whether this picture's sky wants dark words."""
        return self.scene in ("ramadan-day", "eid", "hijjah")

    def buttons(self) -> list[tuple[str, str]]:
        """(what it does, what it says) for the foot of the page."""
        now, out = self.now, []
        if now.count == "breaking":
            out.append(("dua", self.words["dua"]))
        if now.taraweeh:
            out.append(("taraweeh", self.words["taraweeh_two"]))
        topic = TOPIC.get(now.kind)
        if topic and topic in self.titles and not out:
            out.append(("topic:" + topic, self.titles[topic]))
        return out

    # ---- drawing ----
    def paint(self, p: QtGui.QPainter, field: QtCore.QRect, ratio: float) -> None:
        key = (self.now, self.scene, self.south, self.when, self.lang, field.size().width(), field.size().height(), ratio, self.thanks)
        if key != self._key:
            self._key, self._kept = key, self._draw(field.size(), ratio)
        p.drawPixmap(field.topLeft(), self._kept)

    def laid(self, field: QtCore.QRect) -> tuple[float, float, float]:
        """(scale, left, top) of the picture on the screen. The foot of the picture is the foot of the screen: a shorter
        screen loses sky, never the ground."""
        art, w, h = self.art(), float(field.width()), float(field.height())
        k = max(w / art.width(), h / art.height())
        return k, field.left() + (w - art.width() * k) / 2, field.top() + h - art.height() * k

    def moving(self, field: QtCore.QRect, t: float) -> QtGui.QRegion:
        """The places on the screen that have to be painted again for what moves in the picture."""
        k, x, y = self.laid(field)
        out = QtGui.QRegion()
        for box in self.life.places(t):
            out += QtCore.QRectF(x + box.x() * k, y + box.y() * k, box.width() * k, box.height() * k).toAlignedRect()
        return out & QtGui.QRegion(field)

    def paint_life(self, p: QtGui.QPainter, field: QtCore.QRect, t: float) -> None:
        if not self.life.things:
            return
        k, x, y = self.laid(field)
        p.save()
        p.setClipRect(field, Qt.ClipOperation.IntersectClip)
        p.translate(x, y)
        p.scale(k, k)
        self.life.paint(p, t)
        p.restore()

    def paint_mark(self, p: QtGui.QPainter, field: QtCore.QRect, frame: QtGui.QPixmap) -> None:
        """Harry's mark, on its own card, turning over as it always does. The night film is drawn on black."""
        box = self.card.translated(field.topLeft().x(), field.topLeft().y())
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QtGui.QPainter.RenderHint.SmoothPixmapTransform)
        dark = palette().dark
        p.setPen(QtGui.QPen(QtGui.QColor("#8a6a3a"), 2) if dark else Qt.PenStyle.NoPen)
        p.setBrush(QtGui.QColor("#000000" if dark else CREAM))
        p.drawRoundedRect(box, box.height() * .12, box.height() * .12)
        if not frame.isNull():
            k, pad = frame.width() / 1920.0, box.height() * .06
            source = QtCore.QRectF(MARK.x() * k, MARK.y() * k, MARK.width() * k, MARK.height() * k)
            p.drawPixmap(box.adjusted(pad, pad, -pad, -pad), frame, source)

    def _line(self, p, box, text, px, colour, bold=True, shade=None, red=None) -> None:
        text = rightly(text)
        font = QtGui.QFont(Fonts.for_panel(text))
        font.setBold(bold)
        while px > 12:
            font.setPixelSize(int(px))
            if QtGui.QFontMetricsF(font).horizontalAdvance(text) <= box.width():
                break
            px -= 2
        p.setFont(font)
        flags = int(Qt.AlignmentFlag.AlignCenter)
        if red is not None:                             # the date line, whose time is its own colour
            if shade:
                draw_day_line(p, box.translated(0, max(1.5, px * .035)), text, font, shade)
            draw_day_line(p, box, text, font, colour, red)
            return
        if shade:
            p.setPen(QtGui.QColor(shade))
            p.drawText(box.translated(0, max(1.5, px * .035)), flags, text)
        p.setPen(QtGui.QColor(colour))
        p.drawText(box, flags, text)

    def _draw(self, size: QtCore.QSize, ratio: float) -> QtGui.QPixmap:
        out = QtGui.QPixmap(round(size.width() * ratio), round(size.height() * ratio))
        out.setDevicePixelRatio(ratio)
        w, h = float(size.width()), float(size.height())
        art = self.art()
        k, left, top = self.laid(QtCore.QRect(QtCore.QPoint(0, 0), size))
        p = QtGui.QPainter(out)
        for hint in (QtGui.QPainter.RenderHint.Antialiasing, QtGui.QPainter.RenderHint.TextAntialiasing,
                     QtGui.QPainter.RenderHint.SmoothPixmapTransform):
            p.setRenderHint(hint)
        p.drawPixmap(QtCore.QRectF(left, top, art.width() * k, art.height() * k), art, QtCore.QRectF(art.rect()))
        s = min(w / WIDE, h / 962.0)                        # the size of everything written or hung
        now, light = self.now, not self.pale
        ink, shade = (("#ffffff", QtGui.QColor(0, 0, 0, 90)) if light else (INK, None))
        ramadan = now.kind == "ramadan" or (now.count == "breaking" and not now.kind)
        if ramadan:
            self._lanterns(p, w, s, now.hijri[2])
        elif now.kind.startswith("eid"):
            self._flags(p, w, s)
        if light:
            x = w * (.065 if self.lang in RTL else .935)
            if self.scene == "eid-night":                   # there are balloons at both sides: beside the words instead
                x = w * (.25 if self.lang in RTL else .785)
            moon(p, QtCore.QPointF(x, 226 * s), 44 * s, now.hijri[2], self.south)
        up = 78 * s if self.scene.startswith("hijjah") else 0.0   # nothing hangs above them there, and there are hills below
        self._line(p, QtCore.QRectF(w * .14, 141 * s - up, w * .72, 56 * s), say_day(self.words, now.hijri, self.when),
                   44 * s, GOLD if light else INK, shade=shade, red=TIME_RED)
        self._line(p, QtCore.QRectF(w * .11, 196 * s - up, w * .78, 128 * s), big_words(self.words, now), 96 * s, ink, shade=shade)
        # The foot: what can be opened, in the middle; the mark, on the side the page ends.
        ground = GROUND * k
        tall = 158 * s
        side = tall * MARK.width() / MARK.height()
        gap = 20 * s
        self.card = QtCore.QRectF(gap if self.lang in RTL else w - side - gap, h - tall - gap, side, tall)
        said, self.boxes = self.buttons(), {}
        high, wide = 78 * s, 560 * s
        across = len(said) * wide + (len(said) - 1) * 24 * s
        x = (w - across) / 2
        for what, text in (said[::-1] if self.lang in RTL else said):
            box = QtCore.QRectF(x, h - max(high + 26 * s, ground * .56 + high / 2), wide, high)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QtGui.QColor(0, 0, 0, 60))
            p.drawRoundedRect(box.translated(0, 4 * s), high * .28, high * .28)
            p.setBrush(QtGui.QColor(CREAM))
            p.drawRoundedRect(box, high * .28, high * .28)
            self._line(p, box.adjusted(18 * s, 0, -18 * s, 0), text, 34 * s, INK)
            self.boxes[what] = box
            x += wide + 24 * s
        if self.thanks:                                     # whose words are on the mat: always here
            box = QtCore.QRectF(w * .62 if self.lang in RTL else 24 * s, h - 40 * s, w * .36, 30 * s)
            font = QtGui.QFont(Fonts.for_text(self.thanks))
            font.setPixelSize(max(11, int(21 * s)))
            p.setFont(font)
            if not light:                                   # a pale sky can have dark trees at its foot
                wide = QtGui.QFontMetricsF(font).horizontalAdvance(self.thanks) + 20 * s
                plate = QtCore.QRectF(box.right() - wide + 10 * s if self.lang in RTL else box.left() - 10 * s, box.top(),
                                      wide, box.height())
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QtGui.QColor(253, 248, 236, 205))
                p.drawRoundedRect(plate, plate.height() * .3, plate.height() * .3)
            p.setPen(QtGui.QColor(CREAM if light else INK))
            p.drawText(box, int(Qt.AlignmentFlag.AlignVCenter | (Qt.AlignmentFlag.AlignRight if self.lang in RTL
                                                                 else Qt.AlignmentFlag.AlignLeft)), self.thanks)
        p.end()
        return out

    def _hang(self, w: float, sag: float, each: int):
        """Points along two cords hung from the top, from the side the page is read from."""
        for n in range(2 * each):
            t = (n % each + .5) / each
            x = (n // each + t) * w / 2
            yield (w - x if self.lang in RTL else x), 4 * sag * t * (1 - t)

    def _cord(self, p, w, sag, colour, width) -> None:
        p.setPen(QtGui.QPen(QtGui.QColor(colour), width))
        p.setBrush(Qt.BrushStyle.NoBrush)
        for side in (0, 1):
            path = QtGui.QPainterPath(QtCore.QPointF(side * w / 2, 0))
            path.quadTo((side + .5) * w / 2, 2 * sag, (side + 1) * w / 2, 0)
            p.drawPath(path)

    def _lanterns(self, p, w, s, day) -> None:
        self._cord(p, w, 66 * s, "#9fb4b8", 2.6 * s)
        for n, (x, y) in enumerate(self._hang(w, 66 * s, MONTHS_ON // 2)):
            lantern(p, x, y + 12 * s, .82 * s, n < day)

    def _flags(self, p, w, s) -> None:
        self._cord(p, w, 74 * s, "#8a6a3e", 2.6 * s)
        colours = ("#d95b43", "#2a9d8f", "#f2b134", "#3f7cc4")
        p.setPen(Qt.PenStyle.NoPen)
        for n, (x, y) in enumerate(self._hang(w, 74 * s, 14)):
            p.setBrush(QtGui.QColor(colours[n % 4]))
            p.drawPolygon(QtGui.QPolygonF([QtCore.QPointF(x - 25 * s, y - 1), QtCore.QPointF(x + 25 * s, y - 1),
                                           QtCore.QPointF(x, y + 54 * s)]))

    def touched(self, at: QtCore.QPointF) -> str:
        """What was pressed, or "" for anywhere else, which goes in as it always has."""
        for what, box in self.boxes.items():
            if box.adjusted(-10, -10, 10, 10).contains(at):
                return what
        return ""
