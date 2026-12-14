#!/usr/bin/env python3
"""Writes assets/content/topics/wudu.json from tools/wudu_text.py (2.95)."""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import wudu_text as T  # noqa: E402

OUT = HERE.parent / "assets" / "content" / "topics"


def main() -> int:
    banner = json.loads((OUT / "banner-titles.json").read_text(encoding="utf-8"))["wudu"]
    title = dict(banner)
    title["ar"] = "الوضوء"
    note = json.loads((OUT / "fasting.json").read_text(encoding="utf-8"))["note"]
    items = [{"head": T.HEADS[k], "body": T.BODIES[k]} for k in T.ORDER]
    data = {"topic": "wudu", "school": "hanafi", "per_page": 1, "title": title, "note": note,
            "items": items, "schema": 1}
    (OUT / "wudu.json").write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print("wudu", len(items), "pages")
    return 0


if __name__ == "__main__":
    sys.exit(main())
