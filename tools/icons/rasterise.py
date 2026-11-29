"""Turn Harry's icon SVGs into the PNGs the mat ships.

Harry sends these a set at a time, one zip per theme, drawn the same way each time:

  28 November 2026, three sets of eight compass needles: "the side screen is looking a little
  too simple. i have included 3 zips, 1 for each theme."
  28 November 2026, three sets of three trophies: "i have included 3 zips of trophy icons.
  place them to the left of the times."

ONE TOOL FOR BOTH SETS, not a copy of it per set. The awkward part of this job is not the
rendering, it is `no_backdrop` below -- a lesson that cost a near-miss at 2.62 -- and a second
copy of that reasoning is a second place for it to be got wrong. What differs between sets is
a folder name and a list of names, so that is all SETS holds.

WHY PNGs AND NOT THE SVGs THEMSELVES. Qt can draw SVG perfectly well -- QtSvg is right there --
but this app has never imported that module, and PyQt6 on the mat was installed with pip. Adding
a Qt module the running mat has never loaded, from a container that cannot test the running mat,
is the exact shape of the Wayland slider problem: it worked everywhere I could try it and was
wrong on the only screen that mattered, for two releases. Small PNGs cost tens of KB and carry
no such risk.

Run from the repository root:

    python3 tools/icons/rasterise.py <set> <folder-of-svgs> <theme>

where set is compass or trophy and theme is light, dark or colour. Idempotent: run it again
and it writes the same bytes.
"""
import re
import sys
from pathlib import Path

#: Drawn at 1024 in the SVG; the panel gives a compass box about 500 across on a 1080-wide
#: screen, so 512 is one clean halving with room to be scaled down smoothly rather than up.
#: The trophies are drawn far smaller than that and are rasterised at the same size anyway --
#: one size for one tool, and 10KB each is not worth a second code path.
SIDE = 512

THEMES = ("light", "dark", "colour")

#: What each set is called on disk and what is in it. The names are what `find` matches on,
#: and they are also what the app asks for: assets/children/<folder>/<theme>/<name>.png.
SETS = {
    "compass": ("compass", ("n", "ne", "e", "se", "s", "sw", "w", "nw")),
    "trophy":  ("trophy",  ("1", "2", "3")),
}


def find(folder: Path, name: str) -> Path:
    """The SVG for one name, whatever suffix the set happens to use.

    The sets name their files differently -- direction_n.svg, direction_n_white.svg,
    direction_n_coloured.svg; trophy_1.svg, trophy_1_white_on_black.svg -- so this matches on
    the part after the first underscore rather than on a spelling, and refuses rather than
    guesses if that turns out to be ambiguous.
    """
    found = [p for p in sorted(folder.glob("*.svg"))
             if p.stem.split("_")[1:2] == [name]]
    if len(found) != 1:
        raise SystemExit(f"{folder}: expected one svg for {name!r}, found {found}")
    return found[0]


#: The backdrop every one of Harry's SVGs opens with: a rect the full size of the canvas,
#: white in the black-and-white set and black in the other two.
BACKDROP = re.compile(r'<rect\s+width="(\d+)"\s+height="(\d+)"\s+fill="[^"]*"\s*/>')


def no_backdrop(svg: str) -> str:
    """The same drawing with its full-canvas background rect taken out.

    THIS IS THE WHOLE REASON THIS FUNCTION EXISTS, and it is written down because the first
    version of this script did not have it and the reasoning that left it out was wrong on
    the page rather than wrong in principle.

    What was written here at 2.62 was: "Every one of them is flat line art over an opaque
    background -- the SVGs all start with a full-size rect, so nothing is see-through." That
    is a true sentence about the files. It was used to decide the PNGs could be flattened to
    a palette, which is about SD card space, and the question it never asked is what the box
    UNDERNEATH is painting. A DirectionBox fills itself soft grey when it is pressed and when
    it is the right answer; an opaque icon then lands on that fill as a hard-edged white or
    black square inside a rounded, coloured box. Rendered and looked at, it was unmistakable.

    Taking the rect out of the markup rather than keying the colour out of the pixels is the
    difference between an exact result and an approximate one: a flood fill from the edge
    would leave a pale fringe everywhere the outer ring is antialiased, and on the light set
    it could not tell the white backdrop from the white INSIDE the circle, which is drawing
    and must stay.
    """
    out, found = BACKDROP.subn("", svg, count=1)
    if found != 1:
        raise SystemExit(
            "expected exactly one full-canvas <rect> backdrop to remove, found "
            f"{found}. The set has been redrawn in a shape this does not know; look at the "
            "markup rather than letting an opaque square ship.")
    return out


def shrink(where: Path) -> None:
    """Re-save as a palette PNG, keeping what is see-through see-through.

    Qt writes these as 32-bit RGBA at about 40KB each, which is 1MB for twenty-four icons on
    an SD card. They are flat line art using at most a couple of hundred colours between the
    ink, the fill and the antialiasing, so a palette PNG is the same picture much smaller.

    FASTOCTREE RATHER THAN MEDIANCUT, which is not a detail: MEDIANCUT has no idea what an
    alpha channel is and quietly drops it, which would put back the opaque square this
    script now goes to the trouble of removing. The assertion below is there because that
    failure is invisible until somebody presses a box.
    """
    from PIL import Image
    with Image.open(where) as image:
        rgba = image.convert("RGBA")
        before = rgba.getchannel("A").getextrema()
        small = rgba.quantize(colors=256, method=Image.Quantize.FASTOCTREE)
        after = small.convert("RGBA").getchannel("A").getextrema()
        if before[0] == 0 and after[0] != 0:
            raise SystemExit(f"{where}: quantising threw the transparency away")
        small.save(where, "PNG", optimize=True)


def main(argv: list[str]) -> int:
    if len(argv) != 4 or argv[1] not in SETS or argv[3] not in THEMES:
        print(__doc__)
        return 2
    where, names = SETS[argv[1]]
    folder, theme = Path(argv[2]), argv[3]
    from PyQt6.QtCore import QByteArray, QSize, Qt
    from PyQt6.QtGui import QImage, QPainter, QGuiApplication
    from PyQt6.QtSvg import QSvgRenderer
    app = QGuiApplication.instance() or QGuiApplication([])     # noqa: F841 - needed by QImage
    out = Path("assets/children") / where / theme
    out.mkdir(parents=True, exist_ok=True)
    for point in names:
        svg = find(folder, point)
        markup = no_backdrop(svg.read_text(encoding="utf-8"))
        image = QImage(QSize(SIDE, SIDE), QImage.Format.Format_ARGB32)
        image.fill(Qt.GlobalColor.transparent)
        painter = QPainter(image)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        QSvgRenderer(QByteArray(markup.encode("utf-8"))).render(painter)
        painter.end()
        where = out / f"{point}.png"
        if not image.save(str(where), "PNG"):
            raise SystemExit(f"could not write {where}")
        shrink(where)
        print(f"  {svg.name:30s} -> {where}  {where.stat().st_size:,} bytes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
