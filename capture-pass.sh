#!/bin/bash
# capture-pass.sh <label>
#
# One pass of the mat capture. Run it over SSH on the mat, once per state, and it writes
# everything the hardware workstream has asked for across four replies into one folder.
#
#   bash capture-pass.sh asleep      # bound mat, cold-booted, ring NOT yet pressed
#   bash capture-pass.sh awake       # after pressing a ring button once
#   bash capture-pass.sh reconnect   # after switching the ring off and on again
#
# Three passes give the two connections and both node layouts they asked for. Nothing here
# changes anything on the mat -- it only reads and writes into ~/salaah-capture/.
#
# Every command is allowed to fail. A missing tool is recorded as missing rather than
# stopping the pass, because a half-capture that says which half is missing is worth more
# than a script that dies on step three.

set -u
LABEL="${1:-unlabelled}"
OUT="$HOME/salaah-capture/$LABEL"
mkdir -p "$OUT"

say() { printf '\n=== %s\n' "$1"; }

grab() {                      # grab <file> <command...>
  local file="$1"; shift
  {
    printf '$ %s\n\n' "$*"
    "$@" 2>&1 || printf '\n[exit %d -- recorded, not fatal]\n' "$?"
  } > "$OUT/$file"
  printf '  %-28s %s\n' "$file" "$(wc -l < "$OUT/$file") lines"
}

say "pass '$LABEL' into $OUT"
date -Is > "$OUT/when.txt"

# --- what the kernel thinks is plugged in -----------------------------------------------
grab proc-input-devices.txt   cat /proc/bus/input/devices
grab libinput-devices.txt     sudo libinput list-devices
grab input-nodes.txt          ls -l /dev/input/

# --- udev properties, one file, every event node ----------------------------------------
{
  for node in /dev/input/event*; do
    printf '\n----- %s -----\n' "$node"
    udevadm info --query=property --name="$node" 2>&1
  done
} > "$OUT/udev-properties.txt"
printf '  %-28s %s lines\n' udev-properties.txt "$(wc -l < "$OUT/udev-properties.txt")"

# --- what the app itself sees, through the same library it uses -------------------------
# Name, uniq, phys and capabilities for every node: this is the shape that caught us out at
# 2.66, when EV_ABS came back as (code, AbsInfo) tuples and an `in` test compared ints.
python3 - > "$OUT/evdev-view.txt" 2>&1 <<'PY'
try:
    import evdev
except Exception as e:
    print("evdev not importable here:", e); raise SystemExit(0)
for path in evdev.list_devices():
    try:
        d = evdev.InputDevice(path)
    except Exception as e:
        print(f"{path}: cannot open: {e}"); continue
    print(f"----- {path}")
    print(f"  name   {d.name!r}")
    print(f"  uniq   {getattr(d, 'uniq', None)!r}")
    print(f"  phys   {getattr(d, 'phys', None)!r}")
    print(f"  info   {d.info}")
    caps = d.capabilities(absinfo=True)
    for ev, items in caps.items():
        print(f"  EV {ev}: {items}")
    d.close()
PY
printf '  %-28s %s lines\n' evdev-view.txt "$(wc -l < "$OUT/evdev-view.txt")"

# --- audio graph ------------------------------------------------------------------------
grab wpctl-status.txt         wpctl status
grab default-sink.txt         wpctl inspect @DEFAULT_AUDIO_SINK@
grab pactl-sinks.txt          pactl list short sinks

# --- bluetooth --------------------------------------------------------------------------
grab bt-devices.txt           bluetoothctl devices
grab bt-paired.txt            bluetoothctl devices Paired
grab bt-controller.txt        bluetoothctl show

# --- the app's own settings, with nothing secret in it ----------------------------------
# settings.json holds no Wi-Fi password by design -- those go to NetworkManager and nowhere
# else -- so this is safe to send. Checked rather than assumed:
if [ -f "$HOME/.salaah/settings.json" ]; then
  python3 - "$HOME/.salaah/settings.json" > "$OUT/settings.json" 2>&1 <<'PY'
import json, sys
d = json.load(open(sys.argv[1], encoding="utf-8"))
bad = [k for k in d if any(w in k.lower() for w in ("pass", "psk", "secret", "key", "token"))]
if bad:
    print("REFUSED: this settings file has fields that look like secrets:", bad)
else:
    json.dump(d, sys.stdout, indent=2, ensure_ascii=False)
PY
  printf '  %-28s written\n' settings.json
fi

say "pass '$LABEL' done"
echo "When all three passes are done:"
echo "    tar czf ~/salaah-capture.tgz -C ~ salaah-capture"
echo "and send ~/salaah-capture.tgz"
