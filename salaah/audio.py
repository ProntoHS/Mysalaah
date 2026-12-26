"""Recitation audio, and the word timings that drive the red highlight.

Timings live in a JSON file next to the audio:

    {"schema": 1, "file": "fatiha.mp3", "reciter": "...", "estimated": true,
     "segments": [{"start": 1.59, "end": 4.99,
                   "words": [{"start": 1.59, "end": 2.2}, ...]}, ...]}

One segment per verse, in the same order as the Arabic in content/core/arabic.json, and one
word per space-separated word of that verse. `estimated` marks timings that were worked out
by arithmetic rather than by ear; tools/tap_timings.py replaces them with real ones.

Playback shells out to a player (ffplay, mpg123, cvlc or mpv), so no extra Python packages are
needed and nothing is required at all on machines with no sound. Position is tracked with the
clock rather than asked of the player, which is accurate enough for highlighting words and
keeps every player interchangeable.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import signal
import subprocess
import threading
import time
from dataclasses import dataclass
from pathlib import Path

SCHEMA = 1

MIN_VOLUME = 0
MAX_VOLUME = 100


def clamp_volume(value: int) -> int:
    return max(MIN_VOLUME, min(MAX_VOLUME, int(value)))


class Output:
    """Where the mat's volume lives since 2.68: the OUTPUT, not each player's arguments.

    WHY IT MOVED. Every player here took its level as a command-line argument, baked in when
    the process started. That is fine for a verse, which lasts seconds, and wrong for the
    radio, which does not stop: Harry turned the radio from 80 down to 25 and heard nothing
    change until he stopped the station and started it again. His conclusion was the right one
    and wider than the bug he found -- "when someone is listening to the quran or doing pray
    steps, in fact all audio should respond in real time, not just the radio".

    One `wpctl set-volume` on the default sink does that for everything at once, including
    whatever is already sounding. `[mat]` Tested on the mat on 3 December 2026 with the radio
    playing: the level changed while it played.

    IT IS ALSO THE SAFER HALF OF THE CHOICE, which is not obvious. The other way to do this is
    per-stream, setting the volume on the player's own node once it appears -- but a node does
    not exist until the stream starts, so the player would have to be launched at full volume
    and turned down a moment later. A blast of full volume beside a sleeping child is not a
    risk worth taking to avoid some arithmetic. A sink level is already in place before
    anything plays.

    WHAT IT COSTS, all three stated to Harry before it was built and accepted by him:
      - the speaker's own volume moves with the mat's, because they are now one control;
      - the level outlives the app, because it lives in the output;
      - every player must launch at FULL, or the level would be applied twice and 80 would
        really be 64. That is what launch_volume below is for.

    AND IT FAILS BACK. A mat with no wpctl -- or one where the call fails -- keeps the old
    behaviour exactly: the players take the level in their arguments and the radio goes back
    to needing a restart. Worse than this, better than silence, and it is the behaviour every
    release up to 2.67 had.
    """

    TOOL = "wpctl"
    SINK = "@DEFAULT_AUDIO_SINK@"
    #: Long enough for a Bluetooth sink to answer, short enough that a volume press cannot
    #: feel like a hang. The mat's own wpctl calls elsewhere use ten.
    PATIENCE = 5

    def __init__(self, run=None):
        self._run = run or self._really_run
        #: None until the first attempt; then True or False as of the LAST attempt. Not for
        #: the life of the app -- see again().
        self.carrying: bool | None = None
        #: The level last put on the output successfully, which is the one again() re-asserts.
        #: Held here rather than read back from a player, so there is one answer to "how loud
        #: is this mat" and no way for a stale copy to be pushed back onto the output.
        self.level: int = MAX_VOLUME

    @staticmethod
    def _really_run(command: list[str], timeout: int):
        import subprocess
        return subprocess.run(command, capture_output=True, text=True, timeout=timeout)

    def here(self) -> bool:
        return shutil.which(self.TOOL) is not None

    def set(self, volume: int) -> bool:
        """Put the level on the output. True if it took.

        The level is sent as a fraction, which is what wpctl wants, and the mat's own scale is
        0-100. Any failure answers False and leaves `carrying` false, so the players go back
        to carrying it themselves rather than the mat going quiet.
        """
        if not self.here():
            self.carrying = False
            return False
        want = clamp_volume(volume) / MAX_VOLUME
        try:
            done = self._run([self.TOOL, "set-volume", self.SINK, f"{want:.2f}"],
                             self.PATIENCE)
        except Exception:                   # noqa: BLE001 - a volume is not worth a crash
            self.carrying = False
            return False
        self.carrying = getattr(done, "returncode", 1) == 0
        if self.carrying:
            self.level = clamp_volume(volume)
        return bool(self.carrying)

    def again(self) -> bool:
        """Put the level on again, and say whether it took. Asked before every launch.

        WHY EVERY LAUNCH, at the cost of one command per verse. The players run at FULL while
        the output is carrying the level, so an output that works at startup and stops later
        would mean the next verse playing at 100% with nothing turning it down -- in a
        bedroom, at Fajr. Checking once at startup catches a mat with no wpctl; it does not
        catch a wpctl that worked and then did not. Harry was asked whether the extra command
        was worth it and said it was.

        IT ALSO RE-APPLIES THE LEVEL, which is the second reason and nearly as good. The sink
        changes under the mat whenever a speaker connects or drops, and a new sink arrives
        with its own volume rather than the mat's. Re-asserting before each launch means the
        first thing played through a newly connected speaker is at the level the mat is set
        to, without anything having to watch for the change.
        """
        return self.set(self.level)


#: The mat's one output, set up by the window at startup. None means nothing has looked yet,
#: which is the state every test starts in and the state a bare import should stay in.
THE_OUTPUT: Output | None = None


def launch_volume(volume: int) -> int:
    """What to put in a player's arguments.

    FULL when the output is carrying the level, because applying it in both places would
    multiply them together. The player's own level otherwise, which is what every release
    before 2.68 did everywhere.

    ASKED FRESH EVERY TIME rather than read from a flag set at startup. See Output.again for
    why that is worth a command per verse: the answer can change while the mat is running,
    and the way it changes is the dangerous direction.
    """
    if THE_OUTPUT is not None and THE_OUTPUT.again():
        return MAX_VOLUME
    return clamp_volume(volume)


# player -> how to say "play FILE from START for LENGTH seconds at volume V, without a window"
PLAYERS = {
    "ffplay": lambda f, s, d, v: ["ffplay", "-nodisp", "-autoexit", "-loglevel", "quiet",
                                  "-volume", str(v),
                                  "-ss", f"{s:.3f}", "-t", f"{d:.3f}", str(f)],
    "mpv": lambda f, s, d, v: ["mpv", "--no-video", "--really-quiet", f"--volume={v}",
                               f"--start={s:.3f}", f"--length={d:.3f}", str(f)],
    "mpg123": lambda f, s, d, v: ["mpg123", "-q", "-f", str(int(32768 * (v / 100) ** 2)),
                                  "-k", str(int(s * 38.28)),
                                  "-n", str(int(d * 38.28)), str(f)],
    "cvlc": lambda f, s, d, v: ["cvlc", "--intf", "dummy", "--quiet", "--play-and-exit",
                                f"--gain={v / 100:.2f}",
                                f"--start-time={s:.3f}", f"--stop-time={s + d:.3f}", str(f)],
}


def find_player() -> str | None:
    for name in PLAYERS:
        if shutil.which(name):
            return name
    return None


@dataclass(frozen=True)
class Span:
    start: float
    end: float

    def holds(self, t: float) -> bool:
        return self.start <= t < self.end


@dataclass
class Timings:
    audio: Path
    segments: list[Span]
    words: list[list[Span]]
    estimated: bool = True
    reciter: str = ""
    #: Tapped in on the mat with the ring, so the player's delay is already inside them.
    tapped: bool = False

    @staticmethod
    def load(path: Path) -> "Timings | None":
        try:
            d = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        if d.get("schema") != SCHEMA:
            return None
        segments, words = [], []
        for seg in d.get("segments", []):
            segments.append(Span(float(seg["start"]), float(seg["end"])))
            words.append([Span(float(w["start"]), float(w["end"])) for w in seg.get("words", [])])
        if not segments:
            return None
        return Timings(path.parent / d["file"], segments, words,
                       bool(d.get("estimated", True)), d.get("reciter", ""),
                       "tapped in by ear on the mat" in str(d.get("note", "")))

    def span_for(self, first: int, last: int) -> Span | None:
        """One span covering segments [first..last], which is what a screenful holds."""
        if first < 0 or last >= len(self.segments) or first > last:
            return None
        return Span(self.segments[first].start, self.segments[last].end)

    def word_at(self, segment: int, t: float) -> int | None:
        """Which word of this verse is being recited at time [t], if any."""
        if not (0 <= segment < len(self.words)):
            return None
        for i, span in enumerate(self.words[segment]):
            if span.holds(t):
                return i
        return None


REST = 0.5   # seconds of quiet between one saying and the next, when a phrase is repeated

#: HOW LONG A PLAYER TAKES TO BE HEARD, in seconds. position() counts from the moment the player
#: is launched, and the sound comes about this much later, so words lit by position() go red
#: before they are said. Set by Harry by ear on the mat, on the du'as and then asked for on the
#: Qur'an page, 26 December 2026: "i think it needs the 0.5s difference we did earlier".
LATE = 0.50


def heard(position: float | None, timings=None) -> float | None:
    """What can be HEARD when the player says it is at [position]: ask this which word to light.

    NOT TAKEN OFF position() ITSELF, because two things already allow for it. The du'a house
    has the same wait of its own (dua_house/voice.py), and so have word timings that were
    tapped in on the mat, where the delay is inside every tap: see timing.py. Hand those over
    as [timings] and nothing is taken off them. Below nought no word is lit yet.
    """
    if position is None or getattr(timings, "tapped", False):
        return position
    return position - LATE


class Recitation:
    """Plays part of a file and reports how far through it is.

    A phrase said more than once (X3 in ruku and sujood, X2 for the salam) is played that many
    times, with a short breath between, and the position starts again from the top each time so
    the red highlight follows every saying."""

    def __init__(self, player: str | None = None, volume: int = 80):
        self.player = player or find_player()
        self.volume = clamp_volume(volume)
        self._process: subprocess.Popen | None = None
        self._started = 0.0
        self._span: Span | None = None
        self._audio: Path | None = None
        self._times_left = 0              # repeats still to come after this one
        self._resting_since: float | None = None
        self._held = False                # suspended by the ring's middle button
        self._held_at = 0.0               # when, so the clock can leave out the time spent held

    @property
    def available(self) -> bool:
        return self.player is not None

    @property
    def playing(self) -> bool:
        return self._process is not None and self._process.poll() is None

    @property
    def busy(self) -> bool:
        """Playing, or between two sayings of a repeated phrase."""
        return self.playing or (self._span is not None and self._times_left > 0)

    @property
    def held(self) -> bool:
        """Stopped where it stands by the ring, as opposed to finished or never started."""
        return self._held and self.playing

    def hold(self) -> bool:
        """Freeze the player where it is, so the next press carries on from the same word.

        Harry, 3 December 2026: "can i make it stop/pause the quran and radio, pressing again
        will resume it."

        SIGSTOP AND SIGCONT, which is the only way to pause a player this app drives. It
        shells out to ffplay, mpg123, cvlc or similar and reads nothing back from them; there
        is no channel to ask one to pause on. Suspending the process is cruder and does
        exactly what is wanted here -- the sound stops dead, the file position does not move,
        and continuing resumes mid-word.

        It is honest for a FILE and would not be for a live stream, which is why Stream below
        does something different: a suspended stream either falls behind the broadcast or
        comes back to silence. Same button, two mechanisms, because the two things being
        played are not the same kind of thing.
        """
        if not self.playing or self._held:
            return False
        try:
            self._process.send_signal(signal.SIGSTOP)
        except (OSError, AttributeError):
            return False
        self._held = True
        self._held_at = time.monotonic()
        return True

    def carry_on(self) -> bool:
        """Let a held player go again, from exactly where it stopped."""
        if not self._held:
            return False
        self._held = False
        # THE TIME SPENT HELD IS NOT TIME PLAYED, since 2.84. position() is a clock rather than a
        # question put to the player, so without this a recitation paused for ten seconds came
        # back with the red ten seconds ahead of the voice.
        self._started += time.monotonic() - self._held_at
        if self._process is None or self._process.poll() is not None:
            return False
        try:
            self._process.send_signal(signal.SIGCONT)
        except (OSError, AttributeError):
            return False
        return True

    def set_volume(self, volume: int) -> None:
        """The volume is handed to the player as it starts, so a change part way through a
        recitation takes effect on the next screen rather than straight away."""
        self.volume = clamp_volume(volume)

    def play(self, audio: Path, span: Span, times: int = 1) -> bool:
        self.stop()
        if not self.available or not audio.is_file() or span.end <= span.start:
            return False
        if self.volume <= MIN_VOLUME:       # turned all the way down is silence, not quiet
            return False
        self._audio = audio
        self._times_left = max(1, int(times)) - 1
        return self._start(span)

    def _start(self, span: Span) -> bool:
        command = PLAYERS[self.player](self._audio, span.start, span.end - span.start,
                                       launch_volume(self.volume))
        try:
            self._process = subprocess.Popen(command, stdout=subprocess.DEVNULL,
                                             stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL)
        except OSError:
            self._process = None
            self._span = None
            self._times_left = 0
            return False
        self._started = time.monotonic()
        self._span = span
        self._resting_since = None
        return True

    def stop(self) -> None:
        # LET IT GO BEFORE ASKING IT TO STOP. A suspended process does not act on SIGTERM
        # until it is running again, so terminating a held player would wait the full half
        # second and then kill it -- half a second of a child standing in front of a mat
        # that has not responded, every time the screen is left while the sound is paused.
        if self._held and self._process is not None and self._process.poll() is None:
            try:
                self._process.send_signal(signal.SIGCONT)
            except OSError:
                pass
        self._held = False
        if self._process is not None and self._process.poll() is None:
            self._process.terminate()
            try:
                self._process.wait(timeout=0.5)
            except subprocess.TimeoutExpired:
                self._process.kill()
        self._process = None
        self._span = None
        self._times_left = 0
        self._resting_since = None

    def position(self) -> float | None:
        """Where we are in the audio file, in seconds, or None when nothing is sounding: the
        recitation has finished, or it is the breath between two sayings. Call it often; it is
        also what starts the next saying of a repeated phrase once the breath is over."""
        if self._span is None:
            return None
        if self.playing:
            now = self._held_at if self._held else time.monotonic()
            return self._span.start + (now - self._started)
        if self._times_left <= 0:
            return None
        now = time.monotonic()
        if self._resting_since is None:
            self._resting_since = now
        if now - self._resting_since < REST:
            return None
        self._times_left -= 1
        if not self._start(self._span):
            return None
        return self._span.start


# Longer than any call to prayer. Every player stops at the end of the file regardless, so this
# only has to be an upper bound -- it saves asking the file how long it is, which would mean
# depending on a tool that may not be installed.
WHOLE = 3600.0


# player -> how to say "play this URL, from wherever it is now, at volume V, no window".
#
# A live stream is the same players and a shorter command: there is no seeking to a position
# in something that has no beginning, and no length to stop after. Every one of these takes a
# URL exactly where it takes a path, which is why the radio needed no new dependency -- the
# mat already shells out to whichever of them the Pi has.
#
# mpg123 is last and only half here: it plays an mp3 stream and cannot play AAC or HLS, which
# a good many stations use. The other three can, so a mat with any of them installed should
# use those; find_streamer prefers them for that reason and nothing else.
STREAMERS = {
    # -stats, so that it says how it is getting on: see Ear, which is what listens.
    "ffplay": lambda u, v: ["ffplay", "-nodisp", "-autoexit", "-loglevel", "quiet", "-stats",
                            "-volume", str(v), str(u)],
    "mpv": lambda u, v: ["mpv", "--no-video", "--really-quiet", f"--volume={v}", str(u)],
    "cvlc": lambda u, v: ["cvlc", "--intf", "dummy", "--quiet", "--play-and-exit",
                          f"--gain={v / 100:.2f}", str(u)],
    "mpg123": lambda u, v: ["mpg123", "-q", "-f", str(int(32768 * (v / 100) ** 2)), str(u)],
}


def find_streamer() -> str | None:
    for name in STREAMERS:
        if shutil.which(name):
            return name
    return None


class Call:
    """Plays a file from beginning to end, once. The call to prayer.

    Separate from Recitation on purpose. That one plays a span of a file and can repeat it,
    which is what following words on a screen needs; this plays the lot and stops. Keeping them
    apart means the call cannot be cut short by the prayer machinery, or cut it short.
    """

    #: Where the running call's player is written down, so that a copy of the app which did
    #: not get to stop it can be stopped by the next one. See `left_behind` below.
    NOTE = Path.home() / ".salaah" / "calling.json"

    def __init__(self, player: str | None = None, volume: int = 80, note: Path | None = None):
        self.player = player or find_player()
        self.volume = clamp_volume(volume)
        self._process: subprocess.Popen | None = None
        self._started: float | None = None
        self.note = Path(note) if note is not None else self.NOTE

    @property
    def available(self) -> bool:
        return self.player is not None

    @property
    def playing(self) -> bool:
        return self._process is not None and self._process.poll() is None

    def play(self, audio: Path) -> bool:
        """True if sound is on its way. False for every reason it might not be -- no player, no
        file, turned right down -- because none of those is worth an error on a prayer mat."""
        self.stop()
        if not self.available or not Path(audio).is_file():
            return False
        if self.volume <= MIN_VOLUME:
            return False
        command = PLAYERS[self.player](Path(audio), 0.0, WHOLE, launch_volume(self.volume))
        try:
            self._process = subprocess.Popen(command, stdout=subprocess.DEVNULL,
                                             stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL)
        except OSError:
            self._process = None
            return False
        self._started = time.monotonic()
        self._write_the_note(command)
        return True

    # ------------------------------------------------------------------ the note ------------
    #
    # THE CALL OUTLIVES THE APP THAT STARTED IT. The player is a separate process: stop() is
    # what ends it, and stop() only runs while there is an app alive to run it. An app that
    # goes down in the middle of the azaan -- crash, kill, pulled plug -- leaves mpg123 playing
    # to the end of the file with nothing on the mat able to touch it. Harry: "i press stop and
    # there is another azaan playing i press stop again".
    #
    # So the running player is written down, and the next app to start stops it. The note lives
    # in ~/.salaah because an update replaces the app folder and this has to survive that.
    #
    # PID NUMBERS GET REUSED, so the pid alone is not enough -- killing whatever happens to
    # hold that number later would be far worse than the fault being fixed. The command line is
    # written down with it and checked before anything is signalled: same player, same file.

    def _write_the_note(self, command) -> None:
        try:
            self.note.parent.mkdir(parents=True, exist_ok=True)
            self.note.write_text(json.dumps({"pid": self._process.pid,
                                             "command": [str(part) for part in command]}),
                                 encoding="utf-8")
        except OSError:
            pass            # a mat with a full or read-only disk still gets to call the prayer

    def _tear_up_the_note(self) -> None:
        try:
            self.note.unlink(missing_ok=True)
        except OSError:
            pass

    def position(self) -> float | None:
        """How far into the call we are, in seconds, or None when nothing is sounding.

        A clock started when the player was launched, not a question put to the player -- the
        players this runs on (mpg123 and its like) are told to play a file and say nothing back.
        It is right to within however long the player takes to open the file, which is the same
        way the recitation follows the words on the Qur'an screen.
        """
        if self._started is None or not self.playing:
            return None
        return time.monotonic() - self._started

    def stop(self) -> None:
        if self._process is not None and self._process.poll() is None:
            self._process.terminate()
            try:
                self._process.wait(timeout=0.5)
            except subprocess.TimeoutExpired:
                self._process.kill()
        self._process = None
        self._started = None
        self._tear_up_the_note()

    def left_behind(self) -> str | None:
        """Stop a call this mat was playing when its app went down. Says what it stopped.

        Called once at startup. In the ordinary case it does nothing, because stop() tears the
        note up as it goes.

        It refuses to signal anything it cannot identify. The process has to still be alive AND
        its command line has to be the one that was written down -- same player, same file.
        /proc is how that is read, which is fine on a Raspberry Pi; anywhere without /proc this
        does nothing at all rather than guessing at a pid.
        """
        try:
            said = json.loads(self.note.read_text(encoding="utf-8"))
            pid, command = int(said["pid"]), [str(part) for part in said["command"]]
        except (OSError, ValueError, KeyError, TypeError):
            return None
        self._tear_up_the_note()
        try:
            running = Path(f"/proc/{pid}/cmdline").read_bytes()
        except OSError:
            return None                 # finished on its own, or there is no /proc to ask
        if [p for p in running.decode("utf-8", "replace").split("\0") if p] != command:
            return None                 # the number has been handed on to something else
        try:
            os.kill(pid, signal.SIGTERM)
        except OSError:
            return None
        return command[0]


class Ear(threading.Thread):
    """Listens to what ffplay says about itself, to know when a station can really be HEARD.

    A player that is running is not a station that is sounding. It can be connected to a server
    that has nothing to say, or go on running for ever after the Wi-Fi has gone, and the mat
    showed both as playing. ffplay -stats settles it. Some thirty times a second it writes

            nan    :  0.000 fd=   0 aq=    0KB ...      still connecting: there is no clock yet
           4.89 M-A: -0.000 fd=   0 aq=   16KB ...      sounding, with sound waiting to be played
          11.90 M-A:  0.000 fd=   0 aq=    0KB ...      the clock runs on, but there is no sound

    So a number for a clock means that it has been heard, and aq (the sound that is waiting) at
    nought for a long while means that it has dried up. Even a station that sends no faster than
    it plays keeps aq above nought.

    ON A THREAD, because somebody has to keep reading: a pipe that nobody empties fills up, and
    the player then stops where it stands. It ends by itself when the player does.
    """

    SAID = re.compile(rb"(nan|-?[\d.]+)\s+(?:M-A|A-V|M-V|\s*):.*?aq=\s*(\d+)KB")

    def __init__(self, pipe):
        super().__init__(daemon=True)
        self.pipe = pipe
        self.spoke = False              # it has told us something, so it can be believed
        self.heard = False              # sound has begun
        self.fed = time.monotonic()     # when there was last sound waiting to be played

    def run(self) -> None:
        rest = b""
        try:
            while True:
                more = self.pipe.read1(4096)
                if not more:
                    return
                lines = (rest + more).split(b"\r")
                rest = lines.pop()[-400:]
                for line in lines:
                    self.take(line)
        except (OSError, ValueError):       # the pipe was closed under it: the player has gone
            return
        finally:
            self.pipe.close()

    def take(self, line: bytes) -> None:
        said = self.SAID.search(line)
        if said is None:
            return
        self.spoke = True
        if int(said[2]) > 0:
            self.fed = time.monotonic()
        if not self.heard and said[1] != b"nan" and float(said[1]) > 0:
            self.heard = True
            self.fed = time.monotonic()


class Stream:
    """Plays a live stream, and keeps playing until it is stopped.

    The radio. Its own class rather than a flag on Call, because the two differ in the one
    way that matters to everything around them: a call ends, and a station does not. Call is
    watched for the moment it finishes so the notice can close itself; a station finishing is
    not the end of anything, it is a fault -- the network dropped, or the station went off --
    and the screen says so rather than quietly going back to how it looked before.

    SETTLE is how that is told apart. A player handed a URL it cannot use dies at once; one
    that is playing stays up. So a station still sounding a couple of seconds later is a
    station that answered, and one that is not never did. It is a crude test and it is the
    right one here: the alternative is parsing four players' error output, which differs
    between them and between versions, to learn something the exit tells us for nothing.
    """

    SETTLE = 2.5        # seconds; a stream still going after this answered
    #: Seconds to be heard in. Ten was the first guess and it was wrong: on Harry's mat, 26
    #: December 2026, Nasheeds took 11.2 and then played perfectly well.
    CONNECT = 20.0
    DRY = 12.0          # seconds with no sound left to play: it is running, and it is silent

    def __init__(self, player: str | None = None, volume: int = 80):
        self.player = player or find_streamer()
        self.volume = clamp_volume(volume)
        self._process: subprocess.Popen | None = None
        self._started: float | None = None
        self._ear: Ear | None = None
        self.url = ""
        self._was = ""                    # the station to rejoin when a hold is let go

    @property
    def available(self) -> bool:
        return self.player is not None

    @property
    def playing(self) -> bool:
        return self._process is not None and self._process.poll() is None

    def play(self, url: str) -> bool:
        """True if the player started. Whether the STATION answered is answered() below --
        it cannot be known yet, and a prayer mat should not freeze for two seconds to find
        out."""
        self.stop()
        if not self.available or not str(url).strip():
            return False
        if self.volume <= MIN_VOLUME:
            return False
        tells = self.player == "ffplay"         # the only one of the four that says: see Ear
        try:
            self._process = subprocess.Popen(
                STREAMERS[self.player](str(url).strip(), launch_volume(self.volume)),
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE if tells else subprocess.DEVNULL,
                stdin=subprocess.DEVNULL)
        except OSError:
            self._process = None
            return False
        self._started = time.monotonic()
        if tells and self._process.stderr is not None:
            self._ear = Ear(self._process.stderr)
            self._ear.start()
        self.url = str(url).strip()
        return True

    @property
    def held(self) -> bool:
        """Stopped by the ring, with a station to go back to."""
        return bool(self._was) and not self.playing

    def hold(self) -> bool:
        """Stop the station, remembering which one it was.

        NOT SUSPENDED, WHICH IS WHAT THE RECITATION DOES, and the difference is the point.
        A live stream cannot be paused: freeze the player and it either falls behind the
        broadcast by however long you waited or wakes to a buffer of silence. So the station
        is stopped properly and rejoined LIVE when the button is pressed again.

        Harry was told this before it was built and agreed -- "radio will stop and resume,
        expected, thats fine" -- which is why it is written here rather than hidden behind a
        word that promises more than it does.
        """
        if not self.playing:
            return False
        station = self.url
        self.stop()
        self._was = station
        return bool(station)

    def carry_on(self) -> bool:
        """Rejoin the station that was stopped. Live, not where it left off."""
        if not self._was:
            return False
        station, self._was = self._was, ""
        return self.play(station)

    @property
    def sounding(self) -> bool:
        """Whether the station can be HEARD, as far as anybody can tell.

        A player that cannot say is taken at its word as it always was: running is sounding. So
        is an ffplay that has said nothing at all by the time it should have, which would be one
        too old to know how.
        """
        if not self.playing:
            return False
        if self._ear is None:
            return True
        if self._ear.spoke:
            return self._ear.heard
        return not self.settling()

    @property
    def proved(self) -> bool:
        """Whether it has REALLY been heard, rather than taken at its word: what tells a station
        that dropped, and is worth rejoining, from one that was never there."""
        if self._ear is not None and self._ear.spoke:
            return self._ear.heard
        return self.playing and not self.settling()

    @property
    def lost(self) -> bool:
        """Running, and never going to be heard: it did not answer in time, or it has dried up.
        Only ever said on the player's own word."""
        ear, now = self._ear, time.monotonic()
        if not self.playing or ear is None or not ear.spoke:
            return False
        if not ear.heard:
            return now - self._started > self.CONNECT
        return now - ear.fed > self.DRY

    def settling(self) -> bool:
        """Still within the moment where "not playing" might just mean "not started yet"."""
        return (self._started is not None
                and time.monotonic() - self._started < self.SETTLE)

    def answered(self) -> bool | None:
        """True once a station has been sounding long enough to count, False once the player
        has given up, and None while it is too early to say."""
        if self._started is None:
            return None
        if self.playing:
            return True if not self.settling() else None
        return False

    def stop(self) -> None:
        if self._process is not None and self._process.poll() is None:
            self._process.terminate()
            try:
                self._process.wait(timeout=0.5)
            except subprocess.TimeoutExpired:
                self._process.kill()
        self._process = None
        self._started = None
        self._ear = None                  # its thread ends with the player
        self.url = ""
        # A deliberate stop is not a hold: there is nothing to rejoin afterwards. hold()
        # calls this and then puts the station back, which is the only way _was is ever set.
        self._was = ""
