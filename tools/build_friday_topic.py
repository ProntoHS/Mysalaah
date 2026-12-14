#!/usr/bin/env python3
"""Writes assets/content/topics/friday.json from tools/friday_text.py (2.94)."""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import friday_text as T  # noqa: E402

OUT = HERE.parent / "assets" / "content" / "topics"


def main() -> int:
    data = {"topic": "friday", "school": "hanafi", "per_page": 1, "title": T.TITLE, "note": T.NOTE,
            "items": T.FRIDAY, "schema": 1}
    (OUT / "friday.json").write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print("friday", len(T.FRIDAY), "pages")
    return 0


if __name__ == "__main__":
    sys.exit(main())
