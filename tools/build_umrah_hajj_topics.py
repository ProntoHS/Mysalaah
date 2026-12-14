#!/usr/bin/env python3
"""Writes assets/content/topics/umrah.json and hajj.json from tools/umrah_hajj_text.py (2.92)."""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import umrah_hajj_text as T  # noqa: E402

OUT = HERE.parent / "assets" / "content" / "topics"


def main() -> int:
    for name, title, items in (("umrah", T.UMRAH_TITLE, T.UMRAH), ("hajj", T.HAJJ_TITLE, T.HAJJ)):
        data = {"topic": name, "school": "hanafi", "per_page": 1, "title": title, "note": T.NOTE,
                "items": items, "schema": 1}
        (OUT / f"{name}.json").write_text(
            json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(name, len(items), "pages")
    return 0


if __name__ == "__main__":
    sys.exit(main())
