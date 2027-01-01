#!/usr/bin/env python3
"""Can the mat's main screen be switched off by taking its picture away, and does it come back?

Run it on the mat over SSH, from the laptop, so that a dark screen cannot lock you out.

    python3 screen_test.py look            what is there. Changes nothing
    python3 screen_test.py watts           what the mat is drawing now, over half a minute. Changes nothing
    sudo python3 screen_test.py prepare    one setting, so that the Pi does not lose a screen that is asleep. Then restart
    python3 screen_test.py try             screen off for a minute, then on again, with the watts
    python3 screen_test.py try 10          the same, for ten minutes
    sudo python3 screen_test.py undo       takes that setting away again. Then restart

It never touches the app, and the 7 inch screen is left alone. What it finds is kept in screen-test.txt.
"""
import glob, os, re, shutil, signal, subprocess, sys, time
from pathlib import Path

ROOT = Path(os.environ.get("SCREEN_TEST_ROOT", "/"))            # somewhere else only when it is being tested
TICK = float(os.environ.get("SCREEN_TEST_TICK", "1"))           # seconds in a second: likewise
BOOT = ROOT / "boot/firmware/cmdline.txt"
KEPT = ROOT / "boot/firmware/cmdline.before-screen-test.txt"
WORD = "vc4.force_hotplug="
NOTES = Path.home() / "screen-test.txt"


def say(text=""):
    print(text, flush=True)
    if os.geteuid() or ROOT != Path("/"):
        try:
            with open(NOTES, "a", encoding="utf-8") as f: f.write(time.strftime("%H:%M:%S  ") + text + "\n")
        except OSError: pass


def wait(seconds): time.sleep(seconds * TICK)


def run(*argv, seconds=12):
    """(worked, what it said)"""
    try: done = subprocess.run(argv, capture_output=True, text=True, timeout=seconds, env=ENV)
    except FileNotFoundError: return False, f"{argv[0]} is not installed"
    except (OSError, subprocess.SubprocessError) as problem: return False, str(problem)
    return done.returncode == 0, (done.stdout + done.stderr).strip()


def desktop():
    """An SSH window does not know where the desktop is, so it is looked for."""
    env = dict(os.environ); home = env.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}"; env["XDG_RUNTIME_DIR"] = home
    if "WAYLAND_DISPLAY" not in env:
        found = sorted(p for p in glob.glob(home + "/wayland-*") if not p.endswith(".lock"))
        if found: env["WAYLAND_DISPLAY"] = os.path.basename(found[0])
    return env


ENV = desktop()


# ---- the screens ----

def connectors():
    """{name: (status, biggest mode)}, from the kernel."""
    out = {}
    for folder in sorted((ROOT / "sys/class/drm").glob("card*-HDMI-A-*")):
        try: modes = (folder / "modes").read_text().split(); out[folder.name.split("-", 1)[1]] = ((folder / "status").read_text().strip(), modes[0] if modes else "")
        except OSError: pass
    return out


def main_screen():
    """The 14 inch one: the one that is 1920 across."""
    for name, (_, mode) in connectors().items():
        if mode.startswith("1920x"): return name
    return None


def power_list():
    good, said = run("wlopm")
    return {l.split()[0]: l.split()[1] for l in said.splitlines() if len(l.split()) >= 2 and l.split()[1] in ("on", "off")} if good else None


def enabled(name):
    good, said = run("wlr-randr")
    block = re.search(rf"^{re.escape(name)}\b.*?(?=^\S|\Z)", said, re.M | re.S) if good else None
    return bool(block and re.search(r"Enabled:\s*yes", block.group()))


def remembered(name):
    """Whether this start of the Pi was told not to lose that screen."""
    try: found = re.search(r"vc4\.force_hotplug=(\w+)", (ROOT / "proc/cmdline").read_text())
    except OSError: return False
    return bool(found and int(found.group(1), 0) >> (int(name[-1]) - 1) & 1)


def switch_on(name):
    """Every way there is, gentlest first. True once the desktop has it, switched on."""
    for argv in (("wlopm", "--on", name), ("wlr-randr", "--output", name, "--on"), ("wlopm", "--on", name)):
        run(*argv); wait(3)
        if (power_list() or {}).get(name) == "on" and enabled(name): return True
    return False


# ---- the battery board, only read and never written to ----

def app_board():
    """The app's own reader, which keeps quiet while the button is down."""
    for found in sorted(Path.home().glob("*/salaah/battery.py")) + sorted(Path.home().glob("*/*/salaah/battery.py")):
        sys.path.insert(0, str(found.parent.parent))
        try:
            from salaah import battery
            board = battery.Board()
            if board.look(): return board
        except Exception: pass
        sys.path.pop(0)
    return None


BOARD = None


def reading():
    """(watts leaving the cells, whether the charger is in), or None"""
    global BOARD
    if "SCREEN_TEST_WATTS" in os.environ:       # when it is being tested
        v = float(Path(os.environ["SCREEN_TEST_WATTS"]).read_text()); return v, False
    BOARD = BOARD or app_board()
    r = BOARD.look() if BOARD else None
    return None if r is None else (-r.volts * r.current / 1e6, r.plugged)


def average(seconds, label):
    got, plugged = [], False
    for _ in range(max(1, int(seconds // 5))):
        r = reading()
        if r: got.append(r[0]); plugged = plugged or r[1]
        wait(5)
    if not got: say(f"  {label}: the battery board could not be read"); return None
    w = sum(got) / len(got); say(f"  {label}: {w:.1f} W" + ("   (THE CHARGER IS IN, so this number is no use)" if plugged else "")); return None if plugged else w


# ---- what can be asked for ----

def look():
    name = main_screen(); say("LOOK")
    for n, (status, mode) in connectors().items(): say(f"  {n}: {status}, {mode or 'no picture sizes'}" + ("   <- the main screen" if n == name else ""))
    if name is None: say("  No screen 1920 across was found."); return 1
    p = power_list(); say("  wlopm: " + ("not working. Install it with: sudo apt install -y wlopm" if p is None else ", ".join(f"{a} {b}" for a, b in p.items())))
    say(f"  the Pi is told not to lose the main screen: {'yes' if remembered(name) else 'not yet (prepare does this)'}")
    good, said = run("ddcutil", "detect", "--brief", seconds=30); say("  brightness down the cable: " + ("yes" if re.search(r"^Display\s+\d", said, re.M) else "no"))
    average(5, "drawing now"); return 0


def watts(): say("WATTS"); average(30, "over half a minute"); return 0


def prepare():
    name = main_screen()
    if name is None: say("No screen 1920 across was found, so nothing was changed."); return 1
    if not BOOT.is_file(): say(f"{BOOT} is not there, so nothing was changed."); return 1
    old = BOOT.read_text(); words = old.split()
    if any(w.startswith(WORD) for w in words): say("It is there already. Nothing was changed."); return 0
    new = " ".join(words + [f"{WORD}{1 << (int(name[-1]) - 1)}"]) + "\n"
    if "root=" not in new: say("That file does not look right, so nothing was changed."); return 1
    if not KEPT.exists(): shutil.copyfile(BOOT, KEPT)
    put(new); say(f"Done: the Pi will not lose {name}. Restart with: sudo reboot"); return 0


def undo():
    words = BOOT.read_text().split(); left = [w for w in words if not w.startswith(WORD)]
    if left == words: say("It was not there. Nothing was changed."); return 0
    put(" ".join(left) + "\n"); say("Taken away again. Restart with: sudo reboot"); return 0


def put(text):
    new = BOOT.with_suffix(".new"); new.write_text(text)
    with open(new) as f: os.fsync(f.fileno())
    os.replace(new, BOOT); os.sync()


def answer(question):
    try: return input(f"  {question} (y/n) ").strip().lower().startswith("y")
    except EOFError: return False


def attempt(minutes=1.):
    name = main_screen(); say(f"TRY, {minutes:g} minute{'' if minutes == 1 else 's'}")
    if name is None: say("  No screen 1920 across was found. Nothing was switched off."); return 1
    p = power_list()
    if not p or name not in p: say(f"  wlopm has no power over {name}, so it was NOT switched off."); return 1
    if not remembered(name): say("  The Pi has not been told to keep this screen yet, so it was NOT switched off.\n  Run: sudo python3 screen_test.py prepare   and restart."); return 1
    say("  Touch the main screen now, so that the mat is awake. Do not press the button until this is over."); wait(5)
    before = average(20, "screen on")
    seconds = minutes * 60
    # If this window is closed or the Wi-Fi goes, this brings the screen back by itself.
    guard = subprocess.Popen(["sh", "-c", f"sleep {(seconds + 90) * TICK}; wlopm --on {name}; sleep {3 * TICK}; wlr-randr --output {name} --on"], env=ENV, start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    def leave(*_): raise KeyboardInterrupt
    signal.signal(signal.SIGHUP, leave); signal.signal(signal.SIGTERM, leave)
    during, back = None, False
    try:
        good, said = run("wlopm", "--off", name); say("  Signal taken away. Watch the screen: does it go properly dark?" if good else f"  It would not switch off: {said}")
        if good: settle = min(25, seconds / 2); wait(settle); during = average(seconds - settle, "signal away")
    except KeyboardInterrupt: pass
    finally:
        back = switch_on(name)
        if back:
            try: os.killpg(guard.pid, signal.SIGTERM)
            except OSError: pass
    say("  The Pi says the screen is back on." if back else "  THE PI COULD NOT BRING THE SCREEN BACK. Restart the mat with: sudo reboot")
    if before and during: say(f"  Saved: {before - during:.1f} W")
    if back:
        wait(6); say(f"  went properly dark: {'yes' if answer('While it was off, did the main screen go properly dark, with no light behind it?') else 'NO'}")
        say(f"  picture back: {'yes' if answer('Is the picture back on the main screen?') else 'NO'}"); say(f"  touch works, in the right place: {'yes' if answer('Does touch work on it, in the right place?') else 'NO'}")
    say(f"  Kept in {NOTES}"); return 0 if back else 1


if __name__ == "__main__":
    what = sys.argv[1] if len(sys.argv) > 1 else ""
    if what in ("prepare", "undo") and os.geteuid(): sys.exit(f"Put sudo in front: sudo python3 screen_test.py {what}")
    if what in ("look", "watts", "try") and not os.geteuid() and ROOT == Path("/"): sys.exit("Without sudo for this one.")
    try: length = min(60., max(.5, float(sys.argv[2]))) if len(sys.argv) > 2 else 1.
    except ValueError: sys.exit(__doc__)
    does = {"look": look, "watts": watts, "prepare": prepare, "undo": undo, "try": lambda: attempt(length)}.get(what)
    sys.exit(does() if does else __doc__)
