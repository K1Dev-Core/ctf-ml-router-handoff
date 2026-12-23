"""Fetch balanced challenge prompts from ctf42; never retain writeup bodies."""

from __future__ import annotations

import json
import random
import time
import urllib.request
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).parent
CATALOG = ROOT / "data" / "ctf42_catalog_full.jsonl"
FALLBACK_CATALOG = ROOT / "data" / "ctf42_catalog_2k.jsonl"
CLASSES = ["crypto", "forensics", "misc", "pwn", "rev", "web"]
PER_CLASS = 200
INTERVAL = 1.5  # below the published 45 requests/minute anonymous rate
UA = "ctf-agent-router/0.1 (metadata-only CTF research)"


def fetch(url: str) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as response:
        return json.loads(response.read().decode("utf-8"))


def main() -> None:
    catalog_path = CATALOG if CATALOG.exists() else FALLBACK_CATALOG
    catalog = [json.loads(line) for line in catalog_path.read_text(encoding="utf-8").splitlines() if line]
    out = ROOT / "data" / "ctf42_challenge_sample.jsonl"
    existing = ([json.loads(line) for line in out.read_text(encoding="utf-8").splitlines() if line]
                if out.exists() else [])
    existing_ids = {row["source_id"] for row in existing}
    existing_counts = {category: sum(row["category_label"] == category for row in existing)
                       for category in CLASSES}
    rng = random.Random(42)
    groups: dict[str, list[dict]] = defaultdict(list)
    for row in catalog:
        if row["category_label"] in CLASSES and row["has_handout"]:
            groups[row["category_label"]].append(row)
    for rows in groups.values():
        rng.shuffle(rows)

    selected = []
    for category in CLASSES:
        event_counts: dict[str, int] = defaultdict(int)
        for row in groups[category]:
            if row["source_id"] in existing_ids:
                continue
            event = f"{row['event_slug']}:{row['year']}"
            if event_counts[event] >= 4:
                continue
            selected.append(row)
            event_counts[event] += 1
            selected_category_count = sum(1 for item in selected if item["category_label"] == category)
            if selected_category_count + existing_counts[category] >= PER_CLASS:
                break
    expected_additions = sum(max(0, PER_CLASS - existing_counts[c]) for c in CLASSES)
    if len(selected) != expected_additions:
        raise RuntimeError(f"Only selected {len(selected)} new records; need {expected_additions}")

    result = []
    last = 0.0
    for index, row in enumerate(selected, 1):
        delay = INTERVAL - (time.monotonic() - last)
        if delay > 0:
            time.sleep(delay)
        last = time.monotonic()
        detail = fetch(f"https://ctf42.online/api/challenges/{row['source_id']}/")
        ctf = detail.get("ctf") or {}
        edition = detail.get("edition") or {}
        # Whitelist only pre-solve input and labels. Deliberately discard names,
        # flag formats, solutions, writeups and all writeup-related fields.
        result.append({
            "source": "ctf42",
            "source_id": detail.get("id"),
            "source_url": detail.get("url"),
            "event_group": f"ctf42:{ctf.get('slug')}:{edition.get('year')}:{edition.get('slug')}",
            "year": edition.get("year"),
            "category_label": detail.get("category"),
            "difficulty_label": detail.get("difficulty"),
            "technique_labels": detail.get("techniques") or [],
            "pre_solve_text": detail.get("description") or "",
            "files_present": bool(detail.get("files")),
            "source_files_url": detail.get("files_url"),
            "license_status": "metadata/API record; source challenge license not audited",
            "writeup_body_stored": False,
            "flag_format_stored": False,
        })
        if index % 20 == 0 or index == len(selected):
            print(f"Fetched {index}/{len(selected)} challenge detail records")

    combined = existing + result
    out.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in combined), encoding="utf-8")
    print(f"Saved {len(combined)} total pre-solve prompt + category/technique records to {out}")


if __name__ == "__main__":
    main()
