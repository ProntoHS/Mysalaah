#!/usr/bin/env python3
"""Measure the mat's own text, in the mat's own fonts, on the mat.

    cd ~/salaah-pi          # wherever the app lives
    QT_QPA_PLATFORM=offscreen python3 measure-on-the-mat.py

WHY THIS AND NOT A SCREENSHOT. The hardware workstream's Response 14 made the point that
`fc-match sans` "does not measure a rendered label or establish which fallback supplies every
glyph", and that is right -- it names a generic match, not what Qt resolves for a particular
widget in a particular script. A screenshot answers the opposite half: you can see clipping
but you cannot see by how much, or in the nine languages nobody is looking at.

So this does both. It builds the real screens with the real packs at the mat's real size,
asks each widget WHAT FONT QT ACTUALLY GAVE IT, measures what the layout wants against what
it has, and saves a picture of each one.

It runs OFFSCREEN. It does not touch the running app, does not take over the display, and
changes nothing: it writes pictures and a report into ~/salaah-measure/ and nothing else.
The mat can be in use while it runs.
"""
import json
import os
import re
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

HERE = Path(__file__).resolve().parent
for root in (HERE, HERE.parent, Path.cwd()):
    if (root / "salaah" / "__init__.py").is_file():
        sys.path.insert(0, str(root))
        ASSETS = root / "assets"
        break
else:
    sys.exit("run this from inside the salaah-pi folder (the one holding salaah/ and assets/)")

OUT = Path.home() / "salaah-measure"
OUT.mkdir(parents=True, exist_ok=True)

from salaah.qt import API, QtGui, QtWidgets                        # noqa: E402
from salaah.content import load, available_packs                   # noqa: E402
from salaah.settings import Settings                               # noqa: E402
from salaah.ui import MainWindow                                   # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


def settle(times: int = 6) -> None:
    for _ in range(times):
        APP.processEvents()


def face_of(widget) -> str:
    """What Qt REALLY draws this widget in -- not what it was asked for."""
    return QtGui.QFontInfo(widget.font()).family()


def faces_rendering(text: str, font) -> list:
    """The faces that ACTUALLY draw this text, read off the laid-out glyph runs.

    `[hardware 15]` "If a font is inferred from fallback order, label it as inferred unless
    the rendered text run identifies it." This is the rendered text run identifying it. Qt
    lays the string out, splits it into runs, and each run carries the raw font that will
    draw its glyphs -- so a fallback stepping in for a script it was not asked about shows up
    by name, as a measurement rather than a deduction.
    """
    if not text.strip():
        return []
    layout = QtGui.QTextLayout(text, font)
    layout.beginLayout()
    line = layout.createLine()
    if not line.isValid():
        layout.endLayout()
        return []
    line.setLineWidth(1 << 20)
    layout.endLayout()
    seen = []
    for run in layout.glyphRuns():
        raw = run.rawFont()
        if raw.isValid() and raw.familyName() not in seen:
            seen.append(raw.familyName())
    return seen


def strip_markup(text: str) -> str:
    """The strip's labels are rich text; the glyphs are what is between the tags."""
    return re.sub(r"<[^>]+>", " ", text)


report = {
    "qt": {"api": API, "qt": QtGui.QFontDatabase and
           __import__("salaah.qt", fromlist=["QtCore"]).QtCore.qVersion()},
    "default_font_asked": QtWidgets.QApplication.font().family(),
    "default_font_resolved": QtGui.QFontInfo(QtWidgets.QApplication.font()).family(),
    "languages": {},
}
print(f"Qt {report['qt']['qt']} via {API}")
print(f"default font: asked {report['default_font_asked']!r}, "
      f"resolved {report['default_font_resolved']!r}\n")

# WHICH FACE SUPPLIES EACH SCRIPT -- the hardware workstream's exact question, and the one
# fc-match cannot answer. QRawFont.fromFont resolves the font Qt would really use for a
# writing system, following the fallback chain rather than reporting what was asked for.
# Asking the widget is not enough: the strip's labels are rich text, so the widget's own
# font says nothing about the face a particular script inside it is drawn in.
# Said carefully: this is the DEFAULT font's fallback chain, which is what Latin, Cyrillic
# and anything the app does not name explicitly are drawn in. The app loads Amiri, Noto Naskh
# and the subset Noto faces itself and names them for Arabic and the Indic scripts, so an
# Arabic LABEL may well use one of those rather than what this line reports. The value here
# is in what it reveals about everything NOT named -- which is most of the interface.
print("what the default font falls back to, per script (not what the app names explicitly):")
scripts = {}
_default = QtWidgets.QApplication.font()
for system in ("Latin", "Arabic", "Cyrillic", "Devanagari", "Bengali", "SimplifiedChinese"):
    try:
        raw = QtGui.QRawFont.fromFont(
            _default, getattr(QtGui.QFontDatabase.WritingSystem, system))
        scripts[system] = raw.familyName() if raw.isValid() else "(nothing resolved)"
    except Exception as trouble:                                   # pragma: no cover
        scripts[system] = f"(could not ask: {trouble})"
    print(f"  {system:18s} {scripts[system]}")
report["scripts_default_fallback"] = scripts
print()

CONTENT = load(ASSETS)
PACKS = available_packs(ASSETS)
PLACE = "Kingston upon Thames"          # a real place with a real mosque, and a long name

print(f"{'lang':5s} {'face drawn in':22s} {'strip needs':>11s} {'has':>6s} {'slack':>6s}  verdict")
print("-" * 72)

for lang in sorted(PACKS):
    row = {}
    try:
        win = MainWindow(CONTENT, PACKS,
                         Settings(theme="dark", recitation=True, place=PLACE, lang=lang),
                         scale=1.0, save_settings=False, aspect=None, side=False)
        win.resize(1920, 1200)          # the mat's own main screen
        win.show()
        settle()
        win.tick()
        settle()
        win.open_corner("knowledge")
        settle()

        strip = None
        for child in win.findChildren(QtWidgets.QWidget):
            if child.objectName() in ("banner", "bar") and child.isVisible():
                strip = child
                break
        if strip is None or strip.layout() is None:
            row["error"] = "no strip found on this screen"
        else:
            needs = strip.layout().minimumSize().width()
            has = strip.width()
            row.update(strip_needs=needs, strip_has=has, slack=has - needs,
                       face=face_of(strip))
            # The font each visible label on the strip really got, which is the part
            # fc-match cannot tell you.
            drawn = {}
            for label in strip.findChildren(QtWidgets.QLabel):
                if not label.isVisible():
                    continue
                words = strip_markup(label.text()).strip()
                for face in faces_rendering(words, label.font()):
                    drawn.setdefault(face, []).append(words[:24])
            row["faces_rendering_the_text"] = {k: v[:3] for k, v in drawn.items()}
            verdict = "FITS" if has - needs > 40 else (
                      "tight" if has - needs > 0 else "OVERFLOWS")
            print(f"{lang:5s} {row['face'][:22]:22s} {needs:11d} {has:6d} "
                  f"{has - needs:6d}  {verdict}")
            win.grab().save(str(OUT / f"strip-{lang}.png"))
        win.hide()
        win.deleteLater()
        settle()
    except Exception as trouble:                                   # pragma: no cover
        row["error"] = f"{type(trouble).__name__}: {trouble}"
        print(f"{lang:5s} could not be measured: {row['error']}")
    report["languages"][lang] = row

# Read AFTER the windows are built, because that is when the app loads its own faces --
# asked before, this is empty and says nothing.
from salaah.render import Fonts                                    # noqa: E402
report["scripts_the_app_names"] = dict(Fonts.scripts)
report["english_family_the_app_uses"] = Fonts.english_family
print("\nthe faces the app loads and names itself:")
for script, family in sorted(report["scripts_the_app_names"].items()) or [("(none)", "")]:
    print(f"  {script:18s} {family}")
print(f"  {'everything else':18s} {Fonts.english_family}")

# --- the side screen, in portrait ------------------------------------------------------------
#
# `[hardware 15]` "Inspect the separate left portrait menu at its normal 270 rotation and
# scale. The offscreen landscape pass cannot verify this display." That is right, and this
# does not pretend otherwise: what follows renders the side window at 1080x1920, which is its
# own pixel size, and CANNOT show what the compositor does with rotation or scaling on the
# glass. It is here so the pictures exist to compare against the real thing, not instead of
# looking at the real thing.
print("\nthe side screen, rendered at 1080x1920 -- a picture only, see below:")
side_report = {}
try:
    win = MainWindow(CONTENT, PACKS,
                     Settings(theme="dark", recitation=True, place=PLACE, lang="en"),
                     scale=1.0, save_settings=False, aspect=None, side=True)
    win.resize(1920, 1200)
    win.show()
    settle()
    win.tick()
    settle()
    side = getattr(win, "side", None)
    if side is None:
        side_report = {"error": "no side window was built"}
        print("  no side window was built")
    else:
        side.resize(1080, 1920)
        side.show()
        settle(8)
        side.grab().save(str(OUT / "side-en.png"))
        # THIS SCREEN PAINTS ITS OWN TEXT. It has no text widgets to ask -- checked, not
        # assumed: findChildren turns up nothing carrying a string. So the per-run faces
        # that the strip reports CANNOT be read off it the same way, and no figure is
        # offered here rather than a misleading one.
        side_report = {"size": [side.width(), side.height()],
                       "faces": "not readable: this screen paints its text rather than "
                                "using text widgets, so there are no runs to interrogate",
                       "picture": "side-en.png"}
        print(f"  {side.width()}x{side.height()}, saved as side-en.png")
        print("  faces NOT reported: this screen paints its own text, so there are no")
        print("  widgets to ask. The picture is for comparing against the glass.")
    win.hide()
    settle()
except Exception as trouble:                                       # pragma: no cover
    side_report = {"error": f"{type(trouble).__name__}: {trouble}"}
    print(f"  could not be rendered: {side_report['error']}")

report["side_screen"] = side_report
report["note"] = ("Offscreen renders at the panels' own pixel sizes. Rotation, compositor "
                  "scaling and what is actually visible on the glass are NOT covered.")

(OUT / "measurements.json").write_text(json.dumps(report, indent=2, ensure_ascii=False),
                                       encoding="utf-8")
print(f"\npictures and measurements.json in {OUT}")
print("send that folder back -- it is the first real evidence of what the mat draws.")
