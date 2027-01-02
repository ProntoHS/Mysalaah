# Salaah — mat display prototype (Raspberry Pi 4B + 16" touchscreen, optional 7" posture screen)

A full-screen, touch-and-button prayer guide. Choose a prayer by touch; step through it with the
Bluetooth ring or shutter button. It starts by itself when the Pi turns on.

## Set up (once)

1. With Raspberry Pi Imager, put **Raspberry Pi OS (64-bit)** with desktop on a microSD card.
   In the Imager settings, set a username, password and your Wi-Fi.
2. Plug the monitor into the Pi: HDMI for the picture, USB for touch. Boot the Pi.
3. Copy this `salaah-pi` folder to the Pi (a USB stick is easiest), e.g. into your home folder.
4. Open a Terminal in the folder and run: `./install.sh`
5. Pair the ring (and/or AB Shutter3) with the Bluetooth icon at the top of the screen.
   Put the ring in camera/shutter mode if it has modes.
6. Reboot. The app starts full screen.

## Using it

- **Touch:** the main screen is a mosque with an arch for each prayer. The time shows on the
  dome and a sun or moon crosses the sky behind it as the day goes on. Along the top is a black
  banner with the place, the times, and a red cog for Settings. The prayer that may be prayed right
  now has **its time in green** there, and **its name on the arch in green** too. Behind the
  mosque, a few stars twinkle after dark and a few birds flutter across by day; they move five
  times a second and only while the main screen is on show, so they cost the Pi nothing the rest
  of the time. Between sunrise and Dhuhr no prayer is due, so nothing is
  green and the two minaret tops glow instead. Tap an arch and the mosque swells towards that
  arch and dissolves, as though you had walked into it; behind it are the prayer's
  units, as arches too — "4 Sunnah", "4 Fardh" and so on — as many as that prayer has.
  Tap one and it walks into that arch in turn, coming out at the first screen of the prayer.
  The button top left of that screen says **Menu**, the same word as everywhere else in the
  app, so there is only ever one way back out.

  The walk takes a second and is only a picture laid over the top: the screen
  underneath has already changed before it starts, so it can be interrupted, or fail to run at
  all, without ever leaving you on the wrong screen. A touch or a button press during it clears
  the picture at once, so there is no waiting for it. It is paced by the clock rather than by
  frames, so a busy Pi drops frames instead of running it in slow motion. If it does judder,
  raise `COARSE` in `ZoomVeil` (`salaah/mosque.py`) from 2 to 3: the picture is then taken at a
  third of full size, which quarters the work again and is not visible at this speed.
- **Ring or shutter button:** a click moves to the next step. Volume Down (the second button on
  some remotes) goes back. A press held longer than one second is ignored, so a palm resting on
  the ring in sujood doesn't turn the page.
- **Four presses of the D01 ring's volume buttons in a row, each the opposite of the one before**
  (up, down, up, down, or down, up, down, up; each within one and a half seconds of the last;
  since 2.76) asks the same question as holding the power button: Restart app, Sleep or Yes
  (shut down). The volume ends up where it started. Up and down on their own are just volume. It
  is not a hold because the ring cannot report one: a press is a finished swipe and letting go
  sends nothing, so a held button and a tapped one look the same. Once the box is up, the volume
  buttons step through the three and the middle button chooses; nothing is chosen until a volume
  button is pressed, and the box answers "no" by itself after ten seconds. **Not during a
  prayer**, where the four presses are not counted. The middle button is not used for this: the
  ring switches itself off when its middle button is held, so the app never hears of it.
- **Power button:** a click puts the mat to sleep — both screens off — and the next click wakes it
  at the main menu, with the 7" back on the Qibla, however it was left. It works from any screen,
  a prayer included, which also makes it the way out of anything that has stopped behaving. See
  **Sleep** below, which has to be set up once or the Pi will shut down instead.
- **Touch during a prayer:** the right two-thirds of the screen goes forward, the left third back.
- **Leaving mid-prayer without the screen:** click twice quickly and it asks "Leave the prayer?".
  One more quick click leaves; pause, then click, and it carries on exactly where you were. Going
  back from the first page also leaves. A hold is deliberately ignored, because a palm resting on
  a ring in sujood looks exactly like one.
- **Menu** (the red button, top left) leaves the prayer. Where a recitation is said more than
  once, a black circle in the top right corner inside the picture frame says how many times: X3
  in ruku and sujood, X2 for *rabbi ghfir li* and the salam. With the recitation on, the recording plays that many
  times, with a short breath between, and the red follows each one.
- **Volume** is the rectangle in the top row, beside the rakat: ten blocks filled black up to
  the level. Tap or
  drag anywhere along it. All the way down is silence, and switches the recitation off; turning it
  up switches it back on. A change takes effect on the next screen, so a verse being recited is
  never cut off part way through.
- **When a fardh prayer finishes:** after the salam, *astaghfirullah* (X3) and Ayat al-Kursi,
  sitting. Then the
  dhikr, counted on beads. The salam dua runs across the top, the tahlil across the bottom, and
  between them three beads on a cord — سبحان الله, الحمد لله, الله أكبر — each with its count
  underneath. The bead being said has its name in red; every click takes one off it, and at
  nought it fills in **green** and the next name turns red. The counts underneath are in red. With the recitation on, the top dua is
  recited as the screen appears, each click plays that bead's recording (Subhan Allah,
  Alhamdulillah or Allahu akbar), and after the ninety-ninth the bottom dua is recited, each with
  its words turning red. Going back steps into the prayer again; Menu leaves. The counts start
  again at 33 with the next fardh prayer. The words are in `assets/content/core/arabic.json`
  (keys named in `core/dhikr.json`), the counts in `core/dhikr.json`.
- **When a sunnah, nafl or witr prayer finishes:** a saying of the Prophet on the left and a short
  passage of the Qur'an on the right, each under a white-on-black heading, in Arabic with its
  meaning and its reference underneath, separated by a thin line. **The Arabic and its meaning are
  lettered the same size**, and both columns agree on that size: it is the largest at which all
  four blocks of words still fit, worked out for the pair of the day rather than fixed, so it
  comes out between about 55px and 88px. That makes the meaning something you read from the mat
  rather than a caption under the Arabic, and it is why the heading is now the smaller of the
  two — it labels the passage instead of competing with it. Each column hangs from its heading,
  so the two first lines stay level however differently long the passages are. The same pair all
  day, a different pair tomorrow. There is no "prayer complete" heading: the two passages are the
  screen. The Menu button leaves. The top bar names the prayer on the left and puts the rakat
  straight after it in a box of its own — "Dhuhr, 2 Nafl" then "Rakat 2 of 2", read as one
  phrase rather than one at each end of the bar — with the prayer's name in Arabic in the centre
  and a large dot on the right: green when a button is connected, red when not. All three boxes
  are the same height.
- **Settings:** the red cog on the banner. Two columns, each choice a circle that fills in solid
  when it is the one in use: school, language, Arabic lettering, the
  recitation, screen dimming, screen colours, screen edge, mouse pointer, the Qibla and
  connected buttons, and the version at the foot. The prayer times and the place they are worked
  out for are not repeated here; they are along the top of the main screen, which is one tap
  away. Where to set the place is in this README, under Prayer times. Language, the translation and the screen
  colours are dropdowns; the rest are circles. The red **Main screen** button, top right,
  goes back to the mosque. There is deliberately no way out to the desktop: the mat is the
  product, and there is nothing behind it to go to. With a keyboard: Esc goes back, Ctrl+Q
  quits, which is how to get out of it while working on it. On a screen too short to show
  everything, Settings scrolls.

## Screen colours (light and dark)

Settings → **Screen colours** has three choices:

- **Automatic** (the default): white on black from Maghrib until sunrise, black on white by
  day. It uses the prayer times the app already works out for your place. If the time comes
  mid-prayer, it waits until the prayer is over, so the screen never flips while you pray.
- **Light: black on white**, always.
- **Dark: white on black**, always.

In the dark, the words and lines are white on black. The posture pictures and the mosque are
turned over too, so it becomes a white mosque on a black sky with the time in black on the
white dome. Colours that mean something stay the same: the lit arch is still gold, the
compass still turns green, the Kaaba is still black (with a white edge). The red of the word
being recited is a little brighter so it shows up on black. Choosing in Settings changes the
screen straight away. A black screen has less glare in a dark room. On an LCD monitor the
backlight stays on either way, so for battery the monitor's own brightness matters more.

## The Kaaba on the home page (3.52)

In the colour and night looks the home page has Harry's painted Kaaba, black with its gold band, in the same two films as before
(`front-parchment.webp`, `front-colour.gif`): the name turns over through its ten languages exactly as it did. Behind the Kaaba is a
soft light (`glow-parchment.webp`, `glow-colour.webp`) that comes and goes once in eight seconds. The Kaaba is cut out of the light,
so the Kaaba itself never changes. `FrontDoor.HALO` is how slow it is, `HALO_LEAST` how faint it gets; `HALO_LEAST = 1.0` keeps it still.
Only the part the light reaches is painted again, and nothing while the mat sleeps. The special days' pages have the new Kaaba on their
card, without the light. The light and dark line themes are as they were. Tests: `tests/test_home_kaaba.py`.

## Light the Letters, made again (3.53)

Lanterns drift over a sleeping town and a voice asks for a letter. The child slides the lamp along the ground and lets go, and a beam of
light goes straight up from it. The lantern with that letter is lit, and one more light comes on in the town. A wrong one sways and says its
own name, and the question comes again; after two wrong ones the right one begins to glow. A beam that meets nothing leaves a star. The row
comes a little lower at each turn and floats up again when it is low (`PACE`, `LOWEST`). After the twenty-eighth letter one big lantern comes,
whose letter keeps changing: caught on the right one three times, it opens the door of the mosque. No clock, no score, nothing to lose.

* **Find the letter:** 3, 5 or 7 lanterns at a time, each quicker than the last. With 3 none looks or sounds like another; with 7 many do.
* **Learn the letters:** the alphabet, seven at a time from the right, hanging still. A touch sends the light up and says the name.
* The 7" has the letter's name, "Say it again", the whole alphabet with the lit ones in gold (touch one to hear it) and the two ways to play.
* The letter asked for is never shown on the big screen. The ring: up and down put the lamp under a
  lantern, where it stays, and the middle sends the light, or asks again when it is under none.

`salaah/light_letters.py` has `Rules` (no Qt) and `Screen`; the 7" is `light_letters_side.py`. The pictures and the voice are in
`assets/light-letters`: the town is `special-days/ramadan-night` with its lamps out and with them lit, and `sounds/01-alif.wav` to
`28-ya.wav` are Harry's recording cut into twenty-eight. To change one, put a file of the same name in its place (WAV, 44100, one channel).
`Effects.say` plays a word and stops the one before it, and is as quiet as the other game sounds in a call to prayer, in sleep and when
sounds are off. The game of 3.23, with its waves and flames, is gone, and so is `assets/children/lightletters`.
Tests: `tests/test_light_letters.py`.

## The release check counts (3.54)

`tools/check_release.py` shows how far the download has got, on one line, so a long one no longer looks stuck.
Tests: `tests/test_check_progress.py`.

## Five small changes, and a download that carries on (3.53)

* The "Well done" popup and its recording after Light the Letters and Star Rally are off, not removed: `WELL_DONE = True`
  on the window brings them back.
* With sleep set to Never, the mat returns to the home page after 15 minutes untouched. It stays where it is while the
  radio is on, a passage is being recited, the call to prayer is sounding or an update is running.
* The enlarged globe on the World page is 5% smaller, the radio page arrows sit where they do on Knowledge and
  Children, and a touched Prophets tile goes blank as those tiles do.
* A download that is cut off, or runs below 10 KB a second for a minute, is dropped and carries on from where it got
  to. It gives up after three attempts that each bring less than 1 MB. This works only for updates made from 3.53 on.

## Tidying the two screens (3.52)

**Nothing on the big screen that the 7" has already.** `OurWorld` and `LocalMosques` take `side=True` when there is a 7", as the Qur'an room
and the study do. The World then has no buttons on the big screen: the earth stands in the middle, larger than the page is high, with the towns
the prayer has just reached beside it (`Sheet.slim`). Mosques near you keeps the picture map, the address and the code (`_slim`); the
star, Nearer, Further away and the Jumu'ah time are on the 7". The Close on the du'a street is on the 7" only
(`Panel(close=True)`). Without a 7" all three are exactly as they were. Tests: `tests/test_two_screens.py`.

**The menus' `<` and `>`** stand 62 lower than in 3.43 (`pager.AT`), under the names of the upper row and never over one. Their size and
how far they can be seen through are the same. The radio's stay half way down.

**The small four-pointed sparkles** on the tiles of the 7" menu, Knowledge and Children, and on the Nasheeds station, are round dots, in every
look. They could be taken for crosses. New tiles should have none. The small wheel on the Settings tile is whole.

## Interface language

Settings → **Language** is a dropdown: **English**, **Español**, **Français**, **中文**,
**हिन्दी**, **اردو**. It changes the menus, Settings and the prayer screen's own words. Urdu is
right to left, so the whole interface mirrors: headings move to the right, and on the prayer
screen the "back" third of the screen is the right-hand third, since that is the edge Urdu
starts from.

Each language is listed under its own name, so that one dropdown holds four scripts at once and
no single face covers it. Every row carries the face its own letters need, and so does the shut
box. Anything else that letters a menu word is handed the same face: the whole stylesheet
(`pack_face`), and the unit arches, which are painted rather than styled. Chinese and Hindi get
a bundled face because Raspberry Pi OS has neither script — see `assets/fonts/README.md`.

**The menus and the translation are still two separate settings.** All six languages are now
available for both, but they are chosen independently: the menus can be in English with the
translation in Chinese, or the other way round. Each interface language is 155 strings in
`assets/content/packs/<lang>/pack.json`; a test checks that every pack has the same keys as the
English one and that no translated string has lost a `{gap}` the app needs to fill in.

Spanish, Chinese and Hindi were written for this app and are drafts, like the French and Urdu
before them. They need a native speaker's eye.

Anything a language pack is missing falls back to English, so nothing can come out blank. The
French and Urdu interfaces were written for this app and are drafts; the prayer names on the
mosque itself are part of the artwork and stay in English for now.

## Who is shown in the pictures

The posture pictures live in `assets/postures`. A folder inside it is another set of the same
pictures, named by its folder: `assets/postures/girl/standing_folded.png` and so on. When there
is more than one set, Settings grows a **Who is shown** row (Boy / Girl).

A set does not have to be complete. Any picture it is missing falls back to the original of the
same name, so a half-finished set still works and can be filled in a few at a time.
`assets/postures/girl/README.md` lists the file names and what each posture is.

**Nothing else asks.** The Bridge of Salaah shows the same child on its stones, and no longer has a
"Whose pictures?" of its own. The Knowledge pages follow the setting too: a page drawn again for the
girl goes in `assets/content/topics/<topic>/films/girl/` under the same name (`03.webp`), and any page
that is not there is the one everybody has. Hands, arms and feet are anybody's and need no second
picture. Wu'du has hers for the mouth, nose, face, head and ears, and the five pillars for the Shahadah
and, since 31 December 2026, the sujood. **Her sujood is drawn the way the boy's is, and no scholar has checked it yet**:
in the Hanafi school a woman's is closer to the ground.
The picture menu is `01.webp`, with `01-rtl.webp` for Arabic and Urdu; send both.

The girl's set is complete. Her qunut picture is her standing folded one, because that is the
same pose — the boy's `qunut.png` is likewise a second drawing of the folded stance.

> **Needs checking.** Her pictures were drawn from the boy's, pose for pose. In the Hanafi
> school a woman's positions are not the same as a man's — the ruku, the sujood and the sitting
> all differ — so these need going over with someone qualified before anyone learns from them.


To prepare drawings for a set — clear the "Made with AI" badge, reduce them to plain black on
white, trim the blank space and work out the sizing — run:

    python3 tools/build_postures.py path/to/drawings assets/postures/girl

Name each drawing after its posture (`ruku.png` and so on); anything else in the folder is
ignored.

## The arch on the unit screen

The arches that stand for a prayer's units ("4 Sunnah", "4 Fardh") are **drawn**, not pictured,
so a prayer can have as many as it has units and each can carry its own number and name. They
are drawn from two grayscale masks in `assets/mosque`:

| File | What it is |
|---|---|
| `arch-outer.png` | the whole arch, painted in the outline colour |
| `arch-inner.png` | the panel inside it, painted on top |

The gap between the two is what you see as the outline, and both are painted straight off the
theme: the arch is an outline on the page it sits on, white inside by day and black inside after
dark, rather than a panel in a shade of its own. Both masks come from one clean drawing of the
arch as a solid shape:

    python3 tools/build_arch.py path/to/arch.png

That gives the outline an even width all the way round, instead of following whatever the
drawing's own line happened to do. Use the largest drawing you have: the masks are saved 1400
pixels tall, and the shrinking is what smooths the edges. The first pair were traced off the
mosque picture at 683 x 1000 and had a ragged edge, which is what showed as fuzziness on screen.
`--border` sets the outline's width as a fraction of the arch's width (0.036 by default) and
`--height` what the masks are saved at. The base is deliberately left open, so the arch stands
on the ground rather than being closed along the bottom.

## The painted mosque and hall (3.50)

The salaah pages show Harry's paintings in place of the 3D mosque and hall. Everything else about those pages is as it was: the
words, the green name, the lamps for the parts already prayed, the taps, the 7".

He painted three pictures: the mosque by day, an empty hall, and one arch. The night, the Fardh and Witr arches and the lit lamps
were made from those. They are in `assets/salaah-doors/painted/`, and `salaah/salaah_doors/painted.py` puts them together:

- **The time** is on a small sign on the band of tiles over the middle arch. The dome is left as he painted it.
- **Outside**, the sky, sun, moon and stars are drawn for the hour behind the mosque, which goes from its day picture to its night one.
- **Inside**, there are as many arches along the wall as the prayer has parts, one to eight. Fardh is gold and Witr is green, and both
  stand taller than the rest.
- **The way in** (`Glide`) brings the wall towards you until the arch goes by. It is drawn on the graphics chip, by the same `Walk`.

The 3D pages are still here. They are used in the old light and dark line themes, and wherever a painting is missing or cannot be
read. `Arches.paintings = False` brings them back everywhere.

## Translation beside the Arabic

Settings → **Translation beside the Arabic** is a dropdown, so the page stays the same size
however many languages are added: *Arabic only* (the default), *English*, *Français*, *اردو*,
*Español*, *中文*, *हिन्दी*, and any personal file (below). It takes effect from the next prayer
started.

- The Arabic is on the right and its meaning on the left, verse level with verse, so the eye
  can go straight across. Each verse starts on the same line on both sides, and a thin line runs
  down the middle between the two, the same colour as the words. It runs the full height of
  every screen, so it stays put rather than growing and shrinking with the amount of text.
- The intention screen is written in the chosen language ("J'ai l'intention d'accomplir 4
  rak'ats fardh de Dhuhr").
- With the recitation on, the translation follows the Arabic voice. As each Arabic word turns
  red, the stretch of the translation at the same point in the verse turns red with it. The
  two languages order their words differently, so this is a good guess, not a word-for-word
  match.
- The beads screen stays Arabic only for now.

Where the words come from (also recorded line by line in `assets/content/translations/*.json`):

| | Qur'an passages | Duas and dhikr |
|---|---|---|
| English | plain modern English written for this app, draft | written for this app, draft |
| Français | Albert Kazimirski, 1840 (out of copyright) | rédigé pour l'application, brouillon |
| اردو | Fateh Muhammad Jalandhry, 1929 (out of copyright) | written for this app, draft |
| Español | written for this app, draft | written for this app, draft |
| 中文 | written for this app, draft | written for this app, draft |
| हिन्दी | written for this app, draft | written for this app, draft |

Urdu is written in the Arabic script, so its column runs right to left like the Arabic and is
set in the same face. Its duas need checking by an Urdu speaker.

Every modern published English translation (Saheeh International, Abdel Haleem, The Clear
Qur'an) is in copyright and would need the publisher's permission for a product. The
out-of-copyright ones are archaic ("Thee (alone) we worship"). So the English here is written
plainly for this app, which is free of both problems. Pickthall's 1930 wording was used up to
v0.47 and dropped as too old-fashioned.

**Spanish, Chinese and Hindi are written for this app from end to end**, because unlike French
and Urdu there is no usable free translation in any of the three. Every Spanish translation in
circulation is in copyright; the only public-domain one (Joaquin Garcia Bravo, 1907) is an
indirect rendering of Savary's French that survives only as uncorrected OCR with its verses
numbered one behind. Ma Jian's Chinese is in copyright until 2029 at the earliest and 2048 in
the UK, and Wang Jingzhai's (out of copyright since 1999) has never been digitised. Every Hindi
translation in circulation is in copyright, and the one pre-1930 Hindi Qur'an (Ahmad Shah, 1915)
has never been digitised either. So all three are plain modern prose written here: legally clean
to ship, and drafts that need a native speaker's eye before anyone learns from them. Spanish
uses "Dios" as the French uses "Dieu"; Chinese uses 安拉 and simplified characters; Hindi is in
Devanagari.

If you would rather see a published rendering in one of these languages, put it in a
`*.personal.json` file (below) rather than in a shipping one. QuranEnc publishes an explicit
permission to redistribute its translations subject to attribution and version conditions
(quranenc.com, keys `spanish_garcia`, `chinese_makin`, `hindi_omari`); that is a real written
grant, but it is a publisher's text, so it stays out of anything sold or given away.

Chinese is written without spaces between words. A verse would therefore arrive as one
unbreakable "word" that neither wrapped nor followed the voice, so a run of Han characters is
broken into its characters instead (`wrappable` in `salaah/render.py`) — which is where Chinese
breaks its lines anyway, and gives the red something to move along.

The French Fatiha and Ayat al-Kursi were taken from Wikisource. Surahs 108, 112, 113 and 114
were entered from the Kazimirski text and should be checked against a printed copy. Everything
in both languages needs checking by a qualified reviewer before anyone relies on it. English
says "Allah" throughout; the French says "Dieu", as Kazimirski does.

### Personal translations (not for a device you sell)

A file named `*.personal.json` in the same folder is treated as private: it appears in Settings
like any other, and the app prints a warning at start-up naming it. Two are included, both for
one household's own use:

| File | Qur'an passages |
|---|---|
| `en-clear.personal.json` | The Clear Qur'an, Dr Mustafa Khattab |
| `fr-clair.personal.json` | Le Noble Coran, Rashid Maash |

Both are modern, in copyright, and downloaded from `github.com/fawazahmed0/quran-api`. Private
use on your own device is what the publishers allow; a device **sold or given away** with these
files on it would need the publisher's written permission. So:

    rm assets/content/translations/*.personal.json

before packaging anything for anyone else. The duas and dhikr in those files are the app's own
draft wording, not the publisher's.

To add a language: copy `en.json` to a new file named for the language (e.g. `ur.json`),
translate the lines keeping the same number of lines per recitation, and set `"dir": "rtl"`
for a right-to-left language. It then appears in Settings.

## Two screens: the 7" posture screen

A second screen, a 7" 1024 x 600 touchscreen stood upright beside the main one, takes the posture
posture picture, as large as the screen allows, with the X2 / X3 circle in its top right
corner. The main screen then gives its whole width to the words, and the volume bar sits in its
top row beside the rakat.

- **Between prayers** the 7" shows the Qibla compass, from the moment the app starts. The main
  screen comes straight up with the mosque, so nothing has to be pressed first. Once the mat is
  lined up the compass turns green and stays up, still watching, because the mat can be moved; a
  touch on it does nothing, so it cannot be knocked off by accident.
- **During a prayer** it shows the posture picture, filling the screen.
- **After the prayer**, back to the compass.
- Turning the compass off in Settings (**Qibla, Don't show**) gives the 7" back to the standing
  figure between prayers.
- Dark and light apply to both screens, and so does **Dim the prayer screen**.

With no second screen plugged in, the app works as before, with the picture on the left of the
main screen.

**Setting it up (once):**

1. Plug the **16" into HDMI 0**, the micro-HDMI socket next to the power socket, and the **7"
   into HDMI 1**. Each needs a micro-HDMI to HDMI cable. Plug the 7"'s touch USB into the Pi.
   **The sockets can be either way round.** The app recognises the 7" by its shape (about
   1024 x 600, upright or flat) and gives the words to the largest screen left over, so it comes
   out the same way round on every boot however the cables went in.
2. Turn the 7" upright: **Raspberry Pi menu, Preferences, Screen Configuration**, right-click the
   7" screen (HDMI-A-2), **Orientation**, then **right** or **left** to suit how it stands.
   Apply. The app then sees a 600 x 1024 screen.
3. Tie each touchscreen to its own screen, or a touch on the 7" lands on the 16". Newer
   versions of Screen Configuration have a **Touchscreen** menu for this. If yours doesn't:
   run `libinput list-devices` to find the 7"'s touch name, then add this line inside
   `<labwc_config>` in `~/.config/labwc/rc.xml`, and log out and back in:

   ```
   <touch deviceName="NAME FROM LIBINPUT" mapToOutput="HDMI-A-2" />
   ```

   Do the same for the 16"'s touch with `HDMI-A-1`.
4. Plug both screens in before the Pi starts. A screen plugged in later is picked up next time.

**If a window lands on the wrong screen**, or both windows pile onto one screen, the desktop is
placing them itself and ignoring the app. That happens on Wayland, which newer Raspberry Pi OS
uses by default. In order:

1. See what the Pi reports, and what the app makes of it:
   ```
   ./run.sh --list-screens
   ```
   It prints each screen's name (such as `HDMI-A-1`), its size, the session type, and which
   screen it would use for what. Screens chosen by name are remembered in Settings, and forgotten
   again if they stop making sense (names can come back in a different order after a reboot).
2. Say which screen is which, using those names:
   ```
   ./run.sh --main-output HDMI-A-1 --side-output HDMI-A-2
   ```
   A few seconds after it starts, the app prints which screen each window really landed on, so
   you can see whether the desktop took any notice.
3. If a window still lands on the wrong screen, stop asking the desktop at all. This covers
   each screen with a borderless window of its own, which no desktop can move:
   ```
   ./run.sh --main-output HDMI-A-1 --side-output HDMI-A-2 --cover-screens
   ```
4. Another thing worth trying is the X11 layer, which lets an app place its own windows:
   ```
   QT_QPA_PLATFORM=xcb ./run.sh --main-output HDMI-A-1 --side-output HDMI-A-2
   ```

Options: `./run.sh --side-screen off` ignores a second screen. `--side-screen window --windowed`
tries the two-screen layout on one monitor, with the 7" as a 600 x 1024 window.

## Qibla compass

**On.** With a 7" screen the compass lives there: it comes up as the app starts, the mosque
comes up on the main screen at the same time, and it keeps watching between prayers. With one
screen only, it shows before the main screen and a press goes on to the mosque. To take it out
altogether, set `QIBLA = False` near the top of `salaah/ui.py`; to turn it off without that,
use **Qibla, Don't show** in Settings.

The pointer at the top is the way the display (and so the mat) faces; the Kaaba sits on the rim in its true direction, worked
out from the location in Settings (118.5° from north from Bury). Turn the display until the
Kaaba is under the pointer: the band turns green, and after two seconds the main screen comes up
by itself. **A press of the ring, or a touch, always goes straight on.** Anything within 10°
counts as facing the Qibla.

It remembers which way the display faced when it was lined up, and next time only asks again
if the display has been turned more than 15° since. Settings has **Qibla**: the bearing, whether
a compass is fitted, *Show when the app starts* or *Don't show*, and a **Show the Qibla** button.

**No compass fitted** — which is the intended arrangement, not a gap waiting to be filled. A
compass inset into the mat's frame, at the far end from the electronics, reads a clean field;
a chip soldered inside the housing sits beside the speaker magnet and the battery wiring and
cannot be moved away from either. That is a geometry problem, not a calibration one.

So with no chip the dial is drawn with north at the top and the Kaaba at its bearing, and **the
bearing itself is the headline**: the number, large, under the dial, with the compass point and
the place in small print beneath. It is read while kneeling on the floor squaring a mat against
a compass held in the other hand, so it is set at the size of the thing you actually use rather
than buried in a sentence, which is where it used to be. Tests hold the number to the width of
the 7" screen at its widest possible value, and hold the note under it to one line in all six
languages.

**To try the moving compass without the chip**, start it with `./run.sh --compass-stand-in`; the
left and right arrow keys turn it. With a chip fitted the number is hidden, because there the
turning dial and *Turn right 20°* are the instruction and a fixed bearing would only be noise.

**Fitting the chip:** a BNO055 board (Adafruit 4646, or any BNO055 at address 0x28). It gives a
heading that stays right when the display is tilted back on its stand. Four wires to the Pi:
3.3V (pin 1), SDA (pin 3), SCL (pin 5), ground (pin 6). `install.sh` switches I2C on; check the
chip with `i2cdetect -y 1` (it shows 28). The app finds it by itself at start-up. Mount it away
from the speaker magnet and the battery, then calibrate once by moving the whole unit slowly in a
figure of eight. If the chip is mounted turned in the housing, set `compass_mounting` (degrees)
in `~/.config/salaah/settings.json`; `compass_declination` corrects magnetic to true north
(under 1° in the UK, so it is left at 0). The chip driver is written to the datasheet and has
not yet been tried on a real chip.

## Mouse or touch

Everything works with either. The pointer is **shown by default**. On a finished mat, where a
stray pointer sitting on the screen looks untidy, hide it in **Settings, Mouse pointer, Hidden**
(it stays hidden, including when the app starts by itself). `./run.sh --cursor` brings it back
for one run if you ever hide it and then need it. During a prayer,
click the right two-thirds of the screen to go forward and the left third to go back, exactly as a
tap would. A keyboard works too: Space or Enter for the next step, Backspace or Left for the previous.

## Sleep

A click of the Pi's power button turns both screens off; the next click brings them back at the
main menu, with the 7" showing the Qibla, exactly as when the mat is switched on. Nothing is shut
down and nothing reboots, so waking is instant.

Waking at the menu rather than where it was left is deliberate: the mat is picked up by whoever
prays next, and a screen left open halfway through someone else's Settings is no way to greet
them. The reset happens while the screens are already dark, so the panels come up showing the
right thing rather than changing in front of you.

It works from every screen, with no exceptions: press to put the mat away, press to pick it up,
and it always comes back at the mosque. That includes partway through a prayer, which leaves the
prayer rather than pausing it — the session is let go of and anything being recited stops.

Earlier versions refused mid-prayer, on the grounds that a press then was more likely a knee than
a decision. That reasoning was borrowed from the wrong button: the ring that gets knelt on lies
on the mat, while this one is on the box, where a knee will not find it. A button that does
nothing also turned out to be worse than one that does something — a child has no way of telling
"ignored on purpose" from "broken". And having one screen the button cannot rescue you from is a
poor trade on a mat with no keyboard: a press now gets you out of anything that has stopped
behaving, which is worth more than the case the rule was guarding.

Holding the button is still a hardware force-off, and a press while the board is halted still
starts it. Neither goes through this.

**Why it needs setting up.** The Pi 5's power button is not a hardware switch. A short press
arrives as an ordinary input event — `KEY_POWER`, from a device the kernel calls `pwr_button` —
and whoever reads that event decides what it means. Out of the box systemd-logind reads it and
shuts the machine down. The app reads it first and blanks the screens instead. Two of the
button's jobs are done in hardware and are untouched: **holding** it still forces the board off,
and **pressing it while the board is halted** still starts it. That last one is why the button is
worth wiring even with sleep working — nothing in software can start a board that is off.

An external button goes on **J2**, the two through-holes beside the USB-C socket, on the
board-edge side of the RTC battery connector. Any normally-open momentary switch bridging the two
will do; it behaves exactly as the onboard button does.

Three things to set up once:

1. **Let this user read input devices.** `sudo usermod -aG input $USER`, then log out and back in.
   Without it the app prints `cannot read /dev/input/eventN` at start-up and the button does
   nothing.
2. **Stop logind shutting the Pi down.** Put `HandlePowerKey=ignore` in
   `/etc/systemd/logind.conf` and reboot. The app also *grabs* the device, which usually keeps
   the presses to itself without this, but grabbing is best-effort and the setting is the certain
   way. On Raspberry Pi OS Desktop this also stops the shutdown/reboot/logout dialog appearing
   over the app, which otherwise looks like a fault.
3. **Install `wlopm`** (`sudo apt install wlopm`) so the screens are powered down rather than
   painted black. A black screen still lights its backlight, which is most of what a panel costs
   to run, so without this the mat sleeps but saves almost nothing. It prints
   `sleep: wlopm is not installed…` and carries on.

4. **Tell the Pi not to lose the main screen** (January 2027): `sudo python3 tools/screen_test.py prepare`, and restart. A monitor that
   goes to sleep looks unplugged to the Pi, which then drops it, and Harry's never came back. With this it does, so sleep switches
   it off; without it the main screen is only dimmed, as before. It adds `vc4.force_hotplug=1` to `/boot/firmware/cmdline.txt`
   (`undo` takes it away), and no update of the app can do it. `python3 tools/screen_test.py try` shows whether a screen comes back,
   and what it saves. When the main screen has been off, the call to prayer waits six seconds for it (`MAIN_WAKES_IN` in
   `salaah/ui.py`), because the mat's own speaker is on the same cable. An app started again while
   that screen was off may find it still waking, so it asks for the brightness control up to three times more.

At start-up the app says which device it found and whether it grabbed it. `--no-sleep` leaves the
button to the desktop.

If the app stops for any reason the grab goes with it and the button shuts the Pi down again,
which is the right way round for something that has stopped responding.

**What it saves, and what it doesn't.** Sleep turns the panels off; the Pi itself keeps running,
so this is a few watts rather than none. Good for the gaps between prayers. It does not make the
mat last a week on a battery — for that it would have to shut down properly and be woken by the
Pi's RTC alarm before the next prayer, which is not built yet. Measure both states before sizing
a battery:

    python3 tools/power_draw.py --for 120 --pack 72

That reads the Pi 5's power management chip, sums every rail and corrects for what the chip cannot
see (the USB sockets, and so the displays), then says what a pack of that many watt-hours would
give you. Take one reading awake and one asleep; the difference is what the sleep is worth. The
correction comes from the RPi5-power project's measurements against a meter, so treat the answer
as a good estimate rather than a reading — an inline USB meter is how to check it.

### Asleep on the battery

`salaah/asleep.py`, since January 2027, when a night took the battery from 100% to 30%:

- **Nothing is drawn.** Both screens' pages are hidden under the black sheet, not only covered, so their films stop. They had gone on
  turning all night. Anything new that moves must stop when it is hidden (`hideEvent`); `tests/test_asleep.py` looks for what does not.
- **Wi-Fi and Bluetooth go off** half a minute into a sleep and come back with the screens; a speaker that was connected is connected
  again. Only on the battery: with the charger in they stay on, and the mat can be reached over SSH. If a speaker was in use, Bluetooth
  is back a minute and a half before a call to prayer. What was switched off is in `~/.config/salaah/radios-off.json` until it is back on, so that
  a mat that lost its power asleep has its Wi-Fi again when the app starts.
- **The ring no longer wakes the mat.** The button does, and so does the call to prayer. On a mat with no button the ring still wakes it,
  and nothing is switched off.
- **`~/.config/salaah/sleep-log.txt`** has a line for every sleep on the battery, with the watts. Hold one night against another with it.

## Updating over the internet

Settings has **Check for updates**. It says either "up to date" or offers the newer version by
number, with a line about what changed, and nothing is installed without being agreed to. A check
during a prayer is refused.

This is the only part of the app that fetches code and runs it, which makes it the only part that
can brick the mat or be turned against it. Everything below exists to make one of those two
things harder.

**Releases are signed, and a signature is not the same as HTTPS.** HTTPS says "this really is the
website you asked for". It says nothing about whether the file sitting there is the one its
author meant to publish. If the hosting account is ever broken into, or a file swapped at the
host, HTTPS is perfectly happy and every mat installs whatever is there. So the manifest is
signed with a key only its author holds; the public half is in `salaah/update.py`, and anything
that does not verify is refused before a byte of it is unpacked. Replacing that line is how a mat
is taught to trust somebody else, which is why it sits in the source rather than in a settings
file.

**Nothing is trusted until it is checked.** The signature is checked before the manifest is
believed. The download's hash is checked against the manifest before the zip is opened. Every
entry in the zip is checked before anything is written — a zip can name a file `../../.bashrc`,
or carry a symlink pointing anywhere, and be unpacked straight over them.

**Nothing is replaced in place.** The new version is unpacked beside the old one and moved into
place with renames, so a download cut off halfway leaves a working mat rather than half of two
versions. The version it replaces is kept alongside as `salaah.prev` and `assets.prev`.

**A new version is on trial until it proves itself.** It has to run for a minute before the app
marks it good. If it crashes first, or is started twice without ever settling, `run.sh` puts the
previous version back without anyone being asked, and starts that instead. **That guard is in
`run.sh`, in plain shell, and deliberately does not call into the app** — the whole point is that
it still works when the installed version is broken, and code from a broken version cannot be
trusted to undo its own installation. For the same reason `run.sh` is not one of the things an
update replaces: only `salaah/` and `assets/` are. A change to `run.sh` is a change people have
to make by hand.

One consequence worth knowing: if the mat is switched off within a minute of updating, the new
version never settles, and the next start puts the old one back. It is the right way round —
better a needless rollback than a mat stuck on a version that cannot run — but it explains an
update that appears not to have taken.

### Making a release

    python3 tools/make_key.py                   once, ever: makes your signing key
    python3 tools/sign_release.py --url https://.../salaah-1.13.zip --notes "what changed"

`make_key.py` writes the private key to `~/.salaah/signing-key` and prints the public half. The
private key never leaves your machine; **back it up**, because losing it means no existing mat
will ever accept an update again, and every one would have to be opened up and given a new key by
hand.

`sign_release.py` builds `salaah-<version>.zip` from `salaah/` and `assets/`, and a signed
`latest.json` beside it. It prints, separately from the rest of its output, any licensed
`*.personal.json` translation it kept out — those are private use only and must never go into a
release. Bump `__version__` in `salaah/__init__.py` first; it is compared as numbers, so 1.12 is
newer than 1.9.

Upload both files. The mat fetches `latest.json` from the address in `update.py`, and takes the
download link from inside it — so only that one address is permanent, and where the zips live can
change whenever you like.

### Trying it without publishing anything

Point one mat at your own computer. In the folder holding `latest.json` and the zip:

    python3 -m http.server 8000

then put that address in `~/.config/salaah/settings.json`:

    "update_url": "http://192.168.1.50:8000/latest.json"

That is also the only practical way to test what matters — not the case where everything works,
but the refusals. Serve a zip you have edited after signing, a manifest signed with a different
key, a release that crashes on startup. Each one should be refused or rolled back without the mat
needing anything from you.

## Pausing the Qur'an, and going back to where you were (3.48)

The button on the Qur'an page and the ring's middle button both hold the voice and let it go from the same word. Each surah
remembers the verse and the word it was left at (`stops` in the `quran_places` setting) and opens there. One heard to the
end opens at the beginning. "Start again" on the 7" goes back to the first verse.

## Recitation audio (learning aid)

Settings has **Play the recitation**, **on by default** at volume 80. Any screen showing a
recitation that has a recording plays it, and each Arabic word turns red as it is recited.
Only the verses on that screen are played, and the audio stops the moment you move on. The
volume bar in the top row sets how loud, and doubles as the switch: dragged all the way down
it is silent and the recitation is off, and turning it up switches it on again at that volume.

Recordings live in `assets/audio`: an mp3 plus a timings file naming the start and end of every
line and word. There is one for every step of the prayer: the takbir (used on every Allahu akbar
screen), the opening dua, a'udhu billah, Al-Fatiha, Al-Kawthar, Al-Ikhlas, the tasbih of ruku
and sujood, rising from ruku, *rabbi ghfir li*, the tashahhud, the salawat, *rabbana atina* and the
salam. `assets/audio/README.md` lists which file is which and how each was timed.

Every screen in every prayer has a recording, including the witr qunut and Al-Falaq and An-Nas
in the four sunnah, except the intention, which is read rather than recited.

A recording need not cover a whole screen: if one holds only the first line, say so when
adding it and nothing is highlighted for the lines it leaves out, rather than the wrong word:

    python3 tools/build_audio_timings.py ~/recording.mp3 <key> --covers 1

Where a reciter runs verses together or breathes part way through one, give the verse ends
yourself and say which word the breath follows, as Al-Fatiha needs:

    python3 tools/build_audio_timings.py assets/audio/fatiha.mp3 fatiha --min-gap 0.18 \
        --ends 1.6,3.7,5.24,6.7,9.55,11.74 --pause-after 7:4

**Getting the red to follow the voice.** The prayer's own recordings have had each word found in the sound since January 2027. Any made with the
command above are estimates: they come from the pauses in the audio, with the rest shared out by how long each word is, so the red can run
ahead of or behind the voice inside a long line. The audio player also takes a moment to start,
which varies from machine to machine. Both are fixed by tapping along once, on the Pi itself:

1. Start the app with `./run.sh --tap-timings`. It is not in Settings: it is a job for building
   the mat rather than for praying on it, and it only needs doing once.
2. Each recording comes up in turn, starting with Allahu akbar. Press the ring to play it, then
   press as each **red** word begins (the first word starts with the recording, so it needs no
   press). A tap on the right of the screen, Space or Enter work too.
3. When it ends, the new timings are saved and played straight back so you can watch them.
   Press for the next recording, or back to tap that one again.

It takes about six minutes for all twenty-six. Each tap is timed by the same clock the prayer
screen uses, so the player's start-up delay is built into the timings, and 0.1s is taken off each
tap for the time between hearing a word and pressing. Tapped files are marked as measured
(`"estimated": false`); **Previous** and **Next** move between recordings without tapping.

The same can be done at a keyboard with `python3 tools/tap_timings.py assets/audio/fatiha.json`.

If a recording is a lesson, or holds several recitations, cut the one you want out of it by
seconds as you add it:

    python3 tools/build_audio_timings.py ~/lesson.mp3 tashahhud --from 79.9 --to 108.4

To add another recitation, drop `<key>.mp3` into `assets/audio` (the key is the recitation name
from `content/core/arabic.json`, e.g. `ikhlas`), then:

    python3 tools/build_audio_timings.py assets/audio/ikhlas.mp3 ikhlas --reciter "Name"
    python3 tools/tap_timings.py assets/audio/ikhlas.json

Audio needs a player: `mpg123` (installed by `install.sh`), or ffplay, mpv or cvlc.

## Prayer times

Each prayer may be prayed within its own window: Fajr until sunrise, Dhuhr until Asr, Asr until
Maghrib, Maghrib until Isha, and Isha through the night until Fajr. The arch is lit only inside
that window, which is why nothing is lit between sunrise and Dhuhr.

Times are worked out on the device from the sun's position, using the **Muslim World League** method
(Fajr 18 degrees, Isha 17) unless Settings, Prayer times says otherwise, and the later, Hanafi Asr unless the
earlier one is chosen there. No internet and no service is involved, so the times
are the same offline and never stop working.

Set your location in `~/.config/salaah/settings.json`. It comes set to Bury:

    "latitude": 53.5933, "longitude": -2.2966, "place": "Bury"

The times, and the place they are worked out for, run along the top of the main screen so they
can be checked against a local timetable. They used to be repeated in Settings as well; that was
dropped, as the main screen is one tap away. Mosques often round or shift a couple of minutes, so
treat these as a guide.

Far north in summer the sun never drops 18 degrees below the horizon, so Fajr and Isha have no
time at all. The app shows a dash for those rather than inventing one.

## If the screen looks wrong

The app uses the **whole screen**. It is laid out for 1920 x 1080. On a taller screen, such as
the 16" at 1920 x 1200, the sizes stay the same and the extra height is used as room.

If the monitor is chopping off an edge (a common one on older HDMI screens is overscan), either:

- set **Settings, Edge of the screen** to 20, 40 or 60 px until nothing is cut off, or
- run `./run.sh --inset 40` once, which sets the same thing and remembers it.

To keep a fixed shape instead, with an even margin round it: `./run.sh --aspect 16:9` (or
`4:3`, and so on).

Worth trying the Pi's own fix too: **Raspberry Pi Configuration, Display**, or `raspi-config`,
has an overscan setting that cures the cause rather than working around it.

## For testing

- `./run.sh --windowed --cursor` runs it in a window with the pointer showing.
- `python3 -m unittest discover -s tests` runs the checks (content, rakat counting, buttons, screens).

## The steps of the prayer

Every prayer runs:

1. **The intention**, in English, naming what was chosen: "I intend to perform 2 Rakats Sunnah of
   Fajr". Standing, arms at the sides. It is read, not recited, so it has no recording.
2. Takbir al-Ihram, then the opening dua *subhanaka llahumma…* and a'udhu billah — in the first
   rakat only
3. Al-Fatiha, then *aameen*, then a short surah (Al-Kawthar, Al-Ikhlas, then Al-Falaq and An-Nas in the third
   and fourth rakats of the four sunnah)
4. Ruku (X3), rising from ruku (*sami'a llahu liman hamidah*, *rabbana laka l-hamd*)
5. Sujood (X3), sitting with *rabbi ghfir li* (X2), sujood again (X3), with an Allahu akbar
   screen for every movement in between
6. After the second and last rakats: tashahhud; at the end, the salawat, *rabbana atina* and
   then the salam (X2)
7. After a fardh prayer only: *astaghfirullah* (X3), Ayat al-Kursi, then the dhikr on the beads

The witr has its qunut before ruku in the third rakat. The steps are data
(`assets/content/steps.json` and `units/`); the intention's wording is `intention` in
`assets/content/packs/en/pack.json`.

## How large the words come out

The words on the prayer screen are not a fixed size: each screen is fitted with the largest
lettering at which everything on it still fits the space, so a single phrase fills the screen and
Al-Fatiha's seven verses come out smaller.

What decides that is mostly how far apart the lines sit. A font's own line height leaves room for
every mark it could ever draw, not the marks the text in hand actually has: Scheherazade reserves
about a third more than these verses need, and on a seven-line screen that is a third of the
height given over to nothing, with the lettering shrunk to fit what is left. So the room is
measured from the text and the font in use - the tallest letters and marks that really occur -
and the lines are closed up to that and no further (`ink_share` and `line_box` in
`salaah/render.py`). Al-Fatiha came out about a quarter larger for it.

That measuring is what keeps it safe, and it is worth understanding before changing it. Amiri's
letters fill nearly all of its line box and it is left almost exactly as it was; Scheherazade and
Noto have room to spare and are closed up. `LEADING` is a floor on how close the lines may ever
come, and `INK_ROOM` is the clear space always kept above the tallest marks. A test renders every
recitation in all three lettering choices, with and without the meaning beside it, and counts the
bands of ink to prove no line has run into the next and nothing is cut off at an edge.

## The prayer screen

The left third of the screen is a fixed picture frame with a black border. A standing figure
fills its full height; bowing, sitting and prostrating figures are drawn at the share of that
height the posture really takes and capped to the frame's width, so the whole figure is always
visible. They all stand on the frame's bottom line. Those shares live in
`tools/build_postures.py` (HEIGHT_SHARE) if any figure wants adjusting.

The rest of the screen is Arabic only, in bold Scheherazade New, a clear modern naskh with the
vowel marks in full. Settings offers two other faces; they fit slightly differently, so on a long
surah one may come out larger than another. Each recitation is one screen: a whole surah is never split, so the recording can play straight
through without the page turning underneath it. The text is drawn as large as that screen allows,
which means a short line like "Allahu Akbar" is enormous and Al-Fatiha, the longest, is the
smallest at around 55px on a 1080p screen.

The English translation is not shown. It is still in the language packs, so it can come back
later (in a separate learning view, for instance) without redoing the content. Transliteration is not shown.

The fonts are in `assets/fonts`, all under the SIL Open Font License, so they can ship in a
product. See that folder's README about the Madinah Mushaf script.

The daily passage and saying come from `assets/content/daily/`. There are **58 Qur'an passages
and 42 sayings**, paired by the date, so a pair comes round about once every six weeks rather
than every fortnight as it did at first.

- **Qur'an:** Arabic verbatim from a verified text. The first twenty passages are the Uthmani
  text from quranenc.com; the rest are the Ḥafṣ mushaf published as the `quran-text` package
  (CC BY 4.0), with its pause marks re-attached and its three "open" tanwīn codepoints mapped to
  the set the first twenty use. That conversion was proved by rebuilding all twenty of the
  originals from it: eighteen came back character for character, and the two that differed did so
  only by a presentational tatweel that the original text itself uses twice in twenty-eight
  places.
- **Hadith:** the saying itself, verbatim from a public-domain dataset
  (github.com/fawazahmed0/hadith-api, Unlicense), cut to the part in quotation marks so the chain
  of narrators is left out, and kept with its canonical reference (e.g. Sahih al-Bukhari 13) so it
  can be checked on sunnah.com. A saying of the Prophet is not something to take on one source,
  so **all forty-two are also looked for, letter for letter, in a corpus that had no part in
  producing the file** — the MIT-licensed `hadith` package, 62,178 narrations across the nine
  collections. All forty-two are there. One candidate that was not was thrown away rather than
  patched. Re-run it with `python3 tools/check_hadith.py` (needs `pip install hadith`).
  What that cannot check is whether the reference *number* is right, or whether the saying is
  sound; the numbers want checking one at a time on sunnah.com, and the content by a reviewer.
- **The English in both is ours**, a plain rendering written for this app. sunnah.com's own
  English translations are modern copyrighted works and are deliberately not used; their terms
  also bar mass reproduction. If you want their wording, or their grading fields, apply for an API
  key at github.com/sunnah-com/api and we can add it properly.
- **Each English rendering covers the whole of the Arabic beside it.** The two are read side by
  side, a column each, so the one fault a reader cannot spot for themselves is English that
  renders the opening clause of a long verse and silently leaves off the rest. Ten of the
  passages are verses too long to read across a room; for those the Arabic is **a clause of the
  verse**, cut at a sentence boundary out of the verbatim text, and the reference is still the
  verse it came from. The cuts were taken by word position rather than by retyping, and then
  checked against the Tanzil text in the `pyquran` package — a corpus with no part in producing
  any of this — so each one provably lands on word boundaries with nothing altered in between.

  Two checks keep it that way. `python3 tools/check_daily.py` (needs `pip install quran-text`)
  asks the reference text whether every passage is still an unbroken run of the words of the
  verse it claims to be, and names any that is not.
  `DailyTest.test_the_english_renders_all_of_the_arabic_beside_it` counts the words on both sides
  and fails if an English rendering is shorter than its Arabic, which is what slipping back to an
  opening clause would look like. Both checks, and the hadith one above, were tried against
  deliberately damaged copies of the files first, to be sure they fail when they should.
  Because the Arabic and its meaning are now lettered to one size worked out from how much there
  is to say, a longer passage makes the whole pair smaller. Three tests hold the floor: every
  passage against the longest saying and every saying against the longest passage, checking that
  the pair is still at or above the size we hold to, that the Arabic and the meaning agree, and
  that no meaning is cut off at the foot of its box — that last one by looking at the pixels,
  rather than by asking the same measurement that chose the size, which would only agree with
  itself. It caught a case sitting one pixel clear of the bottom.
- **Neither file is built by a script any more.** `tools/build_daily.py` and
  `tools/build_hadith.py` each wrote their file from a table inside themselves, and both tables
  stopped at the first version; running either now would throw away most of the pool and put the
  older English back. They are kept because those tables are the record of what was picked and
  what English was written for it, but both refuse to run and say why. The two `check_` tools
  above are what to reach for instead.
- **Both files are still draft** and need a reviewer to check every line — the English above all,
  and the choice of where the ten clauses end.

Text comes from `assets/content`: Arabic in `core/arabic.json`, the after-prayer dhikr in
`core/dhikr.json`, English in `packs/en/pack.json`.
Rebuild them with `python3 tools/build_text.py <quran.json>`. Posture figures are in `assets/postures`; rebuild them from a folder of drawings with
`python3 tools/build_postures.py path/to/drawings` (it clears the watermark, reduces them to
black on white and trims them). The mosque screen is built from the main drawing with
`python3 tools/build_mosque.py path/to/Main_Screen.png`, which finds the arches and the dome. The
arch used on the choice screen is taken from the arch artwork with
`python3 tools/build_arch.py path/to/prayer_arches.png`: the app keeps the shape, not the
picture, and draws its own numbers and labels, so a prayer can have any number of units. Which figure a step gets is decided in
`salaah/pages.py`, including where the hands are: folded for the recitation, at the sides from
standing up after bowing until prostration.

## Where the mat is

Settings has a Location row. Type a postcode, see the prayer times it would give **before**
saving, then keep it or go back. Showing the times first is the point rather than a flourish:
the failure this exists to stop is a mat that is confidently wrong -- Bury's times in
Birmingham, with nothing on screen to suggest it -- and a Fajr that is plainly forty minutes out
is how a typo gets caught before it becomes a fortnight's timetable.

A postcode DISTRICT, the `BL9` before the space, is the unit, and it is small enough to carry:
3,077 districts is 88KB, against 70MB for 1.8 million full postcodes, and it works with no
internet at all, which is the whole point.

Since 2.20 the same box also takes **a town or city anywhere in the world** -- 33,961 places of
15,000 people or more, 2.6MB, also carried on the card with no lookup. The postcode stays
because it is the better answer where it applies: a district is a few km across, where
"Manchester" is sixty km of sprawl and the nearest listed town can be twenty miles away. The
box works out which kind of thing was typed rather than asking.

How much that imprecision costs, measured at Bury, as the worst shift of any prayer:

| moved | around the equinox | midwinter | midsummer |
|---|---|---|---|
| 5km | under a minute | 1 min | 6 min |
| 15km | 1 min | 1 min | 11 min |
| 60km | 2 min | 4 min | 16 min |

Earlier versions of this README gave only the equinox row, for the whole year. Dhuhr, asr and
maghrib stay inside it always; fajr and isha in summer are the sensitive ones, and from mid-May
to July the isha shift for 60km reaches half an hour. Near the equator nothing moves by more
than a minute or two. And for 78 days a year Bury has no real fajr at 18 degrees at all, so the
mat falls back to the nearest day that does -- a convention, documented in `salaah/places.py`,
that wants a qualified eye.

Rebuild the table with:

    git clone --depth 1 https://github.com/odileeds/Postcodes2LatLon.git
    python3 tools/build_postcodes.py Postcodes2LatLon/postcodes

**Licence.** The coordinates come from the National Statistics Postcode Lookup under the Open
Government Licence, and that requires attribution. It is written into
`assets/content/postcodes.json` and a test fails if it is ever dropped: contains OS data
(c) Crown copyright and database right; contains Royal Mail data (c) Royal Mail copyright and
database right; contains National Statistics data (c) Crown copyright and database right.

## Wi-Fi

Settings has a Wi-Fi row. It is a screen you go to, not a box that appears over whatever is on
the mat: this screen shows prayer times in a room, and a dialog seizing it mid-prayer would be
worse than no wifi at all.

Everything goes through `nmcli`, so no desktop is involved and the mat never leaves the app.
Three things it is careful about, all learned from the real mat:

- **Joined is not online.** The mat spent an evening associated to the wifi and unable to resolve
  a name. Nothing is called a success until a lookup works.
- **A failed attempt puts the old network back.** Getting a password wrong must not cost somebody
  the connection they already had.
- **It says which thing went wrong.** Wrong password, out of range, and a router that never
  answers need three different things doing about them.

The network list is deduplicated by name: a mesh, or 2.4 and 5GHz under one name, reports the
same network several times, and the real mat saw its own five times.

### The way in when the screen itself is broken

This is the one feature on the mat that cannot be fixed by shipping a new version — a broken
wifi screen on a mat with no network has no route in. `run.sh` puts the previous version back
when a new one CRASHES, but a version that starts fine and has a useless wifi screen sails past
that guard.

So there is a way in that does not involve the app. Write two lines onto the SD card's boot
partition, which is FAT32 and readable from any Windows or Mac laptop, as
`/boot/firmware/salaah-wifi.txt`:

    network: TheirWifi
    password: whatever it is

The mat joins that network next time it starts, then **wipes the password from the file**,
leaving a note of what it joined. NetworkManager keeps the credential from then on in its own
root-only store. The plain text lives from the moment it is written until the mat's next start
and no longer -- that shortens the exposure, it does not remove it. If joining fails the password
is left alone, because it is the only thing there is to correct.

## Forgotten grown-ups' PIN (3.40)

The PIN is asked before Wi-Fi, Location, Update, the map switch and Online play. Settings, Manage PIN
chooses, changes or turns it off. "Forgotten PIN?" on the PIN box clears it one day later and turns online play
off (`salaah/pin.py`): the 7" says so all that day, the right PIN stops it, and the 7" says it was reset for three
days after. That is all a family needs to know.

For whoever is looking after the mat, there is a quicker way: put an
empty file called `salaah-forget-pin.txt` on the SD card's boot partition, beside where `salaah-wifi.txt`
goes, and start the mat. The PIN is cleared and online play is turned off.

## Mosques near you, and the World (3.41)

The Local tile opens **Mosques near you** (`salaah/local_mosques/`, its words and list in `assets/local-mosques/`)
and the World tile opens the new globe (`salaah/our_world/`, `assets/our-world/`). The globe needs OpenGL ES; where
there is none the old globe is used. A starred mosque, the time it was given and the family's places are kept in
settings (`local_mosques`, `our_world`), behind the grown-ups' PIN where one is set. An Arabic mat shows both in English.

**Before selling:** the mosque directory belongs to Mehmood Naqshbandi (MuslimsInBritain.org) and needs his
permission for commercial use.

In 3.51 the picture map became Harry's painting, in the colour and night looks: the countryside, your house and the three mosques.
Only pictures changed: `land-day`, `land-night`, and `mosque0` to `mosque2` by day and by night, in `assets/local-mosques/data/`.
They have the names and sizes of the ones they replace, and each mosque stands on the same spot of its picture. The house is part
of the land. The light and dark line themes keep the old pictures.

## The radio, and the Qur'an shelves (3.42)

Twelve stations, six across. A square turns red only when the station can be heard (`audio.Ear` reads ffplay).
The Qur'an room has three bookcases of 38 surahs; the thirty juz have their own shelf, chosen on the 7in.

**Before selling:** written permission from every station and from mp3quran.net; a scholar to approve the two
translations; Heritage Radio's square is its name in plain letters, not its logo, until the station sends one.

## Offers, arrows and keeping (3.43)

On the last slide of Hajj, Umrah, Wu'du, Friday and the Five Pillars the mat offers the game that
goes with it, with Try and Dismiss (`salaah/try_it.py`). It is offered each time the last slide is
reached. Try opens the game, and its Close comes back to the slide.

The `<` and `>` of the children's menu are twice the size and half see-through (a little lower since 3.52).

Hadith and du'as: up to five of each can be kept, and the last one opened is remembered
(`hadith_study` and `dua_house` in the settings). A hadith kept before 3.43 is carried into the
list. The du'a house is now a street. Titles of the hadiths in the other languages are not
reviewed.

## Night, and eight to a page (3.44)

Settings offers Colour, Night and Auto; Light and Dark have gone from it (their pictures and
palettes are still in the tree). Night is the coloured pictures on black. Auto is night from Maghrib
until sunrise, and only turns at the front door, at the five arches or asleep.

Knowledge, the children's menu and the radio show eight to a page with < and >, in a new order each
time they are opened from the front; coming back from a topic or a game finds everything where it
was. A station that is playing is put first. `tools/build_paged_menus.py` makes the names and the
night copies of the moving tiles: after adding a tile put its films in `tiles/`, its names in
`labels/<tile>.<lang>.png`, its name in the menu's list, and run it.

## Three towns, and Start again (3.45)

The Walk to the Mosque asks "Which town?": Middle East, England or Pakistan. Best walks are kept for
each, and the town chosen last is chosen again. Each town's data is in `assets/walk-to-the-mosque/data/`
(the Middle East's files are the ones directly in it). Only one town is in memory at a time.

Umrah and Hajj Explorer still carry on from the last place, and now have Start again on the 7" map
once there is something to clear. It asks first.

The front door's banner ends in a red power key, where other screens have the house. It asks the same
Restart / Sleep / Shut down question as holding the switch.

## 3.46

Settings has Manage PIN beside About, and a forgotten PIN can be cleared a day later. Umrah and Hajj
Explorer moved from Knowledge to the children's menu. A press anywhere outside the shutdown box
closes it.

## Prayer times to match a mosque, and Ramadan (3.47)

**Settings, Prayer times** (`timesscreen.py`) shows one day worked out in eight well-known ways, and a family touches the
row that is the same as their mosque's timetable. Each prayer can also be moved a minute at a time; a change belongs to the
day it was made on and carries on from there. The earlier or later Asr, the rule for summer nights, the Islamic date (a day
or two either way) and whether special days are shown are on the same page. The sums are in `prayer_times.py` and were checked
against the adhan library. Since 3.47 they use where the sun is at the moment itself, not at midnight, and **Maghrib is
rounded up, never down**: people break their fast by it.

**A mosque's own timetable** (`timetable.py`) is used in place of the sums on the days it covers. Put a spreadsheet saved as
`~/.salaah/mosque-times.csv` on the mat (date,fajr,sunrise,dhuhr,asr,maghrib,isha; the mosque's name in
`mosque-times.txt`). It is read when the app starts or the day changes. Days that do not agree with the sun are left out.
MAWAQIT is written but switched off: they do not allow their service to be used without their authorisation, so the mat asks them
nothing until `~/.salaah/mawaqit.json` is there.

**The Islamic date** (`hijri.py`) is the Umm al-Qura calendar, to 2077, with no internet. **Ramadan, both Eids and the
first ten days of Dhul Hijjah** (`special.py`, `homeday.py`) take over the home page by themselves. The 7" asks a grown-up when
each begins. If nobody answers, the calendar is followed from midnight.

## The painted street of du'as (3.51)

Harry's paintings in place of the 3D street, in the colour and night looks. His three pictures (the garden and bedroom, the middle of the house, the
end with the mosque) are joined into one, kept twice: by day, and with the lamps lit. `assets/dua-house/painted/` has the whole street in five tiles
(`street0-day` to `street4-night`), each of the seventeen places again, finer (`<kind>-day`, `<kind>-night`), and the clouds. The sky is seen through
holes in the street and its windows. It rains only at the window of Worry & Sadness.

`salaah/dua_house/painted.py` puts them together. A view is the piece of the street that fills the page; going into a place is that piece growing
smaller. `AT` says where each place is and how near you stand, `NAMES` where its name is, `TAP` what a finger may touch. `Move` is every movement, and
stands where the eye stood in `Glide`: it lays flat pictures over each other.

The cards, the du'as, the voice and the 7" are `DuaHouse`'s own and have not changed. The light and dark line themes keep the 3D street, and so does a
mat where a painting is missing or cannot be read. `DuaHouse.paintings = False` brings it back everywhere. Tests: `tests/test_painted_house.py`, which
also runs the street's own tests of touching, moving and saying on the paintings.

## 3.47: Ramadan, Eid, the Islamic date and prayer times

The sums now use where the sun is at the moment itself, and Maghrib is rounded up. Before this,
Maghrib could be before sunset. Settings has a Prayer times page. Ramadan, the Eids and the first
ten days of Dhul Hijjah take over the home page. MAWAQIT is written and switched off: leave it off
until they give permission in writing.

## 3.48: four edits (27 December 2026)

- Where the screen reads right to left (Urdu, Arabic), the Update button is in the bottom left corner.
- The mat's own output, which the desktop calls "Built-in Audio ... (HDMI)", is shown as **Internal speaker**.
- The radio's "stop after 30 minutes" button stays between the two rows of stations on every page.
- A new version is announced by a box, **Yes** or **Dismiss**: a minute after starting, then daily, only at the front door or
  the five arches. Yes asks for the PIN if one is set. Dismiss hides it until a newer version still.

## The painted Qur'an room (3.50)

Harry's five paintings in place of the 3D room, in the colour and night looks: the empty bookcase, the stand, an open book, a cover and a
back. `salaah/quran_room/painted.py` puts them together; the pictures are in `assets/quran-room/painted/`. `Painted.wall` is a bookcase with its
books, their numbers and names and the ribbon, and the sky for the hour in its windows. `Painted.stand` is the stand with the book you are
reading. `Move` is every movement, and stands where the eye stood in `Glide`: it lays flat pictures between four corners each.

The red books, the flat pages and the evening light are made from his paintings. A bookcase is as wide as the screen, and the half window at its
edge joins the half beside the next. What is touched, sent and kept is `QuranRoom`'s own and has not changed; `slot`, `STAND` and `BOOK` say
where things are when the room is painted. The light and dark line themes keep the 3D room, and so does a mat where a painting is missing or
cannot be read. `QuranRoom.paintings = False` brings it back everywhere. Tests: `tests/test_painted_quran.py`, which also runs the room's own
tests of touching and moving on the paintings.

## Harry's pictures for Ramadan, Dhul Hijjah and Eid, and what moves in them (3.49)

The home page in Ramadan, in the first ten days of Dhul Hijjah and at Eid shows Harry's own paintings. They are in `assets/special-days/`, 1920 x 1080, and the foot of
the picture is the foot of the screen. **Which one is shown when** is `scene_for` in `homeday.py`: `ramadan-suhoor` from three
hours before Fajr, `ramadan-dawn`, `ramadan-day`, `ramadan-dusk` from an hour before Maghrib until Isha, `ramadan-night`; `eid`, and
`eid-night` before Fajr and after Maghrib. A mat in its night colours has `ramadan-dusk-night` for the 45 minutes of Iftar.
`eid-night` and `ramadan-dawn` were painted
from the morning and day pictures. `hijjah` and `hijjah-night` are the first nine days, the Day of Arafah with them; nothing hangs from
the top there, so the words sit higher, clear of the hills.

**What moves** (`homelife.py`): steam, lamp flames, stars, clouds, birds, light on the river, balloons. It was lifted off the paintings
into `assets/special-days/life/`; `life.json` says what is where, in the picture's own points. Eleven times a second only those
places are painted again. A machine that finds it hard is asked half as often. It stops when the page is not on the screen and
when the mat sleeps. Take the `life` folder away and the pictures are still and whole, apart from the balloons and clouds.

A new picture needs a calm sky behind the words, no writing in it and no people.

## The painted hadith study (3.50)

Harry's paintings in place of the 3D study, in the colour and night looks: the empty cabinet, the desk with its lamp, and the eighteen things.
`salaah/hadith_study/painted.py` puts them together; the pictures are in `assets/hadith-study/painted/`, each thing under the name of its heading.
`Painted.scene` is the still picture: the whole cabinet, or, close up, the desk. `FIT` says how big each thing is in its arch. The sun is not
seen in here, so it is drawn again only at dusk, when the light comes to be from the lamp. `Move` is every movement, and stands where the eye
stood in `Glide`: it lays flat pictures over each other.

The sheets, the words, the taps and the 7" are `HadithStudy`'s own and have not changed. The light and dark line themes keep the 3D study, and so
does a mat where a painting is missing or cannot be read. `HadithStudy.paintings = False` brings it back everywhere.

`Pen.text` also makes a title smaller when one word in it is wider than its card. 43 of them used to lose both ends, most of them in Russian.
Tests: `tests/test_painted_study.py`, which also runs the study's own tests of touching and moving on the paintings.

## 3.49: three edits (28 December 2026)

- The line at the top of the home page is **Islamic date - time - western date**, `19 Rajab 1448 - 13:05 - 28/12/2026`, on an
  ordinary day and on the Ramadan, Dhul Hijjah and Eid pages (`say_day` in `homeday.py`). It moves on within ten seconds of the minute.
- In Settings, **About** and **Manage PIN** changed places with **Where the words come from**.
- Night and colour both count as colour to the palette but have different home page films, so `FrontDoor.follow_theme` compares
  the film's file. Before this a change between them left the old film up.

## 3.51: the date line (28 December 2026)

The letters are a fifth bigger and the time alone is the buttons' red, on the home page and on the Ramadan, Dhul Hijjah and Eid pages
(`draw_day_line` in `homeday.py`).

## 3.52: Star Rally's small screen fits (28 December 2026)

With the mat's own faces the page could ask for more height than the 7" has (Urdu most, by 124 points at the end of a match). The little
sky now takes what the words and buttons leave (`_draw_the_sky` in `star_rally.py`, `tests/test_rally_fits.py`).

## 3.54: a side to choose in Star Rally, and two fixes

- **Your side**, Left or Right, is on Star Rally's small screen: before a game with 1 player, while waiting for a friend, and between two
  games with one. It is kept in `settings.star_rally["right"]`. To the rules and to the other mat whoever is here is still `LEFT`; only
  the drawing and the fingers are turned (`turned`, `over` and `seen` in `star_rally.py`). So each of two mats chooses for itself,
  nothing new goes over the line, and an older mat knows no different. Two children at one mat have a side each and nothing to choose.
- On the prayer page no letter is cut off at the edge of its word's box (`NO_CLIP` and `ParallelText.BREATH` in `render.py`).
- In Light the Letters the lamp stays under a sliding finger: `_run` no longer starts the timer over at every move.

## 3.55: which way a sliding finger turns you

Harry's children found the looking around the other way round from the games they know. A button with two curved arrows in the green bar of the
7" screen, beside the loudspeaker, swaps it in all five walking games at once: Mosque, Umrah and Hajj Explorer, The Walk to the Mosque and Build
upon Five. It starts as it always was. One choice, `settings.swap_look`; the button and the direction are in `looking.py`, and
`explorer.py` keeps the choice, so it stays as it was last left until the button is pressed again. The arrows at the sides of the big
screen are not changed by it. Touching the button in Build upon Five while a thing is being dragged puts it back in the basket.

On the Arabic-only prayer pages, A'udhu and Bismillah and Ayat al-Kursi are given more room than the rest (`ROOMIER` in `ui.py`), so their
letters are a little smaller: marks no longer run off the foot of the screen, and lines no longer meet.

## 3.57: the battery

For a Waveshare UPS HAT (E). A mat without one shows nothing and is as it was.

- **The level** is in the top strip, after the ring, Bluetooth and Wi-Fi signs (mirrored in Arabic and Urdu), inside a battery standing up: red at 20% and under,
  green on the charger. **A bolt beside it means the charger is in**; a dark bolt means the mat is using more
  than the charger gives. A finger on it opens the battery page (3.60);
  in a prayer, a game or a story it says how long is left instead.
- **20%** a box, once, when nothing is open and nobody is in the middle of anything. **10%** another, which closes a game.
  **5%** a minute's notice and then the mat turns itself off. A prayer and the call are let finish unless
  the battery cannot last them (2%). Plugging in the charger stops it, up to the last second. All of it is silent.
- **The power button on GPIO 3** is shared with the board on a Pi 3 or 4. On a Pi 5 it is not watched; use
  GPIO 17.
- **No update starts** under 30% on the battery, and one being installed is not cut short.
- **After a low-battery shutdown** the board takes the power away thirty seconds later and gives it back when
  the charger is plugged in, which starts the mat. Turning it off by hand does not do that, so the button
  still starts it.

`python3 -m salaah.battery` prints what the board says. The levels are at the top of `salaah/battery.py`.

**GPIO 3 is both the button and the battery's bus.** On a mat with the board the button there is watched by
looking at the pin, never by claiming it, or the battery could not be read. Never give GPIO 2 or 3 to gpiozero.
**The board is never spoken to while the button is down** (3.59). Long presses with readings going on under them froze
it: it held GPIO 3 low by itself, restarting the Pi changed nothing, and only the board's own switch freed it
(`pinctrl get 3` says `lo` with nobody pressing). If it stops answering for a minute the mat shows a battery with
a question mark, and Settings, Battery says what to do. Do not add anything else that reads the bus without
`battery.Board`, or that polls it from outside the app.
The percentage takes a few full charges to learn new cells; until then the voltage of the weakest cell is
the backstop.

## 3.58: a frozen mat comes back by itself

| What happens | What the mat does |
|---|---|
| Quick press | Sleep or wake, as before |
| Held for 2 seconds | Asks about shutting down, as before |
| Held for 10 seconds | Restarts the app |
| Still held at 20 seconds | Restarts the Pi |
| The app stops answering | Restarts it after about a minute (ten minutes while an update goes in) |
| The whole Pi stops | The Pi's own watchdog restarts it. Raspberry Pi OS has that on already |

**Once on each mat**, from the app's folder, with the password: `sudo python3 salaah/mat_watch.py --install`.
Until then the app is exactly as it was. `--status` says what it is doing and has done, `--remove` takes it
all away, and an update does not replace the installed copy: run `--install` again when mat_watch.py changes.

After closing a frozen app three times in ten minutes the watcher leaves it alone, so that a fault cannot turn
into a loop. Once the app has answered for ten minutes without a break, it watches again.

`salaah/pulse.py` is the app saying it is alive, from the screen's own thread. `salaah/mat_watch.py` is the
service that listens. **Anything new that keeps the screen's thread for more than a minute has to say so
first** (`self.pulse.beat("updating")`), or the watcher will take it for a freeze.

**The battery page** (a finger on the battery in the top strip) shows how full it is, the four cells with their volts inside them, the power being used,
the battery's volts, the charger, the power reaching the mat, and Normal or Saver. It is there only on a mat with the board, and in all ten languages (3.60), mirrored for Arabic and Urdu. To put the box
back instead of the page, make `SHOWN` False at the top of `salaah/battery_page.py`.

The settings file is now written whole or not at all, so the power going cannot empty it.

## 3.59: Story mode

A Knowledge topic told aloud: a button on the picture, then the pages turn by themselves, the pictures move
slowly and melt into each other, and the words light on the 7" as they are said. **Ramadan, Angels, the six
articles of faith, the five pillars, Friday, Hajj, Umrah and Eid al-Fitr have it so far, in English,** and so have the 99 names (below). The code is `salaah/story.py`.

- **The picture has the whole of the big screen while it is told** (`salaah/story_wide.py`): it grows out of its frame, glides
  from side to side so that nothing past the edges is lost, and goes back when the story ends. A touch brings Pause and
  Close, which fade after four seconds. The words stay on the 7", so a mat with one screen keeps the page as it was.
  The graphics chip draws it (`salaah/story_glass.py`), in a window over the page as for the walk through the arches. Where that
  cannot be had the processor draws the same, and the log says so in a line that begins `story mode:`.
- **A topic that opens on a picture to be touched** (`"menu": true`) shows it whole, with its names, in the middle of the bare
  page. `"follow"` in the story's json turns its film by the voice: each scroll glows as it is named. `"cards"` in the plan makes it.
  On the last page of Friday the six badges light one after another, which is `"stages"`; `"glide"` is the way that page moves, so
  that each badge is in view as it is named. The three roads on page 3 of Hajj, the six steps on page 10 of Umrah and the two roads on page 7 of Eid al-Fitr do the same.
  `"there"` is when such a page has got across by, if there is more to read after the last of them. `"after"` plays a recording when a page has been read: the kalima, in the pillars, and the Talbiyah, in Umrah.
- **It is played by the mat's own player** (`win.recitation`), so the ring holds it, the volume moves it, and the
  call to prayer, Home, Back and the 7" stop it. The arrows take it to another page. With the sound off it is
  told in silence.
- **The voice is heard three quarters of a second after the player is started** (`LATE` in `salaah/story.py`), by Harry's ear on the mat, 2 January 2027. On every other page it is
  half a second, `audio.LATE`.
- **A topic has it when** `assets/content/topics/<topic>/story/<lang>.json` and its recording are there, and only
  in the language that is showing.
- **To add one:** record each page, time the words, write a plan like `tools/story/fasting-en-plan.json`, and run
  `tools/story/build_story.py`. If a page's words are ever changed, its recording must be made again:
  `tests/test_story.py` fails when the two do not match.

## 3.60

- **The battery in the top strip opens the battery page**, and Back goes Home. The Battery row has left Settings,
  and there is more room between the battery and the red key.
- **The battery page is in all ten languages.** A new line on it is a `battery.page.*` key in every `pack.json`
  (`tests/test_battery.py` fails on one that is missing). The translations have not been checked by a native speaker.
- **The update countdown is 10% bigger.**
- **Angels is told aloud** in English, as Ramadan is, and the girls have their own picture for sujood.

## Normal and Saver, and a mat that is too hot

**Saver** (`salaah/saver.py`) is a key on the battery page. It also comes on by itself with the box at 20%, and goes when
the charger is in. It dims the screens to 40%, sleeps after a minute on the home page (any other page keeps its own time, and
a prayer its three minutes), and keeps the home page, the skies and the Knowledge pictures still. Wu'du and the prayer
go on moving, because they teach, as do the glowing scrolls of a story (3.61), and **the sound is never touched**. None of it is written into the settings, so nothing
has to be put back. The brightness bar and the sleeping time are obeyed at once if they are changed while it is on.
Anything new that moves only to look nice should ask `saver.still` first.

**Too hot** (`salaah/heat.py`): 80 degrees for a minute shows a box and turns Saver on until it cools to 70. 85 for a
minute counts down sixty seconds and turns the mat off, unless it cools. A prayer and the call are let finish, unless it reaches
90. An update is never cut short. **These are the Pi's degrees, not the battery's**: the UPS HAT has no thermometer, and cells
mind heat much sooner than a Pi. The enclosure needs a sensor beside the cells before this can look after them.

## 3.61

- **Saver**, the box when the mat is too hot, and a simpler battery page: see *Normal and Saver* above.
- **Story mode takes the whole big screen**, and **the six articles of faith** can be told.
- In Saver the scroll being named still glows, and goes back to plain when the story stops.
- In Arabic and Urdu a figure keeps its unit after it ("200 mV", not "mV 200").

## Known limits (prototype)

- **Fajr and Isha in high summer.** At Bury's latitude the sun only reaches about 13 degrees
  below the horizon at midsummer, and Fajr is defined at 18. For about 78 days -- 14 May to
  30 July -- those moments do not exist and the sums correctly return nothing. The mat now
  follows **Aqrab al-Ayyam**: it shows the times from the closest date that did have them.
  That is a convention, not arithmetic, and other mosques use others (nearest latitude, a
  seventh of the night, a fixed interval after Maghrib), which give noticeably different
  answers. It is `high_latitude` in settings, so it can be changed to "none" to go back to
  blanks. **Worth checking the summer times against your own mosque's printed timetable**:
  the method holds whatever the last computable day gave, and near the edge of the gap those
  values are themselves extreme -- Isha runs away to past midnight in the days before it
  vanishes, and that late value is what gets held for the following weeks.
  How far it will reach for a day was measured rather than guessed: 40 days at Bury, 62 at
  Lerwick, 74 at Reykjavik, so the limit is 90. Beyond that -- inside the Arctic circle -- it
  shows nothing rather than carrying a time three months, and another convention is needed.


- The dhikr words in `core/dhikr.json` are vowelled for a beginner and need the same review as
  the rest of the non-Qur'anic Arabic. The counts are 33 each, which is the common practice, but
  they are data, so a reviewer can change them.
- Content is still draft, though the screen no longer says so. The school is marked
  "Draft, needs review" in Settings until a teacher has been through it. The structural checks
  all pass now, but that is not the same as being reviewed. Two findings from the old slides await a teacher's review:
  the witr qunut is in rakat 2 instead of 3, and the 2-rakat unit lacks a takbir before tashahhud.
- The power button sleeps the screens but the Pi stays running, so the mat still draws a few watts
  doing nothing. Running a day on a battery wants a proper shutdown between prayers, woken by the
  Pi's RTC alarm from the prayer times the app already works out. Not built yet. A UPS HAT that
  cuts its output after shutdown would stop the wake working, so that is worth checking before
  buying one.
- Whether to play a recitation aloud while actually praying is a question for your reviewer;
  in prayer a person recites themselves. It is off by default and is meant for learning and
  practice rather than for use inside the prayer.
- The English is a plain-English meaning written for this app, not a published translation, and
  the non-Qur'anic wordings were typed from memory of the standard Hanafi texts. Both need
  checking by a qualified reviewer before anyone relies on them.
- A Bluetooth keyboard paired with the Pi would also be treated as the prayer button.
- The du'as are in two parts. The ten Qur'anic ones are sliced out of the Qur'an already on the
  mat by `tools/build_duas.py`, so not one word of Arabic is typed in that file. The twenty-three
  from hadith are built by `tools/build_dua_hadith.py`, which does the same job a different way:
  each one carries two ANCHORS, a few words at its start and a few at its end, and the tool finds
  a narration holding both and lifts the text between them out of the corpus, vowels and all.
  Nothing is typed from memory there either. Every line is then looked for again in a second,
  independent dataset, and only the seven collections BOTH datasets carry are used -- lifting
  from Musnad Ahmad and checking against a corpus that does not contain it would be no check at
  all. A du'a that cannot be lifted, or that the second corpus lacks, is refused and not written.
  Rebuild with:

      python3 tools/build_dua_hadith.py --second <folder of hadith-api ara-*.json>
      python3 tools/build_duas.py

  `assets/content/duas/duas.json` says `reviewed: false` and it means it. The Arabic is the
  corpora's, letter for letter; the English is a plain rendering written for this app; where each
  du'a starts and stops, and which of the eighteen kinds it is filed under, are judgements made
  here. All three need a qualified reviewer. The filing is one line per du'a in the two builders
  so a reviewer can move one by changing a word.
- The du'as from hadith have no transliteration. The Qur'anic ones do, because it came out of the
  checked Qur'an text; typing twenty-three more by hand is the sort of thing this project has
  avoided everywhere else, so the line is left out rather than guessed at and the card shows no
  gap where it would be.
- There are no recordings of the du'as yet. The play mark on each card opens the du'a for now, so
  it is not a dead button; it is where the audio goes once there is any.
- A kind shows two du'as, not all of them, so the Arabic can be drawn at a size that reads from
  across the room. Which two is drawn fresh each time the kind is opened, and every kind holds at
  least three, so the pair changes and over a few visits the whole kind is seen. The pick belongs
  to opening the kind rather than to the screen being shown: step into a du'a and press Back and
  the same two are still there.
- The du'a board has no Back button. That strip along the bottom was costing height the Arabic
  wanted, and there are two other ways off the screen -- Main screen on the strip above, and the
  Du'as tile on the 7in. A test checks the board is not a dead end, because taking the last way
  out off it would be an easy thing to do by accident.

## 3.62: the 99 names read out, Friday and the five pillars told aloud, and Urdu that joins

### The 99 names

A tap on a name, or an arrow, says it in Arabic; it is the same recording in every language. The tour that starts by itself is
quiet. **Story mode** (`salaah/story_names.py`) reads the page out: the banner and the title give way to the long picture, the
saying at the top is read, and then the names, a second between each and the next, each turning red as it is heard, with its card on
the 7". It runs on a clock of its own, sound or no sound, so the ring's middle button holds the story and not the player. **The names
are one recording played straight through.** Played one at a time, the mat's loudspeakers woke too late for the first sound and
Al-Malik was heard as "l-Malik". For the same reason a name that is tapped begins with three quarters of a second of quiet. The gap and
that quiet are `GAP` and `BEFORE` in `tools/story/build_names.py`.

The saying is recorded in English only, and another language begins with the names: add `"fr": {...}` under `"opening"` in
`assets/content/topics/names/story.json` and a picture in that language. `ink.png` says which dots of the picture are lettering;
run `tools/story/names_ink.py` whenever `99-names.png` changes. `said.json` says where each name is in `said.mp3`. To put a name
right, make it by itself as `name 41.mp3` beside the groups and run `tools/story/build_names.py`. **No scholar or teacher has
heard any of it yet**: see the README.txt beside them.

### Friday and the five pillars

Both have a Story mode in English. Friday's and the pillars' films are mended: nothing bends or sways that should stand
still, and the window bars that made crosses are gone. In the second Friday picture the level shadow on the stone ledge is
painted out too, so that it makes no cross.

### Urdu

The Latin face has some of Urdu's letters and not others, and a word drawn from two faces comes apart. The name's card,
the story keys, the Knowledge pages' titles and the prayer times along the top are now given the face that joins them
(`render.joined`, and `Fonts.for_panel` where the words are painted). Arabic takes the same face in those places.
**Other titles elsewhere on the mat have not been gone through.**

## 3.65: the town fits itself, and the times sit on the Kaaba

- **The town, its pin and the clock** are up to twice their old size. A long name is written smaller until it all
  goes in, and is cut only past the least size (`fit_the_town` in `ui.py`). On a mirrored strip the town is written
  after the clock, so that the pin stays beside the town.
- **The five times** on the home page are placed so that Isha's figures stand on the line of the Kaaba's foot.
  `KAABA_FOOT` is measured on the drawings in `assets/welcome`: a new drawing means measuring it again
  (`tests/test_edits_365.py` does, and fails if it is wrong).

## The six kalima on both screens, and told one after another

- **Each page**: the Arabic has the big screen to itself. Its name, how it is said, what it means and one fact about it are on the 7"
  (`KalimaWords`). Under the picture of the six, the 7" says where the set comes from. A mat with one screen keeps the page it had.
- **Story mode** (`salaah/kalima_story.py`): all six, one after another, over the whole of the big screen, each word turning red as it
  is said and staying red. From the picture it begins with the first; from a page, with that one. Pause, Close, the ring, Home, the
  call to prayer and sleep do what they do in the other stories.
- `"lines"` in the file says how many words go on each line in Story mode, where the break matters: the first kalima breaks between its two halves.
- **The facts** are `"fact"` and `"set"` in `assets/content/duas/kalima.json`. The names, the meanings and
  the facts are there in all ten languages. **All of it but the English meanings is a draft**: no scholar has read the facts, and no
  native speaker has read the other languages. A mat set to Arabic only shows the name and the fact in Arabic, and no meaning.
- **Names**: Tayyibah and Shahadah on the picture, as on the pages. The label pictures keep their file names.
- **The times** in that file were measured in the recordings of 1 January 2027. `tools/build_kalima_times.py` is not needed for them.

## The globe: two fingers, and ten places to visit

- **Two fingers** (`_touch`, `_two`, `_pinched` in `salaah/our_world/page.py`): a pinch brings the earth nearer, up to three times
  (`CLOSEST`), and what is between the fingers stays there. A twist past 12 degrees (`LEVEL`) tilts it, and north comes back to the top when
  they let go. One finger does what it did, now as far as the poles. `-` and `+` on the 7" do the same as a pinch, and so does a wheel. Where
  touches come in a way that is not understood, one finger works as before and the log says `our world: one finger only`.
- **A good push** keeps it turning gently (`CRUISE`) until it is touched. Not in Saver (`calm`). A minute with nobody touching it and it goes
  back to you and Makkah (`REST`), unless a place, a town or a prayer was chosen.
- **More towns** are named the nearer it is (`STEPS`), from the same `cities.json`. They are chosen a few at a time after the page opens.
- **Places to visit**: `assets/our-world/places/places.json`, and a painting beside it for each, `<key>.webp`, 4:3. To add one, add it to the
  list with its `lat`, `lon`, `tz`, `zoom` and words, and put its painting there. No code. The list holds ten on the 7"; more are smaller.
  A place that would lie on another mark is not drawn until the earth is near enough, and is always in the list.
- **All the words are drafts.** Makkah, Madinah and Al-Aqsa name hadith by number and are for a scholar first.
- The earth's picture is 3,072 dots wide. Past three times it is soft, and nearer than that needs a larger one. The Pi's graphics take at most
  4,096 in one piece, so a larger one would have to be cut up.
- Tests: `tests/test_globe.py`. They want `GALLIUM_DRIVER=llvmpipe` where there is no graphics chip: softpipe is too slow for the ones that wait.

## The light on the front

| The light | The mat |
|---|---|
| Steady | Starting, or awake |
| A slow blink (one second in four) | Asleep and charging |
| Dark | Asleep and full, asleep on the battery, or switched off |

**From the first seconds after power.** Once on each mat, from the app's folder, with the password:
`sudo python3 salaah/early_light.py on`, then a restart. It adds `gpio=27=op,dh` to the Pi's own start-up file
(`/boot/firmware/config.txt`, a copy of which is kept beside it), which is read before Linux is. `look` says how it is,
`undo` takes it away. Until then the light waits for the app, as it did. `install.sh` does it on a new mat.

**The blink** (`salaah/charging_light.py`) needs the battery board, and a `pinctrl` that runs without sudo: through sudo every
blink would be a line in the system's log, so there the light stays dark as before. With the Pi shut down nothing of
ours is running, so the light cannot show charging then. The board has a small light of its own for that.

## The family: profiles, "Who prayed?" and the parents' page

What is remembered is in `salaah/family.py` and the screens are in `salaah/family_ui.py` (`win.family`).

- **Settings, Family** is behind the grown-ups' PIN; a mat without one chooses it there first. Up to six people, each with a
  name, a picture and a ring of their own colour. **The picture says what kind of account it is**: Boy and Girl are children,
  Dad and Mum are adults.
- **The home page** has their pictures to the right of the Kaaba (bottom left in Ramadan and at Eid). Touching one says who is
  here; touching it again, or the mat going to sleep, makes it everybody's. **Nobody has to choose before they pray.** A mat
  with no family looks as it always did.
- **"Who prayed?"** takes the place of "End of Salaah" after a fardh whose time has begun. Everybody who is touched gets that
  prayer's lamp. Whoever is here is ticked already, in that prayer's own time only. The ring answers it: up and down go along
  the pictures, the middle button ticks, and past the last of them it is Done. After three minutes it closes by itself.
- **A child's own page** lets them touch today's and yesterday's lamps, for a prayer somewhere else, and says that their
  parents can see it.
- **The parents' page** has two things for each child: a week of lamps, and the time today, this week and altogether. Time
  runs while that child's picture is chosen and the mat is being used, or something on it is being listened to; after five
  minutes of neither it stops.
- **AN UNLIT LAMP IS NEVER CALLED MISSED**, and nothing is counted from it. The mat knows only what it was told, and there are
  days when somebody does not pray. There are no points and no comparing.
- **Adults are not watched.** Their lamps are kept for today only, no time is kept, and they are not on the parents' page.
- **It all stays on the mat**, in `settings.json` under `family`. When the PIN goes, by any road, the lamps and times go with
  it (`pin.forget`), because the next PIN may be a child's own.
- The pictures in `assets/family/` are black lines with nothing behind them, and no faces.
- **The words in the other eight languages are drafts**, for a reader of each to check.

## 3.66: a digital clock, the ring sign while praying, and the shahada turning red

- **The time** has left the town's line for figures of its own next to the ring (`DigitalClock` in `banner_icons.py`).
  The seven bars are drawn, so no lettering is shipped for them. The town has the room the time had.
- **The prayer steps' strip** has the ring sign of the other strips where it had a green or red circle: green with the
  ring, faint without. It now answers only for the ring. The circle was green for a speaker's keys too.
- **The pillars story, the shahada slide**: the Arabic turns red word by word as it is recited, on the 7" or, on a mat
  without one, on the big screen. The moments are `"arabic"` in that page of `pillars/story/en.json`. That story still
  plays the first kalima's earlier recording, which has no measured times, so these were worked out from the newer
  recording's times and are for an ear to check. `tools/story/build_story.py` writes them itself on a rebuild, and a
  rebuild would take the newer recording and its measured times.

