"""Fetch a small balanced test set from unseen ctf42 event-year groups.

This dataset is evaluation-only and is never read by the training scripts.
The API requests only challenge details; writeups, flags and files are discarded.
"""

from __future__ import annotations

import csv
import json
import random
import re
import time
import urllib.error
import urllib.request
from urllib.parse import urlparse
from collections import defaultdict
from pathlib import Path

from label_ctf42_techniques import label

ROOT = Path(__file__).parent
DATA = ROOT / "data"
CLASSES = ("crypto", "forensics", "misc", "pwn", "rev", "web")
PER_CLASS = 3
INTERVAL = 1.5
UA = "ctf-agent-router/0.3 (held-out CTF evaluation; metadata-only)"
FLAG_LIKE = re.compile(r"(?i)(?:flag|ctf|picoctf)\s*\{[^\s}]{3,}\}")
SPACE = re.compile(r"\s+")


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")


def fetch(url: str) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as response:
        return json.loads(response.read().decode("utf-8"))


def save_csv(rows: list[dict]) -> None:
    path = DATA / "unseen_challenge_test.csv"
    fields = ["description", "gold_category", "gold_weak_tool_families", "source_id",
              "event_group", "year", "source_url", "heldout_group", "training_overlap",
              "technique_label_count", "answer_like_spans_redacted",
              "writeup_body_stored", "flag_format_stored"]
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({**row, "gold_weak_tool_families": json.dumps(row["gold_weak_tool_families"], ensure_ascii=False)})


def main() -> None:
    train = read_jsonl(DATA / "ctf42_challenge_sample.jsonl")
    catalog = read_jsonl(DATA / "ctf42_catalog_full.jsonl")
    train_ids = {row["source_id"] for row in train}
    train_groups = {row["event_group"] for row in train}
    candidates: dict[str, dict[str, list[dict]]] = defaultdict(lambda: defaultdict(list))
    for row in catalog:
        if (row.get("source_id") in train_ids or not row.get("has_handout")
                or row.get("category_label") not in CLASSES or row.get("year") not in (2025, 2026)):
            continue
        parts = urlparse(row.get("source_url") or "").path.strip("/").split("/")
        if len(parts) < 4:
            continue
        edition_slug = parts[2]
        group = f"ctf42:{row.get('event_slug')}:{row.get('year')}:{edition_slug}"
        if group not in train_groups:
            candidates[row["category_label"]][group].append(row)

    rng = random.Random(20261217)
    out = DATA / "unseen_challenge_test.jsonl"
    existing = read_jsonl(out) if out.exists() else []
    existing = [row for row in existing if row["source_id"] not in train_ids
                and row["event_group"] not in train_groups]
    existing_ids = {row["source_id"] for row in existing}
    existing_groups = {row["event_group"] for row in existing}
    selected = []
    for category in CLASSES:
        already = sum(row["gold_category"] == category for row in existing)
        groups = [group for group in candidates[category] if group not in existing_groups]
        rng.shuffle(groups)
        needed = max(0, PER_CLASS - already)
        for group in groups[:needed]:
            choices = [r for r in candidates[category][group] if r["source_id"] not in existing_ids]
            if choices:
                selected.append((category, group, rng.choice(choices)))
        if sum(row["gold_category"] == category for row in existing) + sum(x[0] == category for x in selected) < PER_CLASS:
            raise RuntimeError(f"Not enough unseen groups for {category}")

    rows = existing[:]
    last_request = 0.0
    requests = 0
    for category, group, record in selected:
        if record["source_id"] in existing_ids:
            continue
        delay = INTERVAL - (time.monotonic() - last_request)
        if delay > 0:
            time.sleep(delay)
        last_request = time.monotonic()
        try:
            detail = fetch(f"https://ctf42.online/api/challenges/{record['source_id']}/")
        except urllib.error.HTTPError as exc:
            if exc.code == 429:
                print("API returned 429; keeping the partial held-out set")
                break
            raise
        requests += 1
        description, redactions = FLAG_LIKE.subn("[FLAG_OR_FORMAT_REDACTED]", detail.get("description") or "")
        text_key = SPACE.sub(" ", description).strip().casefold()
        if not text_key:
            continue
        actual_category = detail.get("category") or category
        ctf, edition = detail.get("ctf") or {}, detail.get("edition") or {}
        actual_group = f"ctf42:{ctf.get('slug')}:{edition.get('year')}:{edition.get('slug')}"
        families, _ = label(detail.get("techniques") or [])
        rows.append({
            "source_id": detail.get("id"), "source_url": detail.get("url"),
            "event_group": actual_group, "year": edition.get("year"),
            "description": description, "gold_category": actual_category,
            "gold_weak_tool_families": families,
            "technique_label_count": len(detail.get("techniques") or []),
            "answer_like_spans_redacted": redactions,
            "heldout_group": actual_group not in train_groups,
            "training_overlap": detail.get("id") in train_ids,
            "writeup_body_stored": False, "flag_format_stored": False,
        })
        if requests % 6 == 0:
            write_jsonl(out, rows)
            save_csv(rows)
    write_jsonl(out, rows)
    save_csv(rows)
    final_categories = {c: sum(r["gold_category"] == c for r in rows) for c in CLASSES}
    if any(r["training_overlap"] or not r["heldout_group"] for r in rows):
        raise RuntimeError("Held-out boundary failed; do not evaluate this set")
    print(json.dumps({"requests_made": requests, "heldout_rows": len(rows),
                      "category_counts": final_categories,
                      "unique_event_groups": len({r['event_group'] for r in rows}),
                      "training_id_overlap": sum(r["training_overlap"] for r in rows),
                      "groups_seen_in_training": sum(not r["heldout_group"] for r in rows),
                      "redactions": sum(r["answer_like_spans_redacted"] for r in rows)}, indent=2))


if __name__ == "__main__":
    main()
