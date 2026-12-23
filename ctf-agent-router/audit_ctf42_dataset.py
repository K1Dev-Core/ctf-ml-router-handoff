"""Audit record counts, uniqueness, category balance, and answer-like prompt text."""

from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).parent
DATA = ROOT / "data"
FLAG_LIKE = re.compile(r"(?i)(?:flag|ctf|picoctf)\s*\{[^\s}]{3,}\}")
EXPECTED = ("crypto", "forensics", "misc", "pwn", "rev", "web")


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def main() -> None:
    catalog = read_jsonl(DATA / "ctf42_catalog_full.jsonl")
    sample = read_jsonl(DATA / "ctf42_challenge_sample.jsonl")
    labels = read_jsonl(DATA / "ctf42_tool_labels.jsonl")
    counts = Counter(row.get("category_label") for row in sample)
    duplicate_ids = len(sample) - len({row.get("source_id") for row in sample})
    duplicate_prompts = len(sample) - len({row.get("pre_solve_text", "").strip() for row in sample})
    answer_like = [(row.get("source_id"), row.get("source_url")) for row in sample
                   if FLAG_LIKE.search(row.get("pre_solve_text", ""))]
    label_ids = {row.get("source_id") for row in labels}
    unmatched = sum(row.get("source_id") not in label_ids for row in sample)
    print(json.dumps({
        "catalog_records": len(catalog),
        "catalog_unique_ids": len({row.get("source_id") for row in catalog}),
        "prompt_records": len(sample),
        "prompt_unique_ids": len(sample) - duplicate_ids,
        "category_counts": {category: counts[category] for category in EXPECTED},
        "blank_prompts": sum(not row.get("pre_solve_text", "").strip() for row in sample),
        "duplicate_prompt_texts": duplicate_prompts,
        "flag_like_prompt_matches": answer_like,
        "records_without_weak_label_row": unmatched,
        "writeup_body_stored_count": sum(bool(row.get("writeup_body_stored")) for row in sample),
        "flag_format_stored_count": sum(bool(row.get("flag_format_stored")) for row in sample),
    }, indent=2, ensure_ascii=False))
    if duplicate_ids or answer_like or any(row.get("writeup_body_stored") or row.get("flag_format_stored") for row in sample):
        raise SystemExit("Leakage/duplication audit failed; inspect matches before training")


if __name__ == "__main__":
    main()
