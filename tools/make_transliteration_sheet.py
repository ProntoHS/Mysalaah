#!/usr/bin/env python3
"""Build the workbook Harry fills in by ear, and check the one back when it returns.

WHY THIS EXISTS. Harry, 4 December 2026: "i am thinking there could never be an 'authentic'
transliteration. my version maybe/will be slightly different to someone else's, as its based
upon audio perception. and more importantly who decided this transliteration is more
'authentic'?"

He is right, and it changes who the authority is. A transliteration is a mapping between two
writing systems, and the target system -- English spelling -- is ambiguous on its own terms.
The published schemes disagree with each other and none can be canonical. What the mat needs
is not a standard but a spelling that matches THE RECORDING IT PLAYS, because the learner
hears that recording and reads the spelling beside it. Harry made the recordings. His ear is
the right authority for this, and better than any scheme, for that reason.

ONE LINE PER LINE OF THE PRAYER rather than one per word, because 75 rows can be filled in
and 344 cannot.

THE WORD COUNT NO LONGER MATTERS, AND THE FIRST VERSION OF THIS SHEET SAID IT WAS THE ONE RULE.
It told Harry to keep the same number of words as the Arabic, because the highlight then
pointed at the Nth word. He wrote the prayer the way it is said instead, 42 of 75 lines came
back "wrong", and none of them were: spoken Arabic splits "wa" off its word and runs other
words together. The highlight now works out which group to light from the consonants
(tools/align_transliteration.py), so `--check` asks the only question left -- can every Arabic
word be found in the line -- and says nothing about spelling, joins or splits.

Column E is whatever the mat shows today. Since 5 December that is Harry's version, written by
ear and not yet reviewed; the sheet says so rather than calling it a machine draft.

    python3 tools/make_transliteration_sheet.py --out prayer-transliteration.xlsx
    python3 tools/make_transliteration_sheet.py --check filled-in.xlsx
"""

from __future__ import annotations

import argparse
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent.parent
ASSETS = HERE / "assets"

ARABIC_FACE = "Arial"          # see the note in build(): what matters is that Excel has it
BODY_FACE = "Arial"


def ordered():
    """The recitations in the order the prayer reaches them, then anything steps.json never
    reaches -- the dhikr after the salam, and the single words. Alphabetical order would put
    the tashahhud before the takbir, which is no use to somebody reading down the page."""
    text = json.loads((ASSETS / "content" / "core" / "arabic.json")
                      .read_text(encoding="utf-8"))["text"]
    steps = json.loads((ASSETS / "content" / "steps.json").read_text(encoding="utf-8"))["steps"]
    seen, out = set(), []
    for step in steps.values():
        key = step.get("recitation")
        if key and key in text and key not in seen:
            seen.add(key)
            out.append(key)
    out += [k for k in text if k not in seen]
    return text, out


def build(path: pathlib.Path) -> int:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    text, order = ordered()
    pack = json.loads((ASSETS / "content" / "packs" / "en" / "pack.json")
                      .read_text(encoding="utf-8"))
    said, meaning = pack["transliteration"], pack["translation"]

    wb = Workbook()
    ws = wb.active
    ws.title = "Prayer steps"

    head = Font(name=BODY_FACE, size=11, bold=True, color="FFFFFF")
    dark = PatternFill("solid", fgColor="1F3A5F")
    yellow = PatternFill("solid", fgColor="FFFF00")
    band = PatternFill("solid", fgColor="EDF2F7")
    thin = Side(style="thin", color="B0B8C4")
    box = Border(left=thin, right=thin, top=thin, bottom=thin)
    wrap = Alignment(wrap_text=True, vertical="top")
    rtl = Alignment(wrap_text=True, vertical="top", horizontal="right", readingOrder=2)

    # A LEGEND, because this workbook is for somebody to fill in. Row 1 says which column is
    # his and what the rule is; the example row below the header shows the shape expected.
    ws["A1"] = ("Fill in column F only — the yellow one — writing what you HEAR in the "
                "recording. Column E is what the mat shows today: written by ear, not yet "
                "reviewed. Overwrite it, or leave a row blank if it is already right.")
    ws["A2"] = ("Write it the way it is said. Join words or split them as the voice does — "
                "the mat works out which part to colour red from the letters, not from the "
                "number of words. House style is hyphens between syllables, capitals on the "
                "stressed one, and no apostrophes.")
    for cell in ("A1", "A2"):
        ws[cell].font = Font(name=BODY_FACE, size=10, italic=(cell == "A2"))
        ws[cell].alignment = Alignment(wrap_text=True, vertical="top")
        ws.merge_cells(f"{cell}:F{cell[1:]}")
    ws.row_dimensions[1].height = 30
    ws.row_dimensions[2].height = 42

    headers = ["Recitation", "Line", "Arabic", "Words",
               "On the mat today (by ear, not reviewed)", "Your version — by ear"]
    for col, name in enumerate(headers, start=1):
        c = ws.cell(row=4, column=col, value=name)
        c.font, c.fill, c.border = head, dark, box
        c.alignment = Alignment(wrap_text=True, vertical="center", horizontal="center")
    ws.row_dimensions[4].height = 32

    # The example row, in the format expected. Never in a file we were asked to EDIT; this one
    # we are creating for somebody to fill in, so it earns its place.
    example = ["(example)", "—", "بِسۡمِ ٱللَّهِ", "2", "Bis-mil-LAA-hi", "Bis-mil-LAA-hi"]
    for col, value in enumerate(example, start=1):
        c = ws.cell(row=5, column=col, value=value)
        c.font = Font(name=ARABIC_FACE if col == 3 else BODY_FACE, size=11, italic=True,
                      color="7A7A7A")
        c.border, c.alignment = box, (rtl if col == 3 else wrap)
    ws.cell(row=5, column=6).fill = band

    row = 6
    for n, key in enumerate(order):
        lines = text[key]
        drafts = said.get(key, [])
        for i, arabic in enumerate(lines):
            words = len(arabic.split())
            values = [key if i == 0 else "", i + 1, arabic, words,
                      drafts[i] if i < len(drafts) else "", None]
            for col, value in enumerate(values, start=1):
                c = ws.cell(row=row, column=col, value=value)
                c.border = box
                if col == 3:
                    c.font = Font(name=ARABIC_FACE, size=16)
                    c.alignment = rtl
                else:
                    c.font = Font(name=BODY_FACE, size=11,
                                  bold=(col == 1), italic=(col == 5))
                    c.alignment = wrap
                if col == 4:
                    c.alignment = Alignment(horizontal="center", vertical="top")
                if col == 6:
                    c.fill = yellow
                elif n % 2:
                    c.fill = band
            # TALL ENOUGH FOR WHICHEVER COLUMN WRAPS FURTHEST, measured from the text rather
            # than guessed from the word count. The first version used `16 + 9 * (words // 5)`
            # and clipped al-Fatiha's last line -- eleven words of Arabic and seventy-eight
            # characters of Latin, shown as a cut-off line with its end missing. A row that
            # silently hides half the verse somebody is meant to transliterate is the one
            # formatting fault in this file that would actually cost him work.
            arabic_rows = -(-len(arabic) // 30)          # column C: width 52 at 16pt
            latin_rows = -(-len(values[4] or "") // 38)  # column E: width 40 at 11pt
            ws.row_dimensions[row].height = max(28, 22 * max(arabic_rows, latin_rows, 1))
            row += 1

    # A note at the end of the table, where the reader will see it, saying where this came from.
    ws.cell(row=row + 1, column=1, value=(
        "Column C is the Arabic the mat already carries — Qur'anic text from The Noble Qur'an "
        "Encyclopedia, the rest written by Harry to match his recordings. Column E was "
        "written by Harry by ear against those recordings on 5 December 2026, replacing a "
        "machine draft, and has not been checked by anyone qualified. The recordings are the "
        "thing to listen to: if the spelling matches what is recited, and the recitation is "
        "right, the learner says the right words."))
    ws.cell(row=row + 1, column=1).font = Font(name=BODY_FACE, size=9, color="606060")
    ws.cell(row=row + 1, column=1).alignment = Alignment(wrap_text=True, vertical="top")
    ws.merge_cells(start_row=row + 1, start_column=1, end_row=row + 1, end_column=6)
    ws.row_dimensions[row + 1].height = 46

    for col, width in zip("ABCDEF", (22, 6, 52, 8, 40, 40)):
        ws.column_dimensions[col].width = width
    ws.freeze_panes = "A5"

    # ---- sheet two: the same thing word by word, for a line whose count will not come right.
    ws2 = wb.create_sheet("Word by word")
    ws2["A1"] = ("Only needed if a line in the first sheet will not come out to the right "
                 "number of words. This is the same text split the way the mat counts it.")
    ws2["A1"].font = Font(name=BODY_FACE, size=10, italic=True)
    ws2["A1"].alignment = Alignment(wrap_text=True, vertical="top")
    ws2.merge_cells("A1:E1")
    ws2.row_dimensions[1].height = 28
    for col, name in enumerate(["Recitation", "Line", "Word #", "Arabic word",
                                "Current draft"], start=1):
        c = ws2.cell(row=3, column=col, value=name)
        c.font, c.fill, c.border = head, dark, box
        c.alignment = Alignment(horizontal="center", vertical="center")
    r2 = 4
    for key in order:
        for i, arabic in enumerate(text[key]):
            draft = (said.get(key, [""] * len(text[key]))[i] if i < len(said.get(key, []))
                     else "").split()
            for w, word in enumerate(arabic.split()):
                ws2.cell(row=r2, column=1, value=key if (i == 0 and w == 0) else "")
                ws2.cell(row=r2, column=2, value=i + 1 if w == 0 else "")
                ws2.cell(row=r2, column=3, value=w + 1)
                a = ws2.cell(row=r2, column=4, value=word)
                a.font, a.alignment = Font(name=ARABIC_FACE, size=14), rtl
                ws2.cell(row=r2, column=5, value=draft[w] if w < len(draft) else "")
                for col in range(1, 6):
                    ws2.cell(row=r2, column=col).border = box
                    if col != 4:
                        ws2.cell(row=r2, column=col).font = Font(name=BODY_FACE, size=10)
                r2 += 1
    for col, width in zip("ABCDE", (22, 6, 8, 26, 26)):
        ws2.column_dimensions[col].width = width
    ws2.freeze_panes = "A4"

    # ---- sheet three: the meaning, for context while listening. Read-only, no input.
    ws3 = wb.create_sheet("What it means")
    for col, name in enumerate(["Recitation", "Line", "Arabic", "Meaning (English)"], start=1):
        c = ws3.cell(row=1, column=col, value=name)
        c.font, c.fill, c.border = head, dark, box
        c.alignment = Alignment(horizontal="center", vertical="center")
    r3 = 2
    for key in order:
        lines = meaning.get(key, [])
        for i, arabic in enumerate(text[key]):
            ws3.cell(row=r3, column=1, value=key if i == 0 else "")
            ws3.cell(row=r3, column=2, value=i + 1)
            a = ws3.cell(row=r3, column=3, value=arabic)
            a.font, a.alignment = Font(name=ARABIC_FACE, size=14), rtl
            m = ws3.cell(row=r3, column=4, value=lines[i] if i < len(lines) else "")
            m.alignment = wrap
            for col in range(1, 5):
                ws3.cell(row=r3, column=col).border = box
                if col != 3:
                    ws3.cell(row=r3, column=col).font = Font(name=BODY_FACE, size=11)
            r3 += 1
    for col, width in zip("ABCD", (22, 6, 46, 56)):
        ws3.column_dimensions[col].width = width
    ws3.freeze_panes = "A2"

    wb.save(path)
    print(f"wrote {path}")
    print(f"  {len(order)} recitations, {row - 6} lines to fill in, "
          f"{sum(len(s.split()) for v in text.values() for s in v)} words")
    return 0


def check(path: pathlib.Path) -> int:
    """Read a filled-in workbook back and say which lines cannot be lit, and why.

    ONE QUESTION: can every Arabic word be found in the line? Anything else -- letters,
    accents, hyphens, capitals, where words are joined or split -- is the writer's to decide,
    which is the whole point of filling it in by ear. A checker that argued with the spelling
    would be re-imposing a scheme by the back door. Apostrophes are mentioned, not failed:
    tools/land_transliteration.py takes them out anyway.
    """
    from openpyxl import load_workbook
    sys.path.insert(0, str(HERE / "tools"))
    import align_transliteration as align

    text, _ = ordered()
    bridge = align.bridge()
    ws = load_workbook(path, data_only=True)["Prayer steps"]
    by_arabic = {}
    for key, lines in text.items():
        for i, line in enumerate(lines):
            by_arabic.setdefault(line, []).append((key, i))

    filled = problems = blank = marked = 0
    for row in ws.iter_rows(min_row=5, values_only=True):
        if not row or not row[2] or row[0] == "(example)":
            continue
        arabic, mine = str(row[2]).strip(), row[5]
        where = by_arabic.get(arabic)
        if where is None:
            print(f"  ?  a row whose Arabic is not in the app: {arabic[:40]}")
            problems += 1
            continue
        if mine is None or not str(mine).strip():
            blank += 1
            continue
        filled += 1
        key, i = where[0]
        got, _ = align.lights(bridge[key][i].split(), str(mine))
        if got is None or any(r is None for r in got):
            missing = [bridge[key][i].split()[w] for w, r in enumerate(got or []) if r is None]
            print(f"  !  {key}[{i}] -- could not find: {', '.join(missing) or 'anything'}")
            print(f"       arabic: {arabic}")
            print(f"       yours : {mine}")
            problems += 1
        if any(c in str(mine) for c in "'’‘ʿʾ`"):
            marked += 1

    print(f"\n{filled} filled in, {blank} left blank, {problems} that cannot be lit as they are")
    if marked:
        print(f"{marked} use apostrophes; landing the sheet takes them out (house style).")
    return 1 if problems else 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=pathlib.Path, help="write the workbook here")
    ap.add_argument("--check", type=pathlib.Path, help="read a filled-in workbook back")
    args = ap.parse_args()
    if args.check:
        return check(args.check)
    return build(args.out or pathlib.Path("prayer-transliteration.xlsx"))


if __name__ == "__main__":
    sys.exit(main())
