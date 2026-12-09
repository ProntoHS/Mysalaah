#!/usr/bin/env python3
"""Draft an English transliteration of the prayer recitations, word for word.

WHAT THIS IS FOR, AND WHAT IT IS NOT. Salaah is prayed in Arabic, so somebody who cannot read
the script needs the sounds in letters they can read. This writes a FIRST DRAFT so that the
qualified reviewer corrects a page rather than facing a blank one. It is a drafting aid.
**IT IS NOT THE SOURCE.** The reviewer is. Nothing it produces should reach a mat with
`reviewed` anything other than false.

WHY NOT TAKE A PUBLISHED ONE. Three reasons, and they stack:

  * `sources.json` already names Tanzil's Qur'an transliteration. Tanzil's permission for this
    project is NON-COMMERCIAL ONLY, and the mat is a product.
  * It would cover less than half of this. Of the 26 recitations, about seven are Qur'an. The
    rest -- takbir, istiftah, tashahhud, salawat, qunut, the tasbih of ruku and sujood, salam,
    the dhikr -- are long-established Hanafi wordings as Harry supplied them to match his
    recordings. No Qur'an transliteration covers those, because they are not Qur'an.
  * The highlighting is per word, so the transliteration has to align word for word with the
    Arabic. Re-splitting somebody else's prose transliteration to match our word boundaries is
    modifying it, which these permissions do not allow.

WHY THE SCRIPT CAN DO MOST OF THIS AT ALL. The text is fully vowelled Uthmani, and the two
rules that usually defeat a naive mapping are already written into the diacritics:

    sun letter   ٱلرَّحۡمَٰن   alef-wasla, lam with NO mark, reh with SHADDA  -> "r-raḥmān"
    moon letter  ٱلۡحَمۡدُ     alef-wasla, lam with SUKUN,    hah            -> "al-ḥamdu"

So the lam is silent exactly when it carries no mark, and the doubling comes from the shadda
that is already there. No list of sun letters is needed and none is used.

WHAT IT CANNOT DO, which is the part that matters:

  * **Tajwid.** Idgham, ikhfa, iqlab, qalqalah and the madd lengths are rules of RECITATION,
    not of spelling. None of them are applied. A reciter following this will say the words in
    the right order with the right consonants and will not sound like the recording.
  * **Judgement about pause.** Case endings are written as the text gives them. Where a reader
    would stop, the ending is usually dropped -- that is a decision about where the breath
    goes, and the audio knows it where this does not.
  * **The elision convention.** A word beginning with alef-wasla runs on from the word before.
    Written word-by-word that join has to be shown somehow, and a LEADING HYPHEN was chosen:
    "bismi -llāhi -r-raḥmāni -r-raḥīmi". That is a choice, not a fact, and it is one of the
    things the reviewer should overrule if there is a better convention for learners.

The scheme is one table, LETTERS, deliberately: changing house style is one edit.

    python3 tools/make_transliteration.py --check      # print the draft, write nothing
    python3 tools/make_transliteration.py --write      # fill the en pack
"""

from __future__ import annotations

import argparse
import json
import pathlib
import sys
import unicodedata

HERE = pathlib.Path(__file__).resolve().parent.parent
ARABIC = HERE / "assets" / "content" / "core" / "arabic.json"
PACKS = HERE / "assets" / "content" / "packs"

#: The consonants. One table so that house style is one edit -- see the module note.
LETTERS = {
    "ء": "ʾ",   # hamza
    "آ": "ʾā",  # alef with madda
    "أ": "ʾ",   # alef with hamza above
    "ؤ": "ʾ",   # waw with hamza
    "إ": "ʾ",   # alef with hamza below
    "ئ": "ʾ",   # yeh with hamza
    "ا": "",    # bare alef: a seat, lengthens the fatha before it
    "ب": "b", "ت": "t", "ث": "th", "ج": "j", "ح": "ḥ",
    "خ": "kh", "د": "d", "ذ": "dh", "ر": "r", "ز": "z",
    "س": "s", "ش": "sh", "ص": "ṣ", "ض": "ḍ", "ط": "ṭ",
    "ظ": "ẓ", "ع": "ʿ", "غ": "gh", "ف": "f", "ق": "q",
    "ك": "k", "ل": "l", "م": "m", "ن": "n", "ه": "h",
    "و": "w", "ي": "y",
    "ة": "h",   # teh marbuta, at pause
    "ى": "",    # alef maksura: lengthens, like a bare alef
}

FATHA, KASRA, DAMMA = "َ", "ِ", "ُ"
FATHATAN, KASRATAN, DAMMATAN = "ً", "ٍ", "ٌ"
SHADDA = "ّ"
#: Two of them. U+0652 is the ordinary one; U+06E1 is what Uthmani uses, 125 times here.
SUKUNS = {"ْ", "ۡ"}
SUPERSCRIPT_ALEF, SUBSCRIPT_ALEF = "ٰ", "ٖ"
SMALL_WAW, SMALL_YEH = "ۥ", "ۦ"
MADDAH = "ٓ"
HAMZA_ABOVE = "ٔ"
#: TWO MARKS THIS CORPUS USES AGAINST THEIR UNICODE NAMES, which is why they are named here
#: rather than read off the character table. In this Uthmani text U+065E "fatha with two dots"
#: stands for DAMMATAN -- سِنَةٞ is "sinatun", نَوۡمٞ is "nawmun" -- and U+0656 "subscript
#: alef" stands for KASRATAN in بِشَيۡءٖ, "shayʾin". But U+0656 ALSO spells a long ī elsewhere
#: in Uthmani, and nothing in the character says which is meant. Both readings are taken below
#: and EVERY occurrence is reported as uncertain, because a script that guesses about a
#: religious text and keeps quiet is worse than one that guesses and says where.
UTHMANI_DAMMATAN = "ٞ"
UTHMANI_KASRATAN = "ٖ"
#: Nunation written with a small high meem, the iqlab notation. Whether it is said at all
#: depends on where the reader stops, which this script cannot know -- see the module note.
UTHMANI_NUNATION = "ۢ"
#: A seat, not a letter: it stretches the line and marks hang on it. See units().
TATWEEL = "ـ"
ALEF_WASLA = "ٱ"
ALEF, ALEF_MAKSURA, WAW, YEH = "ا", "ى", "و", "ي"

#: One-letter particles that can sit in front of the definite article: and, so, by, for, like.
PARTICLES = {"و", "ف", "ب", "ل", "ك"}

VOWELS = {FATHA: "a", KASRA: "i", DAMMA: "u"}
TANWIN = {FATHATAN: "an", KASRATAN: "in", DAMMATAN: "un"}

#: Marks that annotate RECITATION rather than sound: where you may stop, where to pause. They
#: are dropped because they say nothing about which letters are said.
IGNORED = {
    "ۚ", "ۖ", "ۗ", "ۘ", "ۙ", "ۛ", "ۜ",
    "ۣ", "ۤ", "ۧ", "ۨ", "۪", "۫", "۬", "ۭ",
    "،",        # comma
}

#: The name of God is spelled without the long vowel it is said with, so it is the one word
#: that cannot be derived from its letters. Keys are the word with every mark stripped.
ALLAH = {
    "ٱلله": "-llāh",   # ٱللَّه
    "الله": "allāh",   # اللَّه
    "لله": "lillāh",        # لِلَّه
    "بالله": "billāh",
    "والله": "wallāh",
    "اللهم": "allāhumma",   # اللَّهُمَّ
    "للهم": "allāhumma",
    "ٱللهم": "allāhumma",   # ٱللَّهُمَّ, the Uthmani spelling with a joining alef
}

#: Entries of ALLAH that already include their ending, so one is not added twice.
COMPLETE = {"allāhumma"}


def bare(word: str) -> str:
    """The word with every mark removed, for looking up the special cases."""
    return "".join(c for c in word if unicodedata.category(c) != "Mn" and c not in IGNORED)


def units(word: str):
    """Split into (letter, marks) pairs. Marks are collected in whatever order they came.

    THE ORDER VARIES IN THE REAL TEXT and that is why they are gathered rather than matched in
    sequence: `ٱللَّهِ` puts shadda before fatha, `ٱللَّهُ` in takbir puts fatha before shadda,
    and `رَبِّيَ` puts kasra before shadda. A reader that expected one order would be right
    about two thirds of this corpus and silently wrong about the rest.

    A TATWEEL IS A SEAT, NOT A LETTER. It stretches the line and marks hang on it --
    `يَـُٔودُهُۥ` hangs a hamza there -- so it is dropped while its marks move to the letter
    before. Dropping it with its marks loses a consonant, which is a word somebody says wrong.
    """
    out = []
    for ch in word:
        if ch in IGNORED:
            continue
        if ch == TATWEEL:
            # Kept as an empty seat so that marks hanging on it stay put. `يَـُٔودُهُۥ` hangs
            # a hamza here; dropping the seat with its marks loses a consonant, and a lost
            # consonant is a word somebody says wrong.
            out.append([TATWEEL, []])
            continue
        if unicodedata.category(ch) == "Mn":
            if out:
                out[-1][1].append(ch)
            continue
        out.append([ch, []])
    return out


def vowel_of(marks, note) -> str:
    """The vowel a letter carries, or "" for none. [note] collects what cannot be justified."""
    vowel = ""
    for mark in marks:
        if mark in VOWELS:
            vowel = VOWELS[mark]
        elif mark in TANWIN:
            vowel = TANWIN[mark]
        elif mark == SUPERSCRIPT_ALEF:
            vowel = "ā"
        elif mark == UTHMANI_DAMMATAN:
            vowel = "un"
            note("U+065E read as dammatan")
        elif mark == UTHMANI_KASRATAN:
            vowel = "in"
            note("U+0656 read as kasratan, but it also spells a long ī")
        elif mark == UTHMANI_NUNATION:
            vowel = vowel + "n" if vowel else "un"
            note("U+06E2 read as nunation; at the end of a surah the pausal form drops it")
    if SUPERSCRIPT_ALEF in marks:
        vowel = "ā"
    if any(m in SUKUNS for m in marks):
        vowel = ""
    return vowel


def say(word: str, *, first: bool, note=lambda _m: None) -> str:
    """One Arabic word as letters a reader of English can say. See the module note for limits."""
    key = bare(word)
    if key in ALLAH:
        said = ALLAH[key]
        if first and said.startswith("-"):
            said = "a" + said[1:]
        # "allāhumma" already carries its ending; "llāh" takes the case ending of the word.
        return said if said in COMPLETE else said + ending_of(word)

    pairs = units(word)
    out: list[str] = []
    i = 0

    while i < len(pairs):
        letter, marks = pairs[i]
        nxt = pairs[i + 1] if i + 1 < len(pairs) else None

        # THE DEFINITE ARTICLE, decided by the mark on the lam and by nothing else. A lam with
        # a sukun is said (moon: "al-ḥamdu"); a lam with NO mark is swallowed into the doubled
        # letter after it (sun: "-s-samāwāti"). No list of sun letters is needed, because the
        # shadda that does the doubling is already written in the text.
        #
        # CHECKED WHEREVER IT FALLS, not only at the start of a word. `وَٱلۡأَرۡضَ` and
        # `وَالإِكْرَامِ` carry the article behind a one-letter "and", and an article rule that
        # only looked at position zero wrote those as "wa-lʾarḍa" -- the hyphen in the wrong
        # place and the article not read as one.
        # ONLY WHERE AN ARTICLE CAN ACTUALLY BE: at the head of the word, or straight after a
        # one-letter particle. Without this it fires INSIDE words -- `وَتَعَالَى` has an alef
        # followed by a lam in the middle of it, and the rule turned "wataʿālā" into
        # "wataʿa-l-", splitting a word in half at a letter pair that was never an article.
        at_article = i == 0 or (i == 1 and pairs[0][0] in PARTICLES)
        if (at_article and letter in (ALEF_WASLA, ALEF) and not marks and nxt is not None
                and nxt[0] == "\u0644"):
            lead = "a" if (first and not out) else "-"
            lam_marks = nxt[1]
            after = pairs[i + 2] if i + 2 < len(pairs) else None
            if SHADDA in lam_marks:
                # `ٱلَّذِي` -- the article's lam merged into the word's own lam. Both are said:
                # "-lladhī". Writing it as a plain article drops a consonant.
                out.append(lead + "ll")
                out.append(vowel_of(lam_marks, note))
            elif not lam_marks and after is not None and SHADDA in after[1]:
                sun = LETTERS.get(after[0], "")
                out.append(lead + sun + "-")
                pairs[i + 2] = [after[0], [m for m in after[1] if m != SHADDA]]
            else:
                out.append(lead + "l-")
            i += 2
            continue

        if letter == ALEF_WASLA:
            out.append("a" if (first and not out) else "-")
            i += 1
            continue

        if letter in (ALEF, ALEF_MAKSURA) and SUPERSCRIPT_ALEF in marks:
            # `عَلَىٰ` and `عَلَىٰٓ` -- a dagger alef sitting on the seat. It is a long ā and
            # nothing else; read as a letter plus a vowel it comes out "ʿalaā".
            if out and out[-1] and out[-1][-1] in "aiu":
                out[-1] = out[-1][:-1] + "ā"
            elif out and out[-1] == "":
                out[-1] = "ā"
            else:
                out.append("ā")
            i += 1
            continue

        if letter in (ALEF, ALEF_MAKSURA) and MADDAH not in marks and HAMZA_ABOVE not in marks:
            # A seat for a long vowel: it lengthens rather than sounding.
            #
            # TWO ORTHOGRAPHIC CONVENTIONS LIVE IN THIS CORPUS and only this branch notices.
            # The Qur'anic text writes the vowel then the seat -- `لَا`, fatha on the lam.
            # The recitations Harry typed to match his recordings write the seat then the
            # vowel -- `لاَ`, fatha on the ALEF. Read strictly, the second says "la" where it
            # means "lā", which is a short vowel where a long one belongs: wrong in every
            # `لاَ إِلَهَ إِلاَّ ٱللَّهُ` on the mat. Both are accepted.
            if out and out[-1] and out[-1][-1] in "aiu":
                out[-1] = out[-1][:-1] + {"a": "ā", "i": "ī", "u": "ū"}[out[-1][-1]]
            elif out and out[-1] == "":
                out[-1] = "ā"
            elif marks:
                out.append("ā")
            i += 1
            continue

        if letter == TATWEEL:
            out.append("ʾ" if HAMZA_ABOVE in marks else "")
            seat = vowel_of(marks, note)
            # A bare waw or yeh after it lengthens, the same as after any other letter.
            if nxt is not None and not nxt[1]:
                if seat == "u" and nxt[0] == WAW:
                    seat, i = "ū", i + 1
                elif seat == "i" and nxt[0] == YEH:
                    seat, i = "ī", i + 1
            out.append(seat)
            i += 1
            continue

        if letter == "\u0622":
            # Precomposed alef-with-madda. BOTH SPELLINGS ARE IN THIS CORPUS: `لَآ` appears
            # decomposed in Ayat al-Kursi and precomposed in the tashahhud, and read as a
            # letter rather than a lengthening the second one says "laʾā" for "lā".
            if out and out[-1] and out[-1][-1] in "aiu":
                out[-1] = out[-1][:-1] + "ā"
            elif out and out[-1] == "":
                out[-1] = "ā"
            else:
                out.append("ʾā")
            i += 1
            continue

        if letter == ALEF and MADDAH in marks:
            # آ / ـَآ -- a long ā, not a hamza plus an ā.
            if out and out[-1] and out[-1][-1] in "aiu":
                out[-1] = out[-1][:-1] + "ā"
            else:
                out.append("ʾā")
            i += 1
            continue

        body = LETTERS.get(letter)
        if body is None:
            raise ValueError(f"no mapping for U+{ord(letter):04X} "
                             f"{unicodedata.name(letter, '?')} in {word!r}")
        if letter == "\u0629":
            # Teh marbuta: "h" when the word stops there, "t" when an ending follows it.
            body = "t" if vowel_of(marks, note) else "h"
        if HAMZA_ABOVE in marks and body in ("", "w", "y"):
            body = "ʾ"

        # A SHADDA ON THE FIRST LETTER OF A WORD IS NOT A DOUBLING TO SAY. It is idgham --
        # the previous word's final consonant merging into this one -- so `مِّنۡ` is "min" and
        # `لَّهُۥ` is "lahū". Doubling them produces a word that does not exist.
        doubling = SHADDA in marks and i > 0
        if doubling and body:
            body = body + body if len(body) == 1 else body
        out.append(body)

        vowel = vowel_of(marks, note)

        # AN ALEF THAT STARTS THE ARTICLE IS NOT A MADD SEAT. `وَالإِكْرَامِ` is "wa-l-ikrāmi",
        # not "wā-l-ikrāmi": the alef belongs to "al-", so lengthening the "and" before it
        # invents a long vowel that nobody says.
        starts_article = (nxt is not None and nxt[0] in (ALEF, ALEF_WASLA) and not nxt[1]
                          and i + 2 < len(pairs) and pairs[i + 2][0] == "\u0644")
        if nxt is not None and not nxt[1] and not starts_article:
            if vowel == "a" and nxt[0] in (ALEF, ALEF_MAKSURA):
                vowel = "ā"
            elif vowel == "i" and nxt[0] == YEH:
                vowel, i = "ī", i + 1
            elif vowel == "u" and nxt[0] == WAW:
                vowel, i = "ū", i + 1
        if nxt is not None and nxt[0] == SMALL_WAW:
            vowel, i = "ū", i + 1
        if nxt is not None and nxt[0] == SMALL_YEH:
            vowel, i = "ī", i + 1

        out.append(vowel)
        i += 1

    return "".join(out)


def ending_of(word: str) -> str:
    """The case ending on the last letter, for the words handled as a whole."""
    pairs = units(word)
    marks = pairs[-1][1] if pairs else []
    for mark in marks:
        if mark in VOWELS:
            return VOWELS[mark]
        if mark in TANWIN:
            return TANWIN[mark]
    return ""


def draft():
    """The draft, and everything the script could not justify. Both are returned, because the
    second is the more useful of the two to the person who has to check this."""
    text = json.loads(ARABIC.read_text(encoding="utf-8"))["text"]
    out, doubts = {}, []
    for key, segments in text.items():
        lines = []
        for n_seg, segment in enumerate(segments):
            words = segment.split()
            said = []
            for n, word in enumerate(words):
                flags = []
                said.append(say(word, first=(n == 0), note=flags.append))
                for why in flags:
                    doubts.append((f"{key}[{n_seg}]", word, said[-1], why))
            lines.append(said)
        out[key] = lines
    return out, doubts


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check", action="store_true", help="print the draft and write nothing")
    ap.add_argument("--write", action="store_true", help="fill the en pack")
    args = ap.parse_args()

    made, doubts = draft()
    if args.check or not args.write:
        text = json.loads(ARABIC.read_text(encoding="utf-8"))["text"]
        for key, lines in made.items():
            print(f"\n=== {key}")
            for arabic, words in zip(text[key], lines):
                print(f"   {arabic}")
                print(f"   {' '.join(words)}")
        if doubts:
            print(f"\n=== {len(doubts)} READINGS THE SCRIPT CANNOT JUSTIFY")
            print("    These are guesses. They are listed so the reviewer looks at them first.")
            for where, arabic, said, why in doubts:
                print(f"   {where:18} {arabic:20} -> {said:18} {why}")
        return 0

    pack_path = PACKS / "en" / "pack.json"
    pack = json.loads(pack_path.read_text(encoding="utf-8"))
    # THE PACK NO LONGER HOLDS THIS DRAFT, AND --write MUST NOT PUT IT BACK. Since 5 December
    # 2026 it holds Harry's by-ear version, landed by tools/land_transliteration.py, which is
    # better than this in every way that matters for a learner -- stress, stopping endings,
    # the assimilation this script cannot do. Running --write out of habit would replace a
    # day of his listening with machine output and nothing would look wrong on the screen.
    # This draft lives on only as the bridge tools/align_transliteration.py rebuilds.
    if not str(pack.get("transliterationSource", "")).startswith("DRAFT, generated"):
        print("refusing: the en pack holds a transliteration this script did not write.\n"
              f"  {pack.get('transliterationSource', '')[:120]}...\n"
              "Use --check to see the draft. Nothing was written.")
        return 1
    pack["transliteration"] = {k: [" ".join(w) for w in v] for k, v in made.items()}
    pack["hasTransliteration"] = True
    pack["transliterationSource"] = (
        "DRAFT, generated by tools/make_transliteration.py from the bundled Arabic. "
        "NOT REVIEWED. No tajwid is applied and the pausal forms are not judged. "
        "It exists so a qualified reviewer corrects a page rather than a blank one."
    )
    pack_path.write_text(json.dumps(pack, ensure_ascii=False, indent=2) + "\n",
                         encoding="utf-8")
    print(f"wrote {sum(len(v) for v in made.values())} lines into {pack_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
