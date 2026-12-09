#!/usr/bin/env python3
"""Put Unix line endings back on any file git has converted, and ONLY those.

    python tools\\..\\fix_line_endings.py            # say what is wrong
    python tools\\..\\fix_line_endings.py --fix      # put it right

WHY THIS EXISTS. `core.autocrlf=true` rewrites text files with Windows line endings on every
checkout. Git itself then reports the file as unmodified, because it compares the normalised
form -- so `git status` is clean while the bytes on disk are not the bytes the release is
meant to carry. tools/sign_release.py hashes what is on disk, which is the right thing to do,
and refuses. That refusal is how this was found.

THE GUARD THAT MAKES THIS SAFE. A file is only rewritten when converting CRLF to LF produces
EXACTLY the hash the manifest asks for. If it does not, the file is genuinely different --
someone edited it, or it is damaged -- and this script will not touch it, because quietly
"fixing" a file whose contents have really changed is how 1.91 shipped 86 hadith instead of
109. Anything it will not fix, it names.

It reads the manifest; it never writes one.
"""
import hashlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if not (ROOT / "salaah").is_dir():                 # run from anywhere inside the checkout
    ROOT = Path.cwd()


def manifest_for(root: Path) -> Path:
    found = sorted((root / "tools").glob("release-manifest-*.txt"))
    if not found:
        sys.exit("no release manifest in tools/ -- run this from the checkout")
    return found[-1]


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def main() -> int:
    fix = "--fix" in sys.argv
    manifest = manifest_for(ROOT)
    print(f"against {manifest.name}\n")

    wanted = {}
    for line in manifest.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        digest, _, name = line.partition("  ")
        if digest and name:
            wanted[name.strip()] = digest.strip()

    missing, crlf, really_different, ok = [], [], [], 0
    for name, digest in sorted(wanted.items()):
        path = ROOT / name
        if not path.is_file():
            missing.append(name)
            continue
        raw = path.read_bytes()
        if sha(raw) == digest:
            ok += 1
            continue
        mended = raw.replace(b"\r\n", b"\n")
        if mended != raw and sha(mended) == digest:
            crlf.append((name, path, mended, len(raw) - len(mended)))
        else:
            really_different.append(name)

    print(f"{ok} files already correct")

    if crlf:
        print(f"\n{len(crlf)} file(s) carry Windows line endings and nothing else:")
        for name, _, _, grew in crlf:
            print(f"    {name}   ({grew} bytes of extra carriage returns)")
        if fix:
            for name, path, mended, _ in crlf:
                path.write_bytes(mended)
            print(f"\n  put back to Unix endings: {len(crlf)} file(s)")
        else:
            print("\n  run again with --fix to put these back")

    if really_different:
        print(f"\n{len(really_different)} file(s) are GENUINELY different and were NOT touched:")
        for name in really_different:
            print(f"    {name}")
        print("\n  Line endings do not explain these. Do not paper over them -- find out why.")

    if missing:
        print(f"\n{len(missing)} file(s) the manifest expects are not here:")
        for name in missing:
            print(f"    {name}")

    return 1 if (really_different or missing) else 0


if __name__ == "__main__":
    raise SystemExit(main())
