#!/usr/bin/env python3
"""Writes assets/content/topics/angels.json from tools/angels_text.py (3.23)."""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import angels_text as T  # noqa: E402

OUT = HERE.parent / "assets" / "content" / "topics"


def main() -> int:
    data = {"topic": "angels", "school": "hanafi", "per_page": 1, "title": T.TITLE, "note": T.NOTE,
            "items": T.ANGELS, "schema": 1}
    (OUT / "angels.json").write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print("angels", len(T.ANGELS), "pages")
    return 0


if __name__ == "__main__":
    sys.exit(main())
