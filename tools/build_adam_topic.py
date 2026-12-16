#!/usr/bin/env python3
"""Writes assets/content/topics/adam.json from tools/adam_text.py (3.03)."""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import adam_text as T  # noqa: E402

OUT = HERE.parent / "assets" / "content" / "topics"


def main() -> int:
    data = {"topic": "adam", "school": "hanafi", "per_page": 1, "title": T.TITLE, "note": T.NOTE,
            "items": T.ADAM, "schema": 1}
    (OUT / "adam.json").write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print("adam", len(T.ADAM), "pages")
    return 0


if __name__ == "__main__":
    sys.exit(main())
