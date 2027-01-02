#!/usr/bin/env python3
"""The light on the front, on from the first seconds after power instead of when the app arrives.

    python3 salaah/early_light.py look          how it is now. Changes nothing
    sudo python3 salaah/early_light.py on       once on each mat. Then it is so from the next start
    sudo python3 salaah/early_light.py undo     takes it away again

One line in the Pi's own start-up file, read before Linux is: gpio=27=op,dh. Nothing is running yet at that
moment, so nothing in the app could do it. From there run.sh and the app carry on as they did: the light stays
lit until the mat sleeps or is switched off. It uses nothing but Python itself and imports nothing of ours.
"""
import glob
import os
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(os.environ.get("EARLY_LIGHT_ROOT", "/"))        # somewhere else only when it is being tested
PIN = 27                                                    # LED_PIN in power.py, header pin 13
LINE = f"gpio={PIN}=op,dh"
NOTE = "# MySalaah: the light on the front, on as soon as there is power (salaah/early_light.py)"
KEPT = "config.before-early-light.txt"


def config():
    """Bookworm and later keep it in /boot/firmware. Before that it was in /boot."""
    for name in ("boot/firmware/config.txt", "boot/config.txt"):
        if (ROOT / name).is_file():
            return ROOT / name
    return None


def pins(words):
    found = set()
    for part in words.split(","):
        ends = part.strip().split("-")
        if all(e.isdigit() for e in ends) and len(ends) in (1, 2):
            found.update(range(int(ends[0]), int(ends[-1]) + 1))
    return found


def settings(text):
    """(section, line) for every line that says something. Everything before a [section] is for every Pi."""
    section = "all"
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].strip()
        if re.fullmatch(r"\[.+\]", line):
            section = line[1:-1].strip().lower()
        elif line:
            yield section, line


def about_the_pin(text):
    """Every line about our pin, whoever wrote it, in order."""
    found = []
    for section, line in settings(text):
        m = re.fullmatch(r"gpio\s*=\s*([\d,\s-]+)=(.*)", line)
        if (m and PIN in pins(m[1])) or re.match(rf"(dtoverlay|dtparam)=.*gpio\w*=(gpio)?{PIN}\b", line):
            found.append((section, line.replace(" ", "")))
    return found


def is_on(text):
    ours = [line for section, line in about_the_pin(text) if section == "all" and line.startswith("gpio=")]
    return bool(ours) and ours[-1].endswith("=op,dh")


def others(text):
    return [line for _section, line in about_the_pin(text) if line != LINE]


def put(path, text):
    """Whole or not at all: a start-up file cut short is a mat that does not start."""
    new = path.with_suffix(".new")
    with open(new, "w", encoding="utf-8", newline="") as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())
    os.replace(new, path)
    os.sync()


def read(path):
    with open(path, encoding="utf-8", newline="") as f:
        return f.read()


def look():
    path = config()
    if path is None:
        print("The Pi's start-up file was not found.")
        return 1
    text = read(path)
    print("The light comes on as soon as there is power." if is_on(text) else "The light waits for the app.")
    for line in others(text):
        print(f"  something else in {path} is about GPIO {PIN}: {line}")
    for name in sorted(glob.glob(str(ROOT / "etc/systemd/system/*.service"))):
        try:
            with open(name, encoding="utf-8", errors="replace") as f:
                said = [line.strip() for line in f if re.search(rf"\b(pinctrl|raspi-gpio)\s+set\s+{PIN}\b", line)]
        except OSError:
            continue
        for line in said:
            print(f"  {os.path.basename(name)} drives it too: {line}")
    return 0


def on():
    path = config()
    if path is None:
        print("The Pi's start-up file was not found, so nothing was changed.")
        return 1
    text = read(path)
    if is_on(text):
        print("It is there already. Nothing was changed.")
        return 0
    if others(text):
        print(f"Something else there is about GPIO {PIN}, so nothing was changed: {'; '.join(others(text))}")
        return 1
    end = "\r\n" if "\r\n" in text else "\n"
    if not (path.parent / KEPT).exists():
        shutil.copyfile(path, path.parent / KEPT)
    # [all] FIRST, because the file may end inside a section for some other Pi.
    put(path, text + ("" if not text or text.endswith("\n") else end) + end.join(["", "[all]", NOTE, LINE, ""]))
    print("Done. From the next start the light comes on as soon as there is power.")
    return 0


def undo():
    path = config()
    text = read(path) if path else ""
    left = re.sub(rf"(\r?\n)?\[all\]\r?\n{re.escape(NOTE)}\r?\n{re.escape(LINE)}(\r?\n|$)", "", text)
    if left == text:
        print("It was not put there by this, so nothing was changed.")
        return 0
    put(path, left)
    print("Taken away again. From the next start the light waits for the app.")
    return 0


def main(words):
    todo = {"look": look, "on": on, "undo": undo}.get(words[0] if len(words) == 1 else "")
    if todo is None:
        print(__doc__)
        return 2
    try:
        return todo()
    except PermissionError:
        print("It needs sudo in front. Nothing was changed.")
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
