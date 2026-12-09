#!/usr/bin/env python3
"""Put Harry's by-ear transliteration on the mat, standardised, with the red word aligned.

WHERE THIS TEXT COMES FROM. Harry filled in the transliteration sheet by ear against his own
recordings on 5 December 2026, replacing the machine draft. His reasoning, which is right:
"there could never be an 'authentic' transliteration... who decided this transliteration is
more 'authentic'?" A transliteration is a mapping between two writing systems, the published
schemes disagree, and what the mat needs is a spelling that matches THE RECORDING IT PLAYS.

IT IS STILL A PLACEHOLDER, in his words: "this is all a placeholder until someone with a
better learned ear than us reviews it." The pack stays unsigned, so the notice on the prayer
screen stays up.

WHAT "STANDARDISED" MEANS HERE -- HIS RULES, NOT MINE. Every change below applies a convention
he already uses most of the time, to the places he didn't, and every one is printed when this
runs. Anything that depends on what the recording says is left alone and reported instead.

  1. NO APOSTROPHES. His decision on 5 December: "ayn - drop the apostrophe, just keep the
     hyphens, standardise it and make consistent through out." He had marked the ʿayn six
     times out of forty-six, and the hamza once. Between two letters an apostrophe becomes a
     hyphen, because it was marking a syllable break ("A'tay" -> "A-tay"); beside a hyphen it
     simply goes ("na'-bu-du" -> "na-bu-du").
  2. ONE SYLLABLE PER PIECE, which is how he hyphenates everything else: "muka" -> "mu-ka",
     "baatu" -> "baa-tu".
  3. THE ARTICLE RUNS INTO THE WORD BEFORE, as it does everywhere else in his version
     ("Rab-bi-yal", "fil AA-khi-ra", "Mi-nal JIN-na-ti"). The qunut had "a-LAY-ka al-KHAY-ra".
  4. THE SAME PHRASE IS STRESSED THE SAME WAY. "Al-LAA-hu AK-bar" in the takbir, "Ak-bar" in
     the standalone phrase.

    python3 tools/land_transliteration.py filled-in.xlsx           # report, write nothing
    python3 tools/land_transliteration.py filled-in.xlsx --write   # land it in the en pack
"""

from __future__ import annotations

import argparse
import json
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent.parent
ASSETS = HERE / "assets"
PACK = ASSETS / "content" / "packs" / "en" / "pack.json"
sys.path.insert(0, str(HERE / "tools"))

APOSTROPHES = "'’‘ʿʾ`"
VOWEL_RUN = re.compile(r"[aeiouAEIOU]+")

#: Specific lines brought into line with his own practice elsewhere. Exact text, so a line that
#: has since been changed by hand is not silently rewritten -- see standardise().
TO_MATCH_HIS_OWN_PRACTICE = (
    ("a-LAY-ka al-KHAY-ra", "a-LAY-kal KHAY-ra",
     "the article runs into the word before, as everywhere else in his version"),
    ("Al-LAA-hu Ak-bar", "Al-LAA-hu AK-bar",
     "the same phrase stressed the same way as the takbir"),
)

#: Left exactly as written and reported, because only the recording can settle them.
FOR_HIS_EAR = (
    ("Rab-bee igh-FIR lee",
     "the Arabic on screen is رَبِّ, a short 'rabbi' with no yā', and اغْفِرْ begins with a "
     "joining alif. If the recording says 'rab-bee', the Arabic is missing a letter; if not, "
     "this should read 'Rab-bigh-FIR lee'."),
)


def apostrophes(line: str, log) -> str:
    out = []
    for i, ch in enumerate(line):
        if ch not in APOSTROPHES:
            out.append(ch)
            continue
        before = line[i - 1] if i else ""
        after = line[i + 1] if i + 1 < len(line) else ""
        if before.isalpha() and after.isalpha():
            out.append("-")              # it was marking a syllable break: keep the break
        # beside a hyphen, a space or an edge it is dropped and the hyphen already there stays
    fixed = "".join(out)
    if fixed != line:
        log("no apostrophes", line, fixed)
    return fixed


def one_syllable_per_piece(line: str, log) -> str:
    """Split a hyphen-piece holding two vowel sounds before the consonant that starts the
    second, which is where he splits everywhere else: "muka" -> "mu-ka"."""
    def split(piece: str) -> str:
        runs = list(VOWEL_RUN.finditer(piece))
        if len(runs) < 2:
            return piece
        cut = runs[1].start() - 1            # before the consonant that opens the next syllable
        if cut <= runs[0].end() - 1:
            return piece
        return piece[:cut] + "-" + split(piece[cut:])
    tokens = re.split(r"(\s+|-|,)", line)
    fixed = "".join(t if re.fullmatch(r"\s+|-|,", t or " ") else split(t) for t in tokens)
    if fixed != line:
        log("one syllable per piece", line, fixed)
    return fixed


def standardise(line: str, log) -> str:
    line = line.strip()
    line = re.sub(r"\s+", " ", line)
    line = apostrophes(line, log)
    line = one_syllable_per_piece(line, log)
    for old, new, why in TO_MATCH_HIS_OWN_PRACTICE:
        if old in line:
            fixed = line.replace(old, new)
            log(why, line, fixed)
            line = fixed
    return line


def read_sheet(path: pathlib.Path) -> dict[str, list[str]]:
    from openpyxl import load_workbook

    text = json.loads((ASSETS / "content" / "core" / "arabic.json")
                      .read_text(encoding="utf-8"))["text"]
    where = {}
    for key, lines in text.items():
        for i, line in enumerate(lines):
            where.setdefault(line, []).append((key, i))
    said = {key: [None] * len(lines) for key, lines in text.items()}
    ws = load_workbook(path, data_only=True)["Prayer steps"]
    for row in ws.iter_rows(min_row=6, values_only=True):
        if not row or not isinstance(row[3], int) or not row[5]:
            continue
        # A line of Arabic that appears in several recitations (the basmala opens four of
        # them) is filled in once per row; each row fills the first copy still empty, which is
        # the row-for-row order the sheet was written in.
        for key, i in where[str(row[2]).strip()]:
            if said[key][i] is None:
                said[key][i] = str(row[5])
                break
    missing = [f"{k}[{i}]" for k, v in said.items() for i, x in enumerate(v) if x is None]
    if missing:
        raise SystemExit(f"the sheet has no line for: {', '.join(missing)}")
    return said


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("sheet", type=pathlib.Path)
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args()

    import align_transliteration as align

    changes = []
    def log(rule, before, after):
        changes.append((rule, before, after))

    said = {key: [standardise(line, log) for line in lines]
            for key, lines in read_sheet(args.sheet).items()}

    by_rule = {}
    for rule, before, after in changes:
        by_rule.setdefault(rule, []).append((before, after))
    for rule, pairs in by_rule.items():
        print(f"\n{rule.upper()}  ({len(pairs)})")
        for before, after in pairs:
            print(f"   {before}\n-> {after}")

    left = [(line, why) for line, why in FOR_HIS_EAR
            if any(line in x for lines in said.values() for x in lines)]
    if left:
        print("\nLEFT AS WRITTEN, FOR THE RECORDING TO SETTLE")
        for line, why in left:
            print(f"   {line}\n   {why}")

    stray = [x for lines in said.values() for x in lines if any(c in x for c in APOSTROPHES)]
    assert not stray, f"apostrophes survived: {stray}"

    lights, failed = align.every_line(said)
    print(f"\n{sum(len(v) for v in said.values())} lines; every Arabic word placed: "
          f"{'yes' if not failed else 'NO -- ' + ', '.join(failed)}")
    if failed:
        return 1
    if not args.write:
        return 0

    pack = json.loads(PACK.read_text(encoding="utf-8"))
    pack["transliteration"] = said
    pack["transliterationLights"] = lights
    pack["hasTransliteration"] = True
    pack["transliterationSource"] = (
        "Written by ear by Harry against his own recordings, 5 December 2026, replacing a "
        "machine draft; standardised by tools/land_transliteration.py. NOT REVIEWED: a "
        "placeholder until someone with a better-trained ear has listened to the recordings "
        "and read this. The red word follows transliterationLights, worked out by "
        "tools/align_transliteration.py.")
    text = json.dumps(pack, ensure_ascii=False, indent=1) + "\n"
    PACK.write_text(text, encoding="utf-8")
    print(f"wrote {PACK.relative_to(HERE)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
