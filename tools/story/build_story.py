"""Story mode's soundtrack for one topic: the voice, the sounds behind it, and when every word is said.

    python3 tools/story/build_story.py TIMED.json VOICES/ PLAN.json assets/content/topics/fasting/story/en

A PICTURE MENU can follow the voice: PLAN's "cards" gives, for a page, the word each card is named by and how many frames
of the film each card has. The film is then turned by the voice and not by the clock ("follow" in en.json).

A PICTURE THAT LIGHTS UP IN STAGES can too: "stages" gives, for a page, the frame before anything is lit, and for every stage the
word it is named by and the frames it comes on between. "glide" is the way the whole-screen picture moves on a page, "right" or "left",
when it has to have something in view as it is named; otherwise they take turns. "there" is the word it has to have got across
soon after, when there is more to read once the last thing in the picture has been named. "after" gives a recording that is played when a page
has been read, such as the kalima on the page about it.

Needs numpy and ffmpeg, and is run on a computer, never on the mat. TIMED.json is the script with each
word's [start, end] in its own recording; VOICES holds 1.mp3, 2.mp3 ...; PLAN.json says what is heard
behind each page. It writes en.mp3 and en.json.

ONE FILE FOR THE WHOLE TOPIC, so the sounds of one page melt into the next and nothing has to be kept in
step with anything else. A page is a place in it.
"""
import json
import subprocess
import sys
from pathlib import Path

import numpy as np

RATE = 44100
LEAD, TAIL, LAST = 1.7, 1.5, 4.0        # seconds before the voice, after it, and at the very end
AFTER_TITLE, AFTER_SENTENCE = 1.05, .8  # the least pause; a longer one is left alone
VOICE = -20.0                           # LUFS
MELT = 2.4                              # seconds for one page's sounds to become the next's
UNDER = .5                              # how far the sounds drop while the voice is speaking


def read(path, channels=1, filters="anull"):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-af", filters, "-f", "f32le", "-ac",
                          str(channels), "-ar", str(RATE), "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32).copy()


def loudness(x):
    raw = np.asarray(x, np.float32)
    said = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-f", "f32le", "-ar", str(RATE), "-ac",
                           str(1 if raw.ndim == 1 else raw.shape[1]), "-i", "-", "-af", "ebur128", "-f", "null", "-"],
                          input=raw.tobytes(), capture_output=True).stderr.decode()
    return float(said.split("Integrated loudness:")[1].split("I:")[1].split("LUFS")[0])


def at(x, lufs):
    return x * 10 ** ((lufs - loudness(x)) / 20)


def rain(seconds=24, seed=4):
    """Soft rain, made here: a hush of many small drops, and single ones close by."""
    rng = np.random.default_rng(seed)
    n = int(seconds * RATE)
    f = np.fft.rfftfreq(n, 1 / RATE)
    shape = np.where(f > 0, 1 / np.sqrt(np.maximum(f, 1)), 0) * (f / (f + 700)) * 1 / (1 + (f / 7500) ** 4)
    x = np.fft.irfft(np.fft.rfft(rng.normal(size=n)) * shape, n)
    x /= x.std()
    t = np.arange(n) / RATE
    x *= 1 + .16 * np.sin(2 * np.pi * t * 3 / seconds) + .09 * np.sin(2 * np.pi * t * 7 / seconds + 1)
    m = int(.03 * RATE)
    k = np.arange(m) / RATE
    for at in rng.integers(0, n - m, int(seconds * 60)):
        pitch, strength = rng.uniform(1100, 4600), rng.uniform(.5, 3.4) ** 1.7
        x[at:at + m] += strength * np.sin(2 * np.pi * pitch * k * (1 + 4 * k)) * np.exp(-k * rng.uniform(170, 420))
    return (x / np.abs(x).max() * .5).astype(np.float32)


MADE = {"rain": rain}


def edge(n):
    return np.sin(np.linspace(0, np.pi / 2, n))


def looped(x, n, start):
    """[n] samples of [x] from [start], its end melted into its beginning."""
    m = int(1.5 * RATE)
    body = x[:-m].copy()
    body[:m] = body[:m] * edge(m) + x[-m:] * edge(m)[::-1]
    return np.take(body, np.arange(start, start + n), mode="wrap")


def spoken(page, voices):
    """The recording, cleaned and levelled, its pauses opened out, and its words' new times."""
    x = read(voices / f"{page['n']}.mp3", 1, "highpass=f=70,acompressor=threshold=-18dB:ratio=2.2:attack=8:release=160")
    x = at(x, VOICE)
    words = [list(w) for w in page["words"]]
    texts = page["head"].split() + page["say"].split()
    cuts, out, last, moved = [], [], 0, 0.
    for i in range(len(words) - 1):
        least = AFTER_TITLE if i == page["heads"] - 1 else AFTER_SENTENCE if texts[i][-1] in ".!?" else 0
        gap = words[i + 1][0] - words[i][1]
        if least > gap:
            cuts.append((i, (words[i][1] + words[i + 1][0]) / 2, least - gap))
    new, k = [], 0
    for i, (a, b) in enumerate(words):
        new.append([a + moved, b + moved])
        if k < len(cuts) and cuts[k][0] == i:
            _, where, more = cuts[k]
            s = int(where * RATE)
            piece = x[last:s].copy()
            f = int(.02 * RATE)
            piece[-f:] *= edge(f)[::-1]
            out += [piece, np.zeros(int(more * RATE), np.float32)]
            x[s:s + f] *= edge(f)
            last, moved, k = s, moved + int(more * RATE) / RATE, k + 1
    out.append(x[last:])
    return np.concatenate(out), new


def follow(starts, each):
    """[time, frame] pairs: a card's glow comes as it is named, stays, and has gone before the next."""
    out = []
    for i, now in enumerate(starts):
        if i:
            out[-1][0] = min(out[-1][0], round(now - .75, 2))
        out += [[round(now - .4, 2), round(i * each)], [round(now + .15, 2), round(i * each + each // 2 - 1)],
                [round(now + (2.2 if i == len(starts) - 1 else .6), 2), round(i * each + each * 2 // 3)]]
    return out + [[round(out[-1][0] + .5, 2), round(len(starts) * each) - 1]]


def lit_in_stages(stages, page, starts):
    """[time, frame] pairs: each stage comes on as it is named, and the film goes slowly on between them."""
    out = [[page["from"], stages["dark"]]]
    for now, (_, first, last) in zip(starts, stages["lit"]):
        out += [[round(now - .25, 2), first], [round(now + .2, 2), last]]
    return out + [[page["to"], stages["last"]]]


def recited(clip: str, start: float):
    """The moment of each Arabic word of a recitation that follows a page (3.66), so that it turns red as it is said:
    the times the Six Kalimas page goes by, counted from [start]. None for a recording that has none."""
    book = json.loads((Path(__file__).resolve().parents[2] / "assets/content/duas/kalima.json").read_text(encoding="utf-8"))
    for item in book["items"]:
        if clip.endswith(item["audio"]):
            return [[round(start + a / 1000, 2), round(start + b / 1000, 2)] for a, b in item["times"]]
    return None


def main(timed, voices, plan, target):
    pages, plan, target = json.load(open(timed)), json.load(open(plan)), Path(target)
    root = Path(__file__).resolve().parents[2]
    sounds = {k: MADE[v[5:]]() if v.startswith("made:") else read(root / v) for k, v in plan["sounds"].items()}
    clips, marks, t = [], [], 0.
    for p in pages:
        x, words = spoken(p, Path(voices))
        told = len(x) / RATE             # how long the English takes
        after = plan.get("after", {}).get(str(p["n"]))
        if after:
            x = np.concatenate([x, np.zeros(int(1.1 * RATE), np.float32), at(read(root / after), VOICE), np.zeros(int(.5 * RATE), np.float32)])
        clips.append((t + LEAD, x))
        n = p["heads"]
        shift = [[round(a + t + LEAD, 2), round(b + t + LEAD, 2)] for a, b in words]
        long = LEAD + len(x) / RATE + (LAST if p is pages[-1] else TAIL)
        marks.append({"from": round(t, 2), "to": round(t + long, 2), "head": shift[:n], "body": shift[n:]})
        arabic = recited(after, t + LEAD + told + 1.1) if after else None
        if arabic:
            marks[-1]["arabic"] = arabic
        cards = plan.get("cards", {}).get(str(p["n"]))
        if cards:
            marks[-1]["follow"] = follow([shift[n + w][0] for w in cards["words"]], cards["frames"])
        stages = plan.get("stages", {}).get(str(p["n"]))
        if stages:
            marks[-1]["follow"] = lit_in_stages(stages, marks[-1], [shift[n + w][0] for w, _, _ in stages["lit"]])
        if str(p["n"]) in plan.get("glide", {}):
            marks[-1]["glide"] = plan["glide"][str(p["n"])]
        if str(p["n"]) in plan.get("there", {}):
            marks[-1]["there"] = round(shift[n + plan["there"][str(p["n"])]][1] + 2., 2)
        t += long
    total = int(t * RATE)
    voice = np.zeros(total, np.float32)
    talking = np.zeros(total, np.float32)
    for when, x in clips:
        s = int(when * RATE)
        voice[s:s + len(x)] += x[:total - s]
    for m in marks:
        for a, b in m["head"] + m["body"]:
            talking[int(a * RATE):int(b * RATE)] = 1
    k = int(.5 * RATE)
    smooth = np.convolve(np.pad(talking, k)[::441], np.hanning(2 * k // 441) / np.hanning(2 * k // 441).sum(), "same")
    duck = 1 - UNDER * np.interp(np.arange(total) + k, np.arange(len(smooth)) * 441, smooth)
    bed = np.zeros((total, 2), np.float32)
    half = int(MELT / 2 * RATE)
    for i, m in enumerate(marks):
        a, b = max(0, int(m["from"] * RATE) - half), min(total, int(m["to"] * RATE) + half)
        shape = np.ones(b - a, np.float32)
        e = 2 * half if i else int(1.6 * RATE)
        shape[:e] *= edge(e)
        e = 2 * half if i < len(marks) - 1 else int(3.4 * RATE)
        shape[-e:] *= edge(e)[::-1]
        for j, (name, lufs, *how) in enumerate(plan["pages"][i]):
            x = sounds[name]
            sides = []
            for side in (0, 1):         # the same sound from two places in it, so it is wide and not a point
                y = looped(x, b - a, (i * 7 + j * 3 + side * 5 + 2) * RATE % len(x))
                sides.append(y)
            y = np.stack(sides, 1)
            y = np.stack([y[:, 0] * .85 + y[:, 1] * .15, y[:, 1] * .85 + y[:, 0] * .15], 1)
            if how:
                y = read_through(y, how[0])
            bed[a:b] += at(y, lufs)[:b - a] * shape[:, None]
    mix = bed * duck[:, None] + voice[:, None]
    target.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "f32le", "-ar", str(RATE), "-ac", "2", "-i", "-", "-af",
                    "alimiter=limit=0.89:level=false", "-c:a", "libmp3lame", "-b:a", "128k", str(target) + ".mp3"],
                   input=mix.astype(np.float32).tobytes(), check=True)
    json.dump({"schema": 1, "audio": target.name + ".mp3", "start": plan["start"], "pause": plan["pause"],
               "go_on": plan["go_on"], "pages": marks}, open(str(target) + ".json", "w"), ensure_ascii=False, indent=0)
    if plan.get("bed"):
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "f32le", "-ar", str(RATE), "-ac", "2", "-i", "-", plan["bed"]],
                       input=(bed * duck[:, None]).astype(np.float32).tobytes(), check=True)
    print(f"{t:.1f} s, {len(marks)} pages")


def read_through(y, filters):
    return np.frombuffer(subprocess.run(["ffmpeg", "-v", "error", "-f", "f32le", "-ar", str(RATE), "-ac", "2", "-i", "-", "-af",
                                         filters, "-f", "f32le", "-"], input=y.astype(np.float32).tobytes(),
                                        capture_output=True, check=True).stdout, np.float32).reshape(-1, 2).copy()


if __name__ == "__main__":
    main(*sys.argv[1:5])
