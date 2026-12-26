"""A QR code, drawn from nothing: no internet, no library. Bytes, error level M (a seventh of it may be dirty or in glare), up to 106 letters."""
BLOCKS = {1: (16, 10, 1), 2: (28, 16, 1), 3: (44, 26, 1), 4: (64, 18, 2), 5: (86, 24, 2), 6: (108, 16, 4)}      # size: letters of data, of checking in each block, blocks
EXP = [1]*512; LOG = [0]*256
for i in range(1, 255): v = EXP[i-1]*2; EXP[i] = v ^ 0x11d if v > 255 else v
for i in range(255): LOG[EXP[i]] = i
for i in range(255, 512): EXP[i] = EXP[i-255]
def _check(data, n):
    g = [1]
    for i in range(n):
        h = [0]*(len(g)+1)
        for j, a in enumerate(g): h[j] ^= a; h[j+1] ^= EXP[LOG[a]+i] if a else 0
        g = h
    r = list(data)+[0]*n
    for i in range(len(data)):
        f = r[i]
        if f:
            for j, a in enumerate(g): r[i+j] ^= EXP[LOG[f]+LOG[a]] if a else 0
    return r[-n:]
MASKS = (lambda r, c: (r+c) % 2, lambda r, c: r % 2, lambda r, c: c % 3, lambda r, c: (r+c) % 3, lambda r, c: (r//2+c//3) % 2, lambda r, c: r*c % 2+r*c % 3, lambda r, c: (r*c % 2+r*c % 3) % 2, lambda r, c: ((r+c) % 2+r*c % 3) % 2)
def _untidy(m):
    """How hard this one would be for a phone to read: the standard's own four counts."""
    n = len(m); s = 0
    for lines in (m, list(zip(*m))):
        for l in lines:
            run = 1
            for a, b in zip(l, l[1:]): s += (run-2 if run >= 5 else 0) if a != b else 0; run = run+1 if a == b else 1
            s += run-2 if run >= 5 else 0; t = ''.join(map(str, map(int, l))); s += 40*sum(t.startswith(p, i) for i in range(n-10) for p in ('10111010000', '00001011101'))
    s += 3*sum(m[r][c] == m[r+1][c] == m[r][c+1] == m[r+1][c+1] for r in range(n-1) for c in range(n-1)); return s+10*int(abs(100*sum(map(sum, m))/n/n-50)//5)
def code(text):
    """Rows of True (black) and False."""
    b = text.encode('utf-8'); size = next(v for v, (n, _, _) in BLOCKS.items() if len(b)+2 <= n); room, ec, k = BLOCKS[size]
    bits = '0100'+format(len(b), '08b')+''.join(format(x, '08b') for x in b)+'0000'; bits = bits[:room*8]; bits += '0'*(-len(bits) % 8); d = [int(bits[i:i+8], 2) for i in range(0, len(bits), 8)]; d += [(236, 17)[i % 2] for i in range(room-len(d))]
    each = room//k; parts = [d[i*each:(i+1)*each] for i in range(k)]; checks = [_check(p, ec) for p in parts]; out = [p[i] for i in range(each) for p in parts]+[c[i] for i in range(ec) for c in checks]; stream = ''.join(format(x, '08b') for x in out)
    n = 17+4*size; m = [[None]*n for _ in range(n)]
    def eye(r, c):
        for i in range(-1, 8):
            for j in range(-1, 8):
                if 0 <= r+i < n and 0 <= c+j < n: m[r+i][c+j] = 0 <= i <= 6 and 0 <= j <= 6 and (i in (0, 6) or j in (0, 6) or 2 <= i <= 4 and 2 <= j <= 4)
    eye(0, 0); eye(0, n-7); eye(n-7, 0)
    for i in range(8, n-8): m[6][i] = m[i][6] = i % 2 == 0
    if size > 1:
        for i in range(-2, 3):
            for j in range(-2, 3): m[n-7+i][n-7+j] = max(abs(i), abs(j)) != 1
    m[n-8][8] = True; spots = [(8, i) for i in range(9)]+[(i, 8) for i in range(9)]+[(8, n-1-i) for i in range(8)]+[(n-1-i, 8) for i in range(7)]
    for r, c in spots:
        if m[r][c] is None: m[r][c] = False
    free = []; c = n-1; up = True
    while c > 0:
        c -= c == 6
        for r in (range(n-1, -1, -1) if up else range(n)): free += [(r, c-j) for j in (0, 1) if m[r][c-j] is None]
        c -= 2; up = not up
    best = None
    for k, f in enumerate(MASKS):
        t = [list(r) for r in m]
        for i, (r, c) in enumerate(free): t[r][c] = (i < len(stream) and stream[i] == '1') != (f(r, c) == 0)
        v = k; e = v << 10
        for i in range(4, -1, -1): e ^= 0x537 << i if e >> (i+10) & 1 else 0
        e = (v << 10 | e) ^ 0x5412                                          # which mask this is, twice over
        for i in range(15):
            b = bool(e >> i & 1); r = i if i < 6 else i+1 if i < 8 else n-15+i; t[r][8] = b; c = n-1-i if i < 8 else 15-i if i < 9 else 14-i; t[8][c] = b
        t[n-8][8] = True; s = _untidy(t)
        if best is None or s < best[0]: best = s, t
    return best[1]
