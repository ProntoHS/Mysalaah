"""Run once (2.99): lay the new six-kalimas pack into assets/content/topics/kalima.

  films/01.gif, 01-rtl.gif       the menu film (and its mirror, for ar and ur)
  menu/taps.json, menu/labels/   tap areas and the ten-language names
  pages/1.png .. 6.png           each kalima's frame with the Arabic RUBBED OUT: the Arabic is
                                 drawn live (so each word can turn red as it is said), the
                                 translation goes in the band under the divider.
Usage: build_kalima_menu.py <unzipped pack folder> <repo root>
"""
import json, shutil, sys
from pathlib import Path
from PIL import Image

pack, root = Path(sys.argv[1]), Path(sys.argv[2])
out = root / "assets" / "content" / "topics" / "kalima"
NAMES = ["tayyabah", "shahadat", "tamjeed", "tawheed", "istighfar", "radd-e-kufr"]
FILES = ["kalima 1 tayyabah.png", "kalima 2 shahadat.png", "kalima 3 tamjeed.png",
         "kalima 4 tawheed.png", "kalima 5 istighfar.png", "kalima 6 radd-e-kufr.png"]
# the Arabic lives inside this box (measured on all six); the number (top left) and the
# divider (from y 405) are left alone
ERASE = (110, 30, 1240, 402)

for old in ("colour", "light", "dark"):
    shutil.rmtree(out / old, ignore_errors=True)
(out / "six-kalimas.json").unlink(missing_ok=True)

(out / "films").mkdir(parents=True, exist_ok=True)
shutil.copy(pack / "six kalimas.gif", out / "films" / "01.gif")
shutil.copy(pack / "six kalimas rtl.gif", out / "films" / "01-rtl.gif")

menu = out / "menu"
(menu / "labels").mkdir(parents=True, exist_ok=True)
for f in (pack / "labels").glob("*.png"):
    shutil.copy(f, menu / "labels" / f.name)
taps = json.loads((pack / "tap areas.json").read_text(encoding="utf-8"))
taps["order"] = NAMES
(menu / "taps.json").write_text(json.dumps(taps, indent=1), encoding="utf-8")

(out / "pages").mkdir(exist_ok=True)
for n, f in enumerate(FILES, 1):
    im = Image.open(pack / f).convert("RGB")
    ground = im.getpixel((640, 500))
    x0, y0, x1, y1 = ERASE
    im.paste(ground, (x0, y0, x1, y1))
    im.save(out / "pages" / f"{n}.png", optimize=False)
print("laid", len(FILES), "pages,", len(list((menu / 'labels').glob('*.png'))), "labels")
