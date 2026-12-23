"""Top up sanitized prompts toward an equal usable count, within a call cap."""

from __future__ import annotations

import json
import random
import re
import time
import urllib.error
import urllib.request
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).parent
DATA = ROOT / "data"
CATALOG = DATA / "ctf42_catalog_full.jsonl"
OUT = DATA / "ctf42_challenge_sample.jsonl"
CLASSES = ("crypto", "forensics", "misc", "pwn", "rev", "web")
TARGET_PER_CLASS = 200
MAX_CALLS = 25  # short final top-up; preserve headroom under ctf42's daily quota
INTERVAL = 1.5
UA = "ctf-agent-router/0.1 (metadata-only CTF research)"
FLAG_LIKE = re.compile(r"(?i)(?:flag|ctf|picoctf)\s*\{[^\s}]{3,}\}")
SPACE = re.compile(r"\s+")


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def save(rows: list[dict]) -> None:
    OUT.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")


def fetch(url: str) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as response:
        return json.loads(response.read().decode("utf-8"))


def main() -> None:
    rows = read_jsonl(OUT)
    catalog = read_jsonl(CATALOG)
    ids = {row["source_id"] for row in rows}
    prompt_keys = {SPACE.sub(" ", row["pre_solve_text"]).strip().casefold() for row in rows}
    counts = Counter(row["category_label"] for row in rows)
    event_counts = Counter((row["category_label"], row["event_group"]) for row in rows)
    rng = random.Random(20261217)
    pools: dict[str, list[dict]] = defaultdict(list)
    for row in catalog:
        category = row.get("category_label")
        if category in CLASSES and row.get("has_handout") and row.get("source_id") not in ids:
            pools[category].append(row)
    for pool in pools.values():
        rng.shuffle(pool)
    calls = added = redactions = 0
    last_request = 0.0
    while calls < MAX_CALLS and any(counts[c] < TARGET_PER_CLASS for c in CLASSES):
        progress = False
        for category in CLASSES:
            if calls >= MAX_CALLS or counts[category] >= TARGET_PER_CLASS:
                continue
            row = None
            while pools[category]:
                candidate = pools[category].pop()
                group = f"ctf42:{candidate.get('event_slug')}:{candidate.get('year')}:{candidate.get('edition')}"
                if event_counts[(category, group)] < 8:
                    row = candidate
                    break
            if row is None:
                continue
            delay = INTERVAL - (time.monotonic() - last_request)
            if delay > 0:
                time.sleep(delay)
            last_request = time.monotonic()
            try:
                detail = fetch(f"https://ctf42.online/api/challenges/{row['source_id']}/")
            except urllib.error.HTTPError as exc:
                if exc.code == 429:
                    print("API returned 429; stopping at checkpoint to preserve quota")
                    save(rows)
                    print(json.dumps({"requests": calls, "added_usable": added, "counts": dict(counts)}, indent=2))
                    return
                raise
            calls += 1
            description, n = FLAG_LIKE.subn("[FLAG_OR_FORMAT_REDACTED]", detail.get("description") or "")
            redactions += n
            key = SPACE.sub(" ", description).strip().casefold()
            if not key or key in prompt_keys:
                progress = True
                continue
            ctf, edition = detail.get("ctf") or {}, detail.get("edition") or {}
            category_actual = detail.get("category") or category
            event = f"ctf42:{ctf.get('slug')}:{edition.get('year')}:{edition.get('slug')}"
            result = {
                "source": "ctf42", "source_id": detail.get("id"), "source_url": detail.get("url"),
                "event_group": event, "year": edition.get("year"),
                "category_label": category_actual, "difficulty_label": detail.get("difficulty"),
                "technique_labels": detail.get("techniques") or [], "pre_solve_text": description,
                "files_present": bool(detail.get("files")), "source_files_url": detail.get("files_url"),
                "license_status": "public API prompt; retain source attribution; content license not audited",
                "writeup_body_stored": False, "flag_format_stored": False,
                "answer_like_spans_redacted": n,
            }
            # Only add the row if its returned category is one being balanced.
            if category_actual not in CLASSES or counts[category_actual] >= TARGET_PER_CLASS:
                continue
            rows.append(result)
            ids.add(result["source_id"])
            prompt_keys.add(key)
            counts[category_actual] += 1
            event_counts[(category_actual, event)] += 1
            added += 1
            progress = True
            if calls % 20 == 0:
                save(rows)
                print(f"calls={calls}/{MAX_CALLS} added={added} counts={dict(counts)}")
        if not progress and all(not pools[c] or counts[c] >= TARGET_PER_CLASS for c in CLASSES):
            break
    save(rows)
    print(json.dumps({"requests": calls, "added_usable": added, "redacted_spans": redactions,
                      "final_rows": len(rows), "counts": dict(counts),
                      "targets_met": all(counts[c] >= TARGET_PER_CLASS for c in CLASSES)}, indent=2))


if __name__ == "__main__":
    main()
