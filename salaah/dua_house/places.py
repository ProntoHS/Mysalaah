"""The street: where each kind of du'a waits, and where you stand to look at it. No Qt.

One long house with its rooms in a row and its front open at z 0; a garden with a gate before it, and a car and a mosque after it. It is seen in three parts, one screen each.
You are at +z. The ground is y 0; one is about a metre. The rooms are given where they stood when the house had two floors, and moved from there all together: see moved()."""
UP, DOWN = 2.95, .20                       # the two floors, as they were
MOVE = dict(bed=(-5.425, -2.75, 0.), pray=(-5.175, -2.75, 0.), forgive=(-5.365, -2.75, 0.), books=(-5.705, -2.75, 0.), desk=(-5.735, -2.75, 0.), kitchen=(2.975, 0., 0.), sofa=(3.075, 0., 0.), vase=(3.025, 0., 0.), seat=(2.775, 0., 0.), shelf=(2.555, 0., 0.), door=(2.625, 0., 0.), gate=(-4.6, 0., 0.), car=(15.17-11.35, 0., -3.45), mosque=(4.15, 0., 0.), dawn=(-.40, -2.74, .36), dusk=(.40, -2.74, .36))
#: the three parts of the street, from the left, and which kinds are in each
STOPS = (('protection', 'waking', 'sleep', 'prayer', 'forgiveness'), ('knowledge', 'guidance', 'morning', 'food', 'evening', 'family', 'gratitude'), ('worry', 'health', 'home', 'travel', 'mosque'))
IN = dict(protection='gate', waking='bed', sleep='bed', prayer='pray', forgiveness='forgive', knowledge='books', guidance='desk', morning='dawn', evening='dusk', food='kitchen', family='sofa', gratitude='vase', worry='seat', health='shelf', home='door', travel='car', mosque='mosque')
STOP = {k: i for i, l in enumerate(STOPS) for k in l}

#: kind: (what stands there, in stage.py; its name's place; the box to tap, as x0, y0, x1, y1 at a depth z; the middle of what you look at when you go to it, and how far off you stand)
PLACES = {
    'morning':     dict(parts=('attic',), name=(-1.55, 5.68, .16), tap=(-2.35, 5.60, -.80, 6.95, .1), look=(-1.55, 6.25, .05), off=2.5),
    'evening':     dict(parts=('attic',), name=(1.55, 5.68, .16), tap=(.80, 5.60, 2.35, 6.95, .1), look=(1.55, 6.25, .05), off=2.5),
    'waking':      dict(parts=('waking', 'panes'), name=(-3.02, UP+2.02, -2.20), tap=(-4.15, UP+.35, -2.62, UP+2.45, -2.4), look=(-3.22, UP+1.25, -2.4), off=3.7, step=0.25),
    'sleep':       dict(parts=('bed', 'bedlamp'), name=(-2.42, UP+.30, -.80), tap=(-3.50, UP-.02, -1.40, UP+1.55, -1.0), look=(-2.55, UP+.62, -1.30), off=4.3, step=-.10),
    'prayer':      dict(parts=('pray', 'praylamp'), name=(-.40, UP+.34, -.18), tap=(-1.28, UP-.02, .40, UP+2.45, -1.2), look=(-.28, UP+.85, -1.5), off=4.2, step=0.1),
    'forgiveness': dict(parts=('forgive',), name=(.86, UP+1.20, -1.60), tap=(.42, UP-.02, 1.33, UP+2.45, -1.6), look=(.90, UP+.75, -1.6), off=3.6, step=-0.25),
    'knowledge':   dict(parts=('books',), name=(2.36, UP+.24, -1.95), tap=(1.45, UP-.02, 2.98, UP+2.45, -2.2), look=(2.36, UP+1.12, -2.3), off=3.8, step=0.2),
    'guidance':    dict(parts=('guide', 'guidelamp'), name=(3.52, UP+.36, -.66), tap=(2.98, UP-.02, 4.15, UP+2.45, -1.3), look=(3.50, UP+1.00, -1.45), off=3.7, step=-0.3),
    'food':        dict(parts=('food',), name=(-3.05, DOWN+.30, -.22), tap=(-4.15, DOWN-.02, -2.00, DOWN+2.45, -1.2), look=(-3.10, DOWN+.92, -1.1), off=3.7, step=0.35),
    'family':      dict(parts=('family',), name=(-.80, DOWN+1.36, -1.80), tap=(-1.88, DOWN-.02, .22, DOWN+2.45, -1.6), look=(-.72, DOWN+.85, -1.5), off=4.3, step=0.1),
    'gratitude':   dict(parts=('thanks',), name=(.50, DOWN+.62, -1.40), tap=(.24, DOWN-.02, 1.00, DOWN+2.45, -1.7), look=(.62, DOWN+1.10, -1.7), off=3.2, step=-0.25),
    'worry':       dict(parts=('worry', 'panes'), name=(2.08, DOWN+.30, -1.60), tap=(1.12, DOWN-.02, 2.60, DOWN+2.45, -2.1), look=(1.98, DOWN+1.10, -2.2), off=3.8),
    'health':      dict(parts=('health',), name=(2.70, DOWN+1.06, -2.00), tap=(2.62, DOWN+.88, 3.18, DOWN+1.72, -2.3), look=(2.96, DOWN+1.36, -2.35), off=2.4, step=-0.1),
    'home':        dict(parts=('door',), name=(3.64, DOWN+.72, -2.20), tap=(3.05, DOWN-.02, 4.18, DOWN+2.30, -2.3), look=(3.58, DOWN+1.05, -2.35), off=3.9, step=-0.45),
    'protection':  dict(parts=('gate',), name=(-6.58, 1.62, .20), tap=(-9.2, -.05, -4.65, 2.60, .0), look=(-6.60, .95, -.2), off=5.2),
    'travel':      dict(parts=('car',), name=(5.15, 2.16, 3.9), tap=(3.55, -.10, 6.75, 2.10, 4.0), look=(5.15, .95, 3.6), off=4.6),
    'mosque':      dict(parts=('mosque',), name=(7.55, 2.88, -2.05), tap=(5.95, -.05, 9.75, 6.40, -2.6), look=(7.75, 2.45, -3.0), off=9.0),
}
#: where each name is, on a screen of 1920 x 1080 before its part of the street
NAMES = dict(protection=(305, 640), waking=(915, 490), sleep=(975, 868), prayer=(1432, 790), forgiveness=(1660, 655), knowledge=(376, 505), guidance=(572, 868), morning=(515, 345), food=(945, 868), evening=(1402, 345), family=(1375, 615), gratitude=(1626, 765), worry=(337, 812), health=(425, 668), home=(617, 740), travel=(1140, 812), mosque=(1585, 378))
def moved():
    """Every place, moved to where it is now."""
    for k, p in PLACES.items():
        dx, dy, dz = MOVE[IN[k]]
        x, y, z = p['look']; p['look'] = x+dx, y+dy, z+dz; x, y, z = p['name']; p['name'] = x+dx, y+dy, z+dz; a, b, c, d, z = p['tap']; p['tap'] = a+dx, b+dy, c+dx, d+dy, z+dz
moved()
KINDS = ('morning', 'evening', 'sleep', 'waking', 'food', 'home', 'mosque', 'travel', 'prayer', 'protection', 'forgiveness', 'guidance', 'gratitude', 'family', 'health', 'worry', 'knowledge')      # the app's own order
#: small things are looked for first, so that a big one behind them does not take the tap
TAPS = sorted(KINDS, key=lambda k: (PLACES[k]['tap'][2]-PLACES[k]['tap'][0])*(PLACES[k]['tap'][3]-PLACES[k]['tap'][1]))
