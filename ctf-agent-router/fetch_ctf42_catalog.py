"""Fetch a bounded metadata-only slice from ctf42's documented JSON API.

Never requests writeup bodies. Anonymous API cap is 2,000 requests/day and
45 requests/minute; this fetcher stays below the per-minute limit.
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).parent
ENDPOINT = "https://ctf42.online/api/challenges/"
PAGE_SIZE = 50
MAX_RECORDS = 21980
MIN_REQUEST_INTERVAL = 1.5
UA = "ctf-agent-router/0.1 (metadata-only CTF research)"


def fetch(url: str) -> dict:
    request = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read().decode("utf-8"))


def safe_record(row: dict) -> dict:
    ctf = row.get("ctf") or {}
    edition = row.get("edition") or {}
    return {
        "source": "ctf42",
        "source_url": row.get("url"),
        "source_id": row.get("id"),
        "challenge_name": row.get("name"),
        "event": ctf.get("name"),
        "event_slug": ctf.get("slug"),
        "year": edition.get("year"),
        "edition": edition.get("name"),
        "category_label": row.get("category"),
        "difficulty_label": row.get("difficulty"),
        "technique_labels": row.get("techniques") or [],
        "technology_labels": row.get("technologies") or [],
        "has_handout": bool(row.get("has_handout")),
        "has_source": bool(row.get("has_source")),
        "writeup_count": row.get("writeup_count", 0),
        "license_status": "API metadata; challenge/writeup content rights not inferred",
        "model_input_ready": False,
    }


def main() -> None:
    initial = ROOT / "data" / "ctf42_catalog_2k.jsonl"
    out = ROOT / "data" / "ctf42_catalog_full.jsonl"
    if out.exists():
        records = [json.loads(line) for line in out.read_text(encoding="utf-8").splitlines() if line]
    elif initial.exists():
        records = [json.loads(line) for line in initial.read_text(encoding="utf-8").splitlines() if line]
    else:
        records = []
    if len(records) % PAGE_SIZE:
        raise RuntimeError("Existing catalog is not page-aligned; inspect before resuming")
    start_page = len(records) // PAGE_SIZE + 1
    pages = (MAX_RECORDS + PAGE_SIZE - 1) // PAGE_SIZE
    last_request = 0.0
    if start_page > pages:
        print(f"Catalog already complete: {len(records)} records")
        return
    for page in range(start_page, pages + 1):
        delay = MIN_REQUEST_INTERVAL - (time.monotonic() - last_request)
        if delay > 0:
            time.sleep(delay)
        query = urllib.parse.urlencode({"page_size": PAGE_SIZE, "page": page})
        last_request = time.monotonic()
        payload = fetch(f"{ENDPOINT}?{query}")
        records.extend(safe_record(row) for row in payload.get("results", []))
        if page % 10 == 0 or page == pages:
            print(f"Fetched {len(records)}/{MAX_RECORDS} catalog records")
        if page % 50 == 0 or page == pages:
            out.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in records), encoding="utf-8")
        if not payload.get("next") or not payload.get("results"):
            break

    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in records), encoding="utf-8")
    print(f"Saved {len(records)} metadata-only records to {out}")


if __name__ == "__main__":
    main()
