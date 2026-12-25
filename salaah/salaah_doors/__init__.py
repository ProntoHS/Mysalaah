"""The salaah pages in 3D: a mosque with an arch for each prayer, a hall with an arch for each part of it, and the walks between.

    from salaah_doors import Arches, Walk, Parts, Prayed, Stage

    Arches   a page: the mosque, or the hall of one prayer. Answers to the same calls as the app's MosqueScreen
    Walk     the walk through an arch. Stands where the app's ZoomVeil stands
    Parts    the 7" screen beside a hall: every part of the prayer, with a line about each
    Prayed   which parts have been prayed today, for the lamps
    Stage    Stage.get() is None if this screen cannot draw it; then keep the drawings

See BRIEF-salaah-doors.md.
"""
from .stage import Stage
from .screen import Arches, Walk, PRAYERS
from .side import Parts, load_words
from .prayed import Prayed
