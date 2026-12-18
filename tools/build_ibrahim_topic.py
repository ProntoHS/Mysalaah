#!/usr/bin/env python3
"""Writes assets/content/topics/ibrahim.json from tools/ibrahim_text.py (3.06)."""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import ibrahim_text as T  # noqa: E402

OUT = HERE.parent / "assets" / "content" / "topics"


def main() -> int:
    data = {"topic": "ibrahim", "school": "hanafi", "per_page": 1, "title": T.TITLE, "note": T.NOTE,
            "items": T.IBRAHIM, "schema": 1}
    (OUT / "ibrahim.json").write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print("ibrahim", len(T.IBRAHIM), "pages")
    return 0


if __name__ == "__main__":
    sys.exit(main())
