"""The 99 names, one after another in one recording, and where each of them is in it.

    python3 tools/story/build_names.py RECORDINGS/ assets/content/topics/names/said [LEAVE_OUT ...]

Needs numpy and ffmpeg, and is run on a computer, never on the mat. RECORDINGS holds files named by the names they
have, "1-20.mp3", "21-40.mp3" ..., with a silence after each name; and "name 41.mp3" for one that was made again, which
takes the place of the one in its group. LEAVE_OUT are the numbers of names that are not to be said for now: their cards
open in silence. It writes said.mp3 and said.json.

ONE RECORDING FROM THE FIRST NAME TO THE LAST, which Story mode plays straight through, so that the sound never stops and starts
between two names. said.json has the place of each name for a tap ("names": some quiet, and then the name) and when each has its turn
in Story mode ("turns": the moment its card opens).

"opening en.mp3" is the saying that Story mode begins with, in English: it is made as loud as the names and written beside them
as opening-en.mp3, not a moment longer or shorter, because story.json says when each of its words is said.
"""
import json
import re
import subprocess
import sys
from pathlib import Path

import numpy as np

RATE, NAMES = 44100, 99
LEAD, TAIL = .06, .16           # seconds of the recording itself kept before a name and after it
GAP = 1.                        # seconds from the end of one name to the beginning of the next. Harry, 1 January 2027: "1 second gap"
BEFORE = .75                    # seconds of that quiet a name said by itself begins with. A SCREEN'S LOUDSPEAKERS TAKE A MOMENT TO WAKE,
                                # and with .35 they missed the first sound: Al-Malik was heard as "l-Malik"
CARD = .35                      # seconds before a name that its card opens
UNSAID = 1.5                    # seconds a card has that opens in silence
LOUD = -19.                     # dB of the voiced part of every name


def read(path):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-af", "highpass=f=70", "-f", "f32le", "-ac", "1", "-ar", str(RATE), "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32).copy()


def level(x):
    """How loud every hundredth of a second is, in dB."""
    return 20 * np.log10(np.sqrt(np.convolve(x ** 2, np.ones(1764) / 1764, "same")[::RATE // 100]) + 1e-9)


def cut(x, gap=.25):
    """[start, end] of each thing said, in hundredths."""
    e = level(x)
    on, parts, start = e > np.percentile(e, 95) - 30, [], None
    for i, loud in enumerate([*on, False]):
        if loud and start is None:
            start = i
        elif not loud and start is not None:
            if parts and start - parts[-1][1] < gap * 100:
                parts[-1][1] = i
            else:
                parts.append([start, i])
            start = None
    return [p for p in parts if p[1] - p[0] > 12]


def one(x, a, b):
    """A name by itself, level with the others."""
    lead, tail = round(LEAD * RATE), round(TAIL * RATE)
    x = np.concatenate([np.zeros(lead, np.float32), x, np.zeros(tail, np.float32)])     # so that there is always that much of it
    s, t = a * RATE // 100, b * RATE // 100 + lead + tail
    y, e = x[s:t].copy(), level(x[s:t])
    y *= 10 ** ((LOUD - 10 * np.log10(np.mean(10 ** (e[e > e.max() - 20] / 10)))) / 20)
    y[:lead // 2] *= np.linspace(0, 1, lead // 2)
    y[-tail // 2:] *= np.linspace(1, 0, len(y[-tail // 2:]))
    return y.astype(np.float32)


def write(path, x):
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "f32le", "-ar", str(RATE), "-ac", "1", "-i", "-", "-af", "alimiter=limit=0.89:level=false",
                    "-c:a", "libmp3lame", "-b:a", "96k", str(path)], input=x.astype(np.float32).tobytes(), check=True)


def main(folder, target, *out):
    said, silent, target = {}, {int(n) for n in out}, Path(target)
    for f in sorted(Path(folder).glob("opening ??.mp3")):
        x = read(f)
        e = level(x)
        write(target.with_name(f"{f.stem.replace(' ', '-')}.mp3"), x * 10 ** ((LOUD - 10 * np.log10(np.mean(10 ** (e[e > e.max() - 20] / 10)))) / 20))
    for f in sorted(Path(folder).glob("[0-9n]*.mp3"), key=lambda f: f.stem.startswith("name ")):  # the single ones last
        x, parts = read(f), None
        group, alone = re.fullmatch(r"(\d+)-(\d+)", f.stem), re.fullmatch(r"name (\d+)", f.stem)
        if not group and not alone:
            sys.exit(f"{f.name}: which names is this?")
        first, last = (int(group[1]), int(group[2])) if group else (int(alone[1]),) * 2
        parts = cut(x)
        if len(parts) != last - first + 1:
            sys.exit(f"{f.name}: {len(parts)} names heard, and there should be {last - first + 1}")
        for n, (a, b) in enumerate(parts, first):
            said[n] = one(x, a, b)
    missing = set(range(1, NAMES + 1)) - set(said) - silent
    if missing:
        sys.exit(f"nothing for {sorted(missing)}")
    quiet = np.zeros(round((GAP - LEAD - TAIL) * RATE), np.float32)
    pieces, places, turns, t = [np.zeros(round(BEFORE * RATE), np.float32)], [], [], round(BEFORE * RATE)
    for n in range(1, NAMES + 1):
        turns.append(round(t / RATE + LEAD - CARD, 3))
        if n in silent:
            places.append(None)
            new = [np.zeros(round(UNSAID * RATE), np.float32)]
        else:
            places.append([round(t / RATE - BEFORE, 3), round((t + len(said[n])) / RATE + .02, 3)])
            new = [said[n], quiet]
        pieces += new
        t += sum(map(len, new))
    write(f"{target}.mp3", np.concatenate(pieces))
    Path(f"{target}.json").write_text(json.dumps({"schema": 1, "audio": target.name + ".mp3", "names": places, "turns": turns}) + "\n")
    print(f"{t / RATE:.0f} s, {NAMES - len(silent)} names, silent: {sorted(silent) or 'none'}")


if __name__ == "__main__":
    main(*sys.argv[1:])
