"""Fetch a small event-held-out tool-label test set with mapped technique tags."""

from __future__ import annotations

import json
import csv
import random
import re
import time
import urllib.error
import urllib.request
from collections import defaultdict
from pathlib import Path
from urllib.parse import urlparse

from label_ctf42_techniques import label

ROOT = Path(__file__).parent
DATA = ROOT / "data"
CLASSES = ("crypto", "forensics", "misc", "pwn", "rev", "web")
FAMILIES = {"binary_reverse", "crypto_encoding", "forensics", "network_pcap", "pwn_debug", "web_api"}
PER_CLASS = 3
INTERVAL = 1.5
UA = "ctf-agent-router/0.3 (held-out tool evaluation; metadata-only)"
FLAG_LIKE = re.compile(r"(?i)(?:flag|ctf|picoctf)\s*\{[^\s}]{3,}\}")


def read(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def write(path: Path, rows: list[dict]) -> None:
    path.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")


def write_csv(rows: list[dict]) -> None:
    fields = ["description", "gold_category", "gold_weak_tool_families", "source_id",
              "event_group", "year", "source_url", "heldout_group", "training_overlap",
              "label_source", "answer_like_spans_redacted"]
    with (DATA / "unseen_tool_test.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({**row, "gold_weak_tool_families": json.dumps(row["gold_weak_tool_families"], ensure_ascii=False)})


def fetch(url: str) -> dict:
    request = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read().decode("utf-8"))


def main() -> None:
    train = read(DATA / "ctf42_challenge_sample.jsonl")
    category_test = read(DATA / "unseen_challenge_test.jsonl")
    out = DATA / "unseen_tool_test.jsonl"
    rows = read(out) if out.exists() else []
    catalog = read(DATA / "ctf42_catalog_full.jsonl")
    protected_rows = train + category_test + rows
    seen_ids = {row["source_id"] for row in protected_rows}
    seen_groups = {row["event_group"] for row in protected_rows}
    candidates: dict[str, dict[str, list[dict]]] = defaultdict(lambda: defaultdict(list))
    for row in catalog:
        if (row.get("source_id") in seen_ids or not row.get("has_handout")
                or row.get("category_label") not in CLASSES or row.get("year", 0) < 2023):
            continue
        families, _ = label(row.get("technique_labels") or [])
        mapped = sorted(set(families) & FAMILIES)
        if not mapped:
            continue
        parts = urlparse(row.get("source_url") or "").path.strip("/").split("/")
        if len(parts) < 4:
            continue
        group = f"ctf42:{row.get('event_slug')}:{row.get('year')}:{parts[2]}"
        if group not in seen_groups:
            candidates[row["category_label"]][group].append(row)

    rng = random.Random(20261218)
    selected = []
    used_groups = set(seen_groups)
    for category in CLASSES:
        groups = list(candidates[category])
        rng.shuffle(groups)
        already = sum(row["gold_category"] == category for row in rows)
        needed = max(0, PER_CLASS - already)
        chosen = 0
        for group in groups:
            if group in used_groups:
                continue
            choices = candidates[category][group]
            selected.append((category, group, rng.choice(choices)))
            used_groups.add(group)
            chosen += 1
            if chosen >= needed:
                break

    ids = {row["source_id"] for row in rows}
    last_request = 0.0
    requests = 0
    for category, expected_group, record in selected:
        if record["source_id"] in ids:
            continue
        delay = INTERVAL - (time.monotonic() - last_request)
        if delay > 0:
            time.sleep(delay)
        last_request = time.monotonic()
        try:
            detail = fetch(f"https://ctf42.online/api/challenges/{record['source_id']}/")
        except urllib.error.HTTPError as exc:
            if exc.code == 429:
                print("API returned 429; saving partial set")
                break
            raise
        requests += 1
        desc, redactions = FLAG_LIKE.subn("[FLAG_OR_FORMAT_REDACTED]", detail.get("description") or "")
        if not desc.strip():
            continue
        ctf, edition = detail.get("ctf") or {}, detail.get("edition") or {}
        group = f"ctf42:{ctf.get('slug')}:{edition.get('year')}:{edition.get('slug')}"
        families, evidence = label(detail.get("techniques") or [])
        row = {
            "source_id": detail.get("id"), "source_url": detail.get("url"),
            "event_group": group, "year": edition.get("year"),
            "description": desc, "gold_category": detail.get("category") or category,
            "gold_weak_tool_families": sorted(set(families) & FAMILIES),
            "technique_evidence": evidence, "label_source": "ctf42 technique-tag proxy",
            "heldout_group": group not in seen_groups, "training_overlap": detail.get("id") in seen_ids,
            "answer_like_spans_redacted": redactions,
            "writeup_body_stored": False, "flag_format_stored": False,
        }
        rows.append(row)
        ids.add(row["source_id"])
        if requests % 6 == 0:
            write(out, rows)
    write(out, rows)
    write_csv(rows)
    print(json.dumps({"requests_made": requests, "rows": len(rows),
                      "categories": {c: sum(r['gold_category'] == c for r in rows) for c in CLASSES},
                      "labelled_rows": sum(bool(r['gold_weak_tool_families']) for r in rows),
                      "groups": len({r['event_group'] for r in rows}),
                      "id_overlap": sum(r['training_overlap'] for r in rows),
                      "groups_seen_in_training_or_category_test": sum(not r['heldout_group'] for r in rows)}, indent=2))


if __name__ == "__main__":
    main()
