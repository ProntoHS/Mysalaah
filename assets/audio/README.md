# Recordings

**Two kinds of recording live here, a generated voice and two downloaded azaans, and the guard checks
each by name.**

Until 2.09 `test_no_audio_ships_without_a_licence_beside_it` skipped the whole of
`assets/audio`, on the grounds that this README documented it file by file. That was true of
the 26 prayer recitations in the table below and of nothing else, so the exemption quietly
carried 11.9MB it was never meant to cover. It now names the two azaans and nothing else, so
every other file in here has to be accounted for below or the suite fails — including anything
added later.

## Generated voice — the 48 in `duas/` and the 6 in `kalima/`

Harry: *"all 48 du'as and 6 kalima are ai voice generated"*, with **ElevenLabs
(elevenlabs.io) on a paid tier**, voice **Fahad**, on a **v2-generation model**.

ElevenLabs' own documentation says a paid subscription carries a commercial licence with no
time limit, where the free plan "does not include a commercial license and cannot be used for
any commercial purpose". Two conditions sit on that, and the v2 answer settles the first:

- **Beta Services** cannot be used commercially or in production at all. The v2-generation
  models are generally available rather than beta, so this does not apply. It was worth
  establishing rather than assuming: v3 spent a long stretch labelled alpha, and "ElevenLabs on
  a paid tier" would not have distinguished them.
- **Attribution** on paid plans "depends on your agreement with ElevenLabs" rather than being
  waived outright. **Still unchecked** against the account these were made on, and the one
  thing left on this entry.

Two things about these 54 files are not licensing questions and should not be filed as though
they were. A **synthesised voice reciting du'as and the kalima** is a question for a scholar,
separately from whether the words are right. And the **pronunciation** is whatever the model
produced: tajwid is exactly what a synthetic voice gets subtly wrong in ways a non-speaker
cannot hear, and this is a teaching tool for a child. Nothing here has been reviewed by anyone
qualified.

**The six kalima were made again on 1 January 2027**, in the same voice, on ElevenLabs' **v4** model. The plan they were made on, and
so the commercial licence, is **to be confirmed**. They were checked word by word against the page with two speech recognisers; the
old fourth had left out eleven of its thirty words. That says the words are there. It does not say they are pronounced well.

These are named by path below because the guard matches on the path. Their file names are
bare numbers, so a rule that looked for the NAME alone would be satisfied by any text
containing a digit — which is no check at all.

**`duas/` (48):** `audio/duas/1.mp3`, `audio/duas/10.mp3`, `audio/duas/11.mp3`, `audio/duas/12.mp3`, `audio/duas/13.mp3`, `audio/duas/14.mp3`, `audio/duas/15.mp3`, `audio/duas/16.mp3`, `audio/duas/17.mp3`, `audio/duas/18.mp3`, `audio/duas/19.mp3`, `audio/duas/2.mp3`, `audio/duas/20.mp3`, `audio/duas/21.mp3`, `audio/duas/22.mp3`, `audio/duas/23.mp3`, `audio/duas/24.mp3`, `audio/duas/25.mp3`, `audio/duas/26.mp3`, `audio/duas/27.mp3`, `audio/duas/28.mp3`, `audio/duas/29.mp3`, `audio/duas/3.mp3`, `audio/duas/30.mp3`, `audio/duas/31.mp3`, `audio/duas/32.mp3`, `audio/duas/33.mp3`, `audio/duas/34.mp3`, `audio/duas/35.mp3`, `audio/duas/36.mp3`, `audio/duas/37.mp3`, `audio/duas/38.mp3`, `audio/duas/39.mp3`, `audio/duas/4.mp3`, `audio/duas/40.mp3`, `audio/duas/41.mp3`, `audio/duas/42.mp3`, `audio/duas/43.mp3`, `audio/duas/44.mp3`, `audio/duas/45.mp3`, `audio/duas/46.mp3`, `audio/duas/47.mp3`, `audio/duas/48.mp3`, `audio/duas/5.mp3`, `audio/duas/6.mp3`, `audio/duas/7.mp3`, `audio/duas/8.mp3`, `audio/duas/9.mp3`

**`kalima/` (6):** `audio/kalima/1.mp3`, `audio/kalima/2.mp3`, `audio/kalima/3.mp3`, `audio/kalima/4.mp3`, `audio/kalima/5.mp3`, `audio/kalima/6.mp3`

## Generated voice — the 3 in `praise/`

**`praise/` (3):** `audio/praise/1.mp3`, `audio/praise/2.mp3`, `audio/praise/3.mp3`

The same source and the same terms as the 54 above: Harry supplied them in November 2026 as
**ElevenLabs (elevenlabs.io) on a paid tier**, voice **Fahad**, on a **v2-generation model**.
Everything the section above says about that licence, and about the attribution clause still
being unchecked, applies to these three without change.

They are the three praise phrases **Alhamdulillah, SubhanAllah and MashaAllah**, played in
turn when a child finishes a game, so each gets its turn rather than being picked at random.

**WHICH FILE HOLDS WHICH PHRASE IS NOT RECORDED HERE, BECAUSE IT IS NOT KNOWN.** The files
arrived named by the time they were generated and nobody has identified them one by one since.
They are numbered rather than named for that reason: `praise/1.mp3` claims only to be one of
the three. Harry, asked: *"doesnt really matter what file name is aslong as they are tagged
and rotated"* -- which is true of the behaviour, since any of the three suits a finished game
and all three are used. It stops being true the moment anything wants a particular phrase at a
particular moment, and that is when somebody has to listen to them and write it down here.

What IS known about them, by measurement rather than by ear: they are three different
recordings and not the same clip attached twice -- their loudness envelopes correlate at 0.12,
0.31 and 0.49 against each other, where the same recording at a different bitrate correlates
at 1.0000. Each was re-encoded from ~220kbps to 96kbps mono on the way in, 120KB down to 54KB,
and each matches its source at 1.0000.

Two things about these three are not licensing questions. **Whether a synthesised voice should
say these words at all** is the same question as for the 54 du'as, and unanswered in the same
way. And **whether praise phrases belong as a reward for finishing a puzzle** is a question
this file cannot settle: it was put to Harry, who said *"they are indeed praise phrases and
wouldnt you praise a child / someone upon completion of a task"*. That is his decision,
recorded as his decision. It has not been reviewed by anyone qualified, as nothing here has.

## Downloaded — `azaan.mp3` and `azaan-fajr.mp3`

**These two are the open problem, and they are the two the guard still skips by name.**

Harry: *"the 2 azaans were available via download off the internet"*. Availability is not a
licence. Nearly every recorded adhan is a performance someone owns, and `salaah-*.zip` is a
public release asset on a public repository — so these are redistributed to anyone who clicks,
whether or not a mat is ever sold. Harry is finding replacements with terms that can be written
down; until then the exemption in the guard is two file names, visible in the test, rather than
a folder-wide skip nobody could see.

`azaan.mp3` was re-encoded in 2.08 — 192kbps stereo to 96kbps mono, 3.50MB to 1.75MB. It is the
same recording: the loudness envelopes of the old file and the new correlate at 0.9999 against
0.049 for a different recitation, the length matches to the millisecond and the first sound
falls on the same sample, so the word timings in `assets/content/azaan/` are untouched. A
re-encode inherits whatever standing the original had, which here is the gap above.

## Generated voice — the 26 prayer recitations

**These are an AI voice from ElevenLabs too.** Harry, 26 December 2026: *"the prayer recording are
ai voces from elevenlabs"*. Until then this section was headed "Harry's own", because he supplied
them, and the Sources page said nothing about them. It does now.

**Made again on 1 January 2027**: voice **Fahad**, model **Eleven v4**, all 26 by Harry from a script of the mat's own words.
**Still to be written down:** whether they were made on the paid plan. The free plan does not allow commercial use.

Two of the recordings they replace had mistakes in them. `ayat_kursi` had an extra word ("wa la MA ya'uduhu"), and `fatiha`
ended with an ameen that the next screen then said again.

**For the scholar, before anything else here:** seven of the 26 are passages of the Qur'an
(`fatiha`, `ayat_kursi`, `kawthar`, `ikhlas`, `falaq`, `nas`, `rabbana_atina`). Whether a generated
voice may recite the Qur'an to a child who is learning it, and whether it does so correctly, are his
to answer. Nothing here has been reviewed by anyone qualified.

**By path (26):** `audio/alhamdulillah.mp3`, `audio/allahu_akbar.mp3`, `audio/ameen.mp3`, `audio/ayat_kursi.mp3`, `audio/dhikr_salam.mp3`, `audio/dhikr_tahlil.mp3`, `audio/falaq.mp3`, `audio/fatiha.mp3`, `audio/ikhlas.mp3`, `audio/istiftah.mp3`, `audio/istighfar.mp3`, `audio/jalsa_dua.mp3`, `audio/kawthar.mp3`, `audio/nas.mp3`, `audio/qunut_1.mp3`, `audio/qunut_2.mp3`, `audio/rabbana_atina.mp3`, `audio/ruku_tasbih.mp3`, `audio/salam.mp3`, `audio/salawat.mp3`, `audio/subhanallah.mp3`, `audio/sujood_tasbih.mp3`, `audio/taawwudh_basmala.mp3`, `audio/takbir.mp3`, `audio/tashahhud.mp3`, `audio/tasmi_tahmid.mp3`

One recording per recitation. Each `<key>.mp3` has a `<key>.json` beside it holding the start and end of every line and word,
which drives the red highlight. Where each word begins was found in the recording by a speech recogniser (`"estimated": false`),
and has not been checked by ear. To put one right: `./run.sh --tap-timings`.

They are as he supplied them but for this: the best of three takes of each short phrase, a pause of about half a second between lines, and
one loudness, -20 LUFS. The third verse of `falaq` comes from a second recording of the whole surah. No word was cut or joined.

The names in the second column are those of the recordings of September 2026.

| Key | Supplied as | Plays on | Notes |
|---|---|---|---|
| `takbir` | Takbir_al-Ihram.mp3 | every Allahu akbar screen | |
| `istiftah` | Dua_al-Istiftah - updated.mp3 | the opening dua | *subhanaka llahumma…* |
| `taawwudh_basmala` | Seeking_Refuge.mp3 | a'udhu billah | no basmala; that is on the Fatiha screen |
| `fatiha` | al-fatiha.mp3 | Al-Fatiha | begins with the basmala |
| `ameen` | ameen.mp3 | after every Al-Fatiha | |
| `kawthar` | al-kawthar.mp3 | Al-Kawthar | begins with the basmala |
| `ikhlas` | al-ikhlas.mp3 | Al-Ikhlas | begins with the basmala |
| `ruku_tasbih` | Ruku_Bowing.mp3 | ruku | said once in the file; played three times (X3) |
| `tasmi_tahmid` | rising_from_ruku.mp3 (the second one) | standing up from ruku | *sami'a llahu liman hamidah, rabbana laka l-hamd*, with a pause between them |
| `sujood_tasbih` | Sujud_Prostration.mp3 | sujood | said once in the file; played three times (X3) |
| `jalsa_dua` | Rabbighfir_li.mp3 | sitting between the two sujood | said once in the file; played twice (X2) |
| `tashahhud` | Tashahhud.mp3 | tashahhud | |
| `salawat` | Salawat.mp3 | salawat | |
| `rabbana_atina` | For_Good_in_Both_Worlds.mp3 | after the salawat | |
| `salam` | Ending_Salah.mp3 | salam | said once in the file; played twice (X2) |
| `istighfar` | Astaghfirullāh.mp3 | after the salam of a fardh prayer | said once in the file; played three times (X3) |
| `ayat_kursi` | Ayat_al-Kursi.mp3 | after astaghfirullah, fardh prayers | nine lines, split at the verse's pause marks; the reciter pauses at all eight |
| `dhikr_salam` | Supplication.mp3 | the top dua on the beads screen | plays as the screen appears |
| `subhanallah` | Subhanallah.mp3 | each count of the first bead | |
| `alhamdulillah` | Alhamdulillah.mp3 | each count of the second bead | |
| `allahu_akbar` | Allahu_Akbar.mp3 | each count of the third bead | |
| `dhikr_tahlil` | Supplication - end.mp3 | the bottom dua on the beads screen | plays after the 99th count |
| `qunut_1`, `qunut_2` | witr_qunut.mp3 | the two qunut screens in witr | two recordings |
| `falaq` | Al-Falaq.mp3 | Al-Falaq | begins with the basmala |
| `nas` | An-Nas.mp3 | An-Nas | begins with the basmala |

Every screen in every prayer has a recording, except the intention, which is read rather than recited.

The old recordings had their words' times estimated by `tools/build_audio_timings.py`, from the pauses and the length of each word. Do not
run it on these: it would put an estimate in place of what was found.
