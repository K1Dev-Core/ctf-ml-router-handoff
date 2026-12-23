"""Redact answer-like text and remove unusable/duplicate pre-solve prompts.

Rewrites the prompt JSONL in place; intentionally does not preserve an unsanitized
copy of challenge text.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path

PATH = Path(__file__).parent / "data" / "ctf42_challenge_sample.jsonl"
FLAG_LIKE = re.compile(r"(?i)(?:flag|ctf|picoctf)\s*\{[^\s}]{3,}\}")
SPACE = re.compile(r"\s+")


def main() -> None:
    rows = [json.loads(line) for line in PATH.read_text(encoding="utf-8").splitlines() if line.strip()]
    redactions = 0
    blank = 0
    seen: set[str] = set()
    cleaned = []
    for row in rows:
        text = row.get("pre_solve_text", "")
        text, n = FLAG_LIKE.subn("[FLAG_OR_FORMAT_REDACTED]", text)
        redactions += n
        row["pre_solve_text"] = text
        row["answer_like_spans_redacted"] = n
        key = SPACE.sub(" ", text).strip().casefold()
        if not key:
            blank += 1
            continue
        if key in seen:
            continue
        seen.add(key)
        cleaned.append(row)
    PATH.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in cleaned), encoding="utf-8")
    print(json.dumps({
        "input_rows": len(rows), "output_rows": len(cleaned),
        "redacted_answer_like_spans": redactions, "blank_rows_dropped": blank,
        "duplicate_prompt_rows_dropped": len(rows) - blank - len(cleaned),
        "category_counts": dict(Counter(row["category_label"] for row in cleaned)),
        "unsanitized_backup_created": False,
    }, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
