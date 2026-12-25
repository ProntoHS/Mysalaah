"""The thirty parts of the Qur'an, and where each begins. No Qt.

Two ways of dividing are in print, and they differ in seven places by a few verses: MADINAH, as in the mushaf printed in Madinah, and
INDOPAK, as in those printed in India and Pakistan. The words of the Qur'an are the same in both. Which to use is for the owner's scholar.
"""
MADINAH = ((1, 1), (2, 142), (2, 253), (3, 93), (4, 24), (4, 148), (5, 82), (6, 111), (7, 88), (8, 41), (9, 93), (11, 6), (12, 53), (15, 1), (17, 1), (18, 75), (21, 1), (23, 1), (25, 21), (27, 56), (29, 46), (33, 31), (36, 28), (39, 32), (41, 47), (46, 1), (51, 31), (58, 1), (67, 1), (78, 1))
INDOPAK = tuple({3: (3, 92), 6: (5, 83), 10: (9, 94), 13: (15, 2), 19: (27, 60), 20: (29, 45), 22: (36, 22)}.get(i, s) for i, s in enumerate(MADINAH))
DIVISIONS = dict(madinah=MADINAH, indopak=INDOPAK)
VERSES = (7, 286, 200, 176, 120, 165, 206, 75, 129, 109, 123, 111, 43, 52, 99, 128, 111, 110, 98, 135, 112, 78, 118, 64, 77, 227, 93, 88, 69, 60, 34, 30, 73, 54, 45, 83, 182, 88, 75, 85, 54, 53, 89, 59, 37, 35, 38, 29, 18, 45, 60, 49, 62, 55, 78, 96, 29, 22, 24, 13, 14, 11, 11, 18, 12, 12, 30, 52, 52, 44, 28, 28, 20, 56, 40, 31, 50, 40, 46, 42, 29, 19, 36, 25, 22, 17, 19, 26, 30, 20, 15, 21, 11, 8, 8, 19, 5, 8, 8, 11, 11, 8, 3, 9, 5, 4, 7, 3, 6, 3, 5, 4, 5, 6)

def real(surah, verse=1): return isinstance(surah, int) and isinstance(verse, int) and 1 <= surah <= 114 and 1 <= verse <= VERSES[surah-1]
def juz_of(surah, verse, division='madinah'):
    """1 to 30."""
    return max(i+1 for i, s in enumerate(DIVISIONS[division]) if s <= (surah, verse))
def parts(n, division='madinah'):
    """What is in juz n: [(surah, first verse, last verse)]."""
    d = DIVISIONS[division]; a, b = d[n-1], d[n] if n < 30 else (115, 1); out = []
    for s in range(a[0], min(b[0], 114)+1):
        first = a[1] if s == a[0] else 1; last = b[1]-1 if s == b[0] else VERSES[s-1]
        if last >= first: out.append((s, first, last))
    return out
