#!/usr/bin/env python3
"""Work out which of Harry's syllable groups to light red while each Arabic word is recited.

WHY THIS EXISTS. Harry filled in the transliteration by ear on 5 December 2026, and 42 of 75
lines came back with a different number of words from the Arabic. None of them were mistakes.
He wrote the prayer THE WAY IT IS SAID, and spoken Arabic does not respect written word
boundaries in two directions at once:

  * the one-letter particles the script fuses onto the next word come apart in speech --
    وَتَعَالَى is one written word and he wrote "wa ta-AA-laa";
  * words the script keeps apart run together -- بِسۡمِ ٱللَّهِ is two written words and he
    wrote "Bis-mil-LAA-hir", one breath.

The highlight had been built on the opposite assumption: one Latin word per Arabic word, so
the Nth Arabic word lights the Nth Latin word. That made the transliteration follow the
SCRIPT, which is exactly what makes a word-for-word transliteration awkward to read aloud.

HOW IT MATCHES THEM UP. The consonants survive both changes even though the word boundaries
do not. Each Arabic word's consonants come from the draft (which is word-aligned by
construction); Harry's line is reduced to its consonants the same way; the two consonant
strings are aligned; and then:

    each of his groups belongs to the Arabic word that owns most of its consonants,
    and an Arabic word lights the groups that belong to it.

A merged group like "Bis-mil-LAA-hir" belongs to one word, and the other word it swallowed
owns no group of its own -- so that word lights the group holding most of ITS consonants,
which is the same one. Both words light it, which is right: it is one breath, and it stays
lit while both are said.

THE EMPHATICS AND THE ʿAYN ARE FOLDED TOGETHER ON PURPOSE. His scheme writes ح and ه both as
h, ص and س both as s, and usually drops ع. The alignment compares like with like, so the
draft's letters are reduced to his before comparing -- otherwise every ḥ would count as a
mismatch against his h and the matching would be measuring the scheme rather than the words.

    python3 tools/align_transliteration.py --check filled-in.xlsx
"""

from __future__ import annotations

import argparse
import json
import pathlib
import sys
import unicodedata

HERE = pathlib.Path(__file__).resolve().parent.parent
ASSETS = HERE / "assets"

#: Two letters become one sound, so they become one symbol before anything is compared.
DIGRAPHS = (("sh", "S"), ("th", "T"), ("dh", "D"), ("kh", "K"), ("gh", "G"))
#: The draft's precise letters, reduced to what Harry's scheme writes for them.
FOLD = {"ḥ": "h", "ṣ": "s", "ḍ": "d", "ṭ": "t", "ẓ": "D", "ʿ": "", "ʾ": "", "'": "",
        "’": "", "‘": ""}
VOWELS = set("aeiou")
#: A draft word that starts with the definite article, written the way make_transliteration
#: writes it: "al-ḥamdu", "-l-ʿālamīna", "-r-raḥmāni", "wa-ṣ-ṣalawātu", "wa-l-ʾarḍa". Its
#: first consonant is the article's -- see lights().
import re
ARTICLE = re.compile(r"^((?:wa|bi|fa|li|ka)?)-?a?[^aeiouāīū\-]{1,2}-.")


def consonants(text: str) -> str:
    """The consonant skeleton: what survives both his spelling and the draft's."""
    out = text.lower()
    for a, b in FOLD.items():
        out = out.replace(a, b)
    out = "".join(c for c in unicodedata.normalize("NFD", out)
                  if unicodedata.category(c) != "Mn")
    for a, b in DIGRAPHS:
        out = out.replace(a, b)
    return "".join(c for c in out if c.isalpha() and c not in VOWELS)


def align(a: str, b: str):
    """Needleman-Wunsch on two consonant strings. Returns, for each index of [a], the index
    of [b] it was matched or substituted against, or None where it fell in a gap."""
    n, m = len(a), len(b)
    score = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(1, n + 1):
        score[i][0] = -i
    for j in range(1, m + 1):
        score[0][j] = -j
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            diag = score[i - 1][j - 1] + (2 if a[i - 1] == b[j - 1] else -1)
            score[i][j] = max(diag, score[i - 1][j] - 1, score[i][j - 1] - 1)
    pairs, i, j = [None] * n, n, m
    while i > 0 and j > 0:
        if score[i][j] == score[i - 1][j - 1] + (2 if a[i - 1] == b[j - 1] else -1):
            pairs[i - 1] = j - 1
            i, j = i - 1, j - 1
        elif score[i][j] == score[i - 1][j] - 1:
            i -= 1
        else:
            j -= 1
    return pairs


def lights(draft_words: list[str], mine: str):
    """For each Arabic word, the range of Harry's groups to light. None if it cannot be
    worked out -- reported rather than guessed, the same rule as everywhere in this area."""
    # EXACTLY AS THE SCREEN SPLITS IT -- render.wrappable is text.split() for Latin -- or the
    # indices stored here would point at different groups from the ones drawn. Commas stay on
    # the group they follow; consonants() ignores them anyway.
    groups = mine.split()
    a, owner_a, article = "", [], set()
    for w, word in enumerate(draft_words):
        c = consonants(word)
        # THE ARTICLE'S CONSONANT IS ALIGNED BUT NOT COUNTED TOWARDS THE WORD. In speech the
        # "l" of al- (or the doubled sun letter that replaces it) is said at the end of the
        # word BEFORE: "Sub-HAA-na Rab-bi-yal A'-LAA". Counted as part of al-aʿlā, it made up
        # half of a word whose ʿayn and hamza had been folded away, and "Rab-bi-yal" lit up
        # while "al-aʿlā" was being said. It still takes part in the matching, because it is
        # a real sound in the right place; it just does not decide where the word lives.
        found = ARTICLE.match(word)
        if c and found:
            # Past the particle in front, if there is one: in "wa-ṣ-ṣalawātu" the first
            # consonant is the w of "and", and the article's is the one after it.
            article.add(len(a) + len(consonants(found.group(1))))
        a += c
        owner_a += [w] * len(c)
    b, owner_b = "", []
    for g, group in enumerate(groups):
        c = consonants(group)
        b += c
        owner_b += [g] * len(c)
    if not a or not b:
        return None, groups
    pairs = align(a, b)

    # How many of each Arabic word's consonants landed in each of his groups.
    share = [[0] * len(groups) for _ in draft_words]
    for i, j in enumerate(pairs):
        if j is not None and i not in article:
            share[owner_a[i]][owner_b[j]] += 1

    owner = []
    for g in range(len(groups)):
        best = max(range(len(draft_words)), key=lambda w: (share[w][g], -w))
        owner.append(best if share[best][g] else None)

    out = []
    for w in range(len(draft_words)):
        mine_ = [g for g in range(len(groups)) if owner[g] == w]
        # AND THE GROUP WHERE MOST OF THIS WORD LIVES, even if another word owns it. Without
        # this, وَمِنكَ in "wa min-kas-sa-LAAM" owned only the bare "wa" -- its m, n and k all
        # sit in a group whose majority belongs to the salām after it -- so it lit "wa" and
        # nothing else while "minka" was being said. Half of the word's own consonants is the
        # bar, which keeps a single liaison letter out: the l that "HU-wal" borrows from the
        # next word is a quarter of that word, not half, so "HU-wal" does not light for it.
        total = sum(share[w])
        if total:
            mine_ += [g for g in range(len(groups))
                      if g not in mine_ and share[w][g] * 2 >= total]
        if not mine_:
            top = max(range(len(groups)), key=lambda g: share[w][g])
            mine_ = [top] if share[w][top] else []
        if not mine_:
            out.append(None)
            continue
        out.append(range(min(mine_), max(mine_) + 1))

    # A group nobody owns -- usually a bare "wa" whose single w was folded into a gap --
    # is given to the word on its right, the one it introduces.
    for g in range(len(groups)):
        if owner[g] is None:
            for w, r in enumerate(out):
                if r is not None and r.start == g + 1:
                    out[w] = range(g, r.stop)
                    break
    return out, groups


def bridge() -> dict[str, list[str]]:
    """The word-aligned draft that links each Arabic word to its consonants.

    GENERATED, NOT READ FROM THE PACK. The pack used to hold this draft and now holds Harry's
    transliteration instead, which is the point of the exercise -- so the bridge is rebuilt
    from the Arabic every time by the same tool that first wrote it. It is never shown to
    anyone; it exists only so that consonants can be traced back to the word they came from.
    """
    sys.path.insert(0, str(HERE / "tools"))
    import make_transliteration
    made, _ = make_transliteration.draft()
    return {key: [" ".join(words) for words in lines] for key, lines in made.items()}


def every_line(said: dict[str, list[str]]):
    """Lights for every line of every recitation, as stored in the pack: for each Arabic
    word, [first group, one past the last]. Returns (lights, failures)."""
    draft = bridge()
    out, failed = {}, []
    for key, lines in said.items():
        out[key] = []
        for i, line in enumerate(lines):
            got, _ = lights(draft[key][i].split(), line)
            if got is None or any(r is None for r in got):
                failed.append(f"{key}[{i}]")
                out[key].append(None)
                continue
            out[key].append([[r.start, r.stop] for r in got])
    return out, failed


def proportional(n_ar: int, n_mine: int, word: int) -> range:
    """What ParallelText does today for any line whose counts differ -- see lit_meaning."""
    start = word * n_mine // n_ar
    end = max(start + 1, (word + 1) * n_mine // n_ar)
    return range(start, end)


def check(path: pathlib.Path) -> int:
    from openpyxl import load_workbook

    text = json.loads((ASSETS / "content" / "core" / "arabic.json")
                      .read_text(encoding="utf-8"))["text"]
    draft = bridge()
    where = {}
    for key, lines in text.items():
        for i, line in enumerate(lines):
            where.setdefault(line, (key, i))

    ws = load_workbook(path, data_only=True)["Prayer steps"]
    lines = clean = unsure = differs = 0
    for row in ws.iter_rows(min_row=6, values_only=True):
        if not row or not isinstance(row[3], int) or not row[5]:
            continue
        key, i = where[str(row[2]).strip()]
        words = draft[key][i].split()
        got, groups = lights(words, str(row[5]))
        lines += 1
        if got is None or any(r is None for r in got):
            unsure += 1
            print(f"  ?  {key}[{i}]  could not place every word")
            continue
        clean += 1
        prop = [proportional(len(words), len(groups), w) for w in range(len(words))]
        if got != prop:
            differs += 1
        if "--show" in sys.argv:
            print(f"\n  {key}[{i}]  {row[5]}")
            for w, r in enumerate(got):
                lit = " ".join(groups[g] for g in r)
                flag = "" if r == prop[w] else f"   (proportional would light: "\
                       f"{' '.join(groups[g] for g in prop[w])})"
                print(f"     {words[w]:20} -> {lit}{flag}")

    print(f"\n{lines} lines: {clean} placed every word, {unsure} could not")
    print(f"on {differs} of them the proportional guess the app uses today would light a "
          f"different group for at least one word")
    return 1 if unsure else 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check", type=pathlib.Path, required=True)
    ap.add_argument("--show", action="store_true", help="print every line's mapping")
    return check(ap.parse_args().check)


if __name__ == "__main__":
    sys.exit(main())
