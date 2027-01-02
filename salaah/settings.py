"""User settings, kept in ~/.config/salaah/settings.json."""
from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path

PATH = Path.home() / ".config" / "salaah" / "settings.json"


def carried_over(theme) -> str:
    """What the screen mode of an older mat becomes. Light and dark are not offered since night
    came (see theme.py): light is colour now, and dark is night. Nobody is put on auto who did
    not choose it, except a mat whose setting cannot be read."""
    return {"light": "colour", "dark": "night"}.get(theme, theme if theme in ("colour", "night", "auto") else "auto")


@dataclass
class Settings:
    school: str = "hanafi"
    lang: str = "en"
    brightness: int = 100  # 10-100: the monitor's own backlight, over the cable (DDC/CI).
                           # On a monitor that will not take instruction this dims the prayer
                           # screen with a veil instead, which looks darker without saving power.
    # "translation" (the meaning shown beside the Arabic) was a setting of its own until 1.58.
    # It asked the same question as `lang` and could disagree with it, so it has gone; `lang`
    # decides the meaning now, and lang == "ar" means no meaning at all. Old settings.json
    # files may still carry the key -- load() ignores what it does not know, so it just goes.
    #: Whether this mat has agreed to appear on the community map as a dot and a line to
    #: Makkah. OFF UNLESS SOMEBODY TURNS IT ON, and that default is the setting's whole
    #: point: the mat is used by children, in a bedroom, and the family should find the
    #: counting because they went looking for it rather than discover it afterwards.
    #:
    #: Turning it on makes the mat an identifier (salaah/onthemap.py); turning it off
    #: destroys it. NOTHING IS SENT ANYWHERE YET -- there is no service and no address in
    #: this app -- so today this records a decision and creates or removes a file, and the
    #: heartbeat that will honour it is a later release.
    on_the_map: bool = False
    #: 3.41. Mosques near you: our mosque and the Jumu'ah time typed in at home.
    local_mosques: dict = field(default_factory=dict)
    #: 3.41. The World: the places the family keeps. It says where relatives live, so it stays
    #: on this mat and is never sent anywhere.
    our_world: dict = field(default_factory=dict)
    battery_board: bool = False  # a battery board has answered on this mat (3.59): keep looking for it
    saver: bool = False  # Saver chosen on the Battery page, rather than come on by itself: see saver.py
    figure: str = "boy"  # whose posture pictures to show: a set in assets/postures
    #: "colour", "night" or "auto" (night from Maghrib until sunrise): see theme.py. A mat out of
    #: the box is on auto: the first thing it is used for in a day is Fajr, in a dark room.
    theme: str = "auto"
    cursor: bool = True  # show the mouse pointer (turn off in Settings for a touchscreen alone)
    arabic_font: str = "scheherazade"  # a key from render.FONTS
    text_step: int = 0        # how large the Qur'an is set: 0, 1 or 2, chosen by the three A
                              # buttons on the reading bar. Each step is half as big again as
                              # the one before -- see reading.TEXT_STEPS. Kept here rather than
                              # on the Settings screen because it is a thing you reach for
                              # while reading, with the page in front of you.
    surah_columns: int = 3    # how many columns the list of 114 surahs is laid out in: 3, 2
                              # or 1, chosen by the three icons under the banner on that page.
                              # Fewer columns means more room per row, and the words grow to
                              # take it -- see reading.COLUMN_TEXT. Harry: "not everyone has
                              # the same eyesight, this will help to what is good for them."
                              # Kept here, like text_step, because it is a thing you reach for
                              # with the page in front of you rather than a trip to Settings.
    wudu_text_step: int = 0   # the same question for the wu'du steps, which have their own row
                              # of three A buttons beside the arrows. A separate setting because
                              # the two screens are read at different distances -- the Qur'an
                              # sitting down, the wu'du standing at a basin -- and because the
                              # steps give the words less room, so the sizes differ: see
                              # wudu.WUDU_SIZES against reading.TEXT_STEPS.
    # "inset" -- pixels kept clear on every edge for a monitor that cut them off -- went in
    # 1.81. Harry: "get rid of edge of the screen option completely - not needed". It was a
    # remedy for overscan, which is a television's problem rather than a monitor's, and the
    # mat has a monitor. A screen that ever does cut its edges off has the Pi's own overscan
    # settings in /boot/firmware/config.txt, which is where that belongs. Old settings.json
    # files may still carry the key; load() ignores what it does not know, so it just goes.
    main_output: str = ""  # the screen the words went on last time, e.g. HDMI-A-1
    side_output: str = ""  # the 7" posture screen last time; both are worked out if they are wrong
    recitation: bool = True  # play the recorded recitation and follow the words in red
    transliteration: bool = False
    # Show the Arabic written in the reader's own letters, so the words can be SAID rather
    # than understood. Harry, 4 December 2026: "salaah is prayed in arabic this way the user
    # can speak the words."
    #
    # OFF BY DEFAULT, UNLIKE THE MEANING, and that is a content decision rather than a layout
    # one: nobody qualified has read the transliteration yet. A mat that has never been told
    # otherwise shows the meaning, which misleads at worst; it does not volunteer words for
    # somebody to say in prayer. See TransliterationTest.
    #
    # MUTUALLY EXCLUSIVE WITH `meaning` -- one column, one occupant. Enforced in the two
    # setters rather than here, because a dataclass default cannot police a pair.
    meaning: bool = True      # show the meaning beside the Arabic during a prayer.
                              # NOT the "translation" setting that went in 1.58, which asked
                              # WHICH language the meaning was in and so could disagree with
                              # `lang`. This asks only whether to show it, and it is reached
                              # from the prayer screen itself rather than from Settings --
                              # the same kind of setting as text_step, a thing you reach for
                              # with the screen in front of you. Before this, praying with
                              # the Arabic alone meant setting the whole mat to Arabic only,
                              # which took the menus with it.
    volume: int = 80  # 0-100: how loud the recitation is, set by the bar on the prayer screen
    #: THE RING THIS MAT ANSWERS TO, as the Bluetooth address the kernel reports in `uniq`.
    #: Empty on a new mat; written once, the first time a ring is seen, and honoured from
    #: then on.
    #:
    #: Harry asked for this on 3 December 2026 in those words -- "i want to actually bind it,
    #: wont accept anything else" -- after being told plainly that the app had never been
    #: bound to an address and picked whichever Bluetooth device reported a position axis.
    #: He is right that it should be: his mat sits in a house with other Bluetooth things in
    #: it, and a prayer mat that could be driven by a stranger's tablet is not what anybody
    #: wants in a child's bedroom.
    #:
    #: THE WAY OUT IS THIS LINE. The row in Settings is deliberately not clickable, so a ring
    #: that is lost or broken leaves a mat bound to an address that will never answer. Empty
    #: this field in settings.json and the mat learns the next ring it meets. That is an
    #: owner's act over SSH rather than something a child can reach, which is the point, and
    #: it is written into the publishing notes so it is not folklore.
    ring: str = ""
    # "quran_lang" went the same way as "translation" in 1.58. It was the meaning shown beside
    # the Qur'an, set by a row of buttons on the reading bar, and it was the third place the mat
    # asked a question it now asks once. `lang` decides it, and lang == "ar" means the Arabic
    # takes both pages with no meaning beside it.
    azaan: bool = True        # call to prayer when a prayer falls due
    sleep_after: int = 3      # minutes with nothing pressed before the screens go off; 0 never.
    latitude: float = 53.5933     # for prayer times; Bury, Greater Manchester
    longitude: float = -2.2966
    place: str = "Bury"
    # What to show for Fajr and Isha in the weeks when the sun never gets 18 degrees below the
    # horizon -- about 14 May to 30 July at Bury's latitude. "nearest_day" is Aqrab al-Ayyam:
    # the times from the closest date that did have them. "none" leaves them blank, which is
    # what the mat did before. Which convention is right is a question for a teacher.
    high_latitude: str = "nearest_day"
    #: 3.47. Whose way of finding Fajr and Isha (prayer_times.METHODS); "" for Asr follows the school.
    times_method: str = "mwl"
    asr: str = ""
    #: Minutes a prayer is moved, and from which day: {"fajr": [["2027-02-08", 12]]}. See prayer_times.moved.
    times_moved: dict = field(default_factory=dict)
    times_checked: str = ""         # the day a grown-up last said the times are right, "2027-02-06"
    mosque_times: bool = True       # use the mosque's own timetable, where the mat has one (timetable.py)
    #: The Islamic date (hijri.py): moved by a day or two; the months told of, and the ones put off.
    hijri_shift: int = 0
    hijri_seen: dict = field(default_factory=dict)
    hijri_later: dict = field(default_factory=dict)
    special_days: bool = True       # Ramadan and Eid on the home page (special.py)
    qibla_start: bool = True        # show the Qibla compass when the app starts
    qibla_heading: float | None = None   # which way the display faced when last lined up
    compass_declination: float = 0.0     # magnetic to true north, east positive (UK: under 1)
    compass_mounting: float = 0.0        # the compass chip's forward edge vs the display's
    update_url: str = ""       # where to look for updates; empty uses the one built in.
                               # A way to point one mat at a laptop while this is tested,
                               # or to move a mat if the address ever has to change.
    #: Challenge mode (3.25): playing somebody on another mat. BOTH OFF until a grown-up has
    #: chosen a PIN and turned them on, from Settings.
    online_play: bool = False
    online_find: bool = False  # "Find a player": whoever else is waiting, not only a friend
    update_skipped: str = ""   # the version "Dismiss" was last pressed on (3.48)
    parent_pin: str = ""       # salted and hashed
    pin_clears_at: float = 0.0 # "Forgotten PIN?" was pressed: when it goes, a day later (pin.py)
    pin_reset_at: float = 0.0  # when it last went that way, so that the 7" can say so
    pin_time_right: bool = False    # whether the clock had been set by the internet when those were written
    challenge_url: str = ""    # empty uses the one built in; for testing
    pin_forgotten: float = 0.0 # which salaah-forget-pin.txt has been obeyed: see challenge_ui
    game_sounds: bool = True   # the noises the games make (3.27)
    swap_look: bool = False    # in the walking games, a sliding finger points where to look (3.55, looking.py)
    #: Mosque Explorer (3.34): the things found, whether shoes are still on, and its sound switch.
    explorer: dict = field(default_factory=dict)
    #: What has been done in Umrah Explorer, Hajj Explorer and Build upon Five (3.35).
    umrah: dict = field(default_factory=dict)
    hajj: dict = field(default_factory=dict)
    build_five: dict = field(default_factory=dict)
    time_keeper: dict = field(default_factory=dict)
    bridge: dict = field(default_factory=dict)
    living_jigsaws: dict = field(default_factory=dict)
    kaaba_light: dict = field(default_factory=dict)
    mosque_walk: dict = field(default_factory=dict)
    #: The salaah pages (3.38): which parts have been prayed today, for the lamps.
    prayed: dict = field(default_factory=dict)
    #: The family (family.py): who uses the mat, and the children's lamps and time. It never leaves the mat.
    family: dict = field(default_factory=dict)
    #: The Qur'an room (3.38): the place, the ribbons, the surahs opened most.
    quran_places: dict = field(default_factory=dict)
    juz_division: str = "madinah"   # or "indopak", as copies printed in India and Pakistan
    #: The hadith kept under the lamp (3.39), by its key; "" for none.
    hadith_kept: str = ""
    #: Up to five kept and the last opened (3.43): HadithStudy.dump(). hadith_kept is the one
    #: kept before that, carried over once and then emptied.
    hadith_study: dict = field(default_factory=dict)
    #: How many times the house of du'as says a du'a: 1, 3 or 10 (3.40).
    dua_repeat: int = 1
    #: The du'as kept and last opened in the street (3.43): DuaHouse.dump().
    dua_house: dict = field(default_factory=dict)
    #: Star Rally: lantern lengths, the next picture, how well the computer plays (3.40).
    star_rally: dict = field(default_factory=dict)

    @staticmethod
    def load(path: Path = PATH) -> "Settings":
        try:
            data = json.loads(path.read_text())
            # "dim" was how dark to make the screen; "brightness" is how bright to leave it.
            # Carry the old answer across rather than quietly resetting somebody's setting.
            if "dim" in data and "brightness" not in data:
                try:
                    data["brightness"] = max(10, 100 - int(data["dim"]))
                except (TypeError, ValueError):
                    pass
            if "theme" in data:
                data["theme"] = carried_over(data["theme"])
            return Settings(**{k: v for k, v in data.items() if k in Settings.__dataclass_fields__})
        except (OSError, ValueError, TypeError):
            return Settings()

    def save(self, path: Path = PATH) -> None:
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            said = json.dumps(asdict(self), indent=2)
            # WHOLE OR NOT AT ALL (3.58). Written straight over itself, a file the power goes in the
            # middle of is an empty one, and load() answers that with a mat as new: no place, no PIN
            # and nobody's games. So it is written beside, put on the card, and only then swapped in.
            spare = path.with_name(path.name + ".new")
            with open(spare, "w", encoding="utf-8") as f:
                f.write(said)
                f.flush()
                os.fsync(f.fileno())
            os.replace(spare, path)
        except OSError:
            pass
