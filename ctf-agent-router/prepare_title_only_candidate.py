"""Prepare a title-only CTF category training candidate from the raw ctf42 catalog.

The exported data is a separate experiment input. It is not appended to the
current 1,200-row description model and must be evaluated with event-grouped CV.
"""
from __future__ import annotations

import csv
import re
from pathlib import Path


ROOT = Path(__file__).parent
PACK = ROOT.parent / "ctf_ml_dataset_pack"
RAW = PACK / "00_raw_reference" / "ctf42_full_catalog_21980.csv"
CURRENT_TRAIN = PACK / "01_train_actual" / "category_train_1200.csv"
HELDOUT = PACK / "02_test_sets" / "01_heldout" / "category_heldout_18.csv"
PACK_DIR = PACK / "01_train_candidates"
ROUTER_DIR = ROOT / "datasets" / "train"
SIX = {"crypto", "forensics", "misc", "pwn", "rev", "web"}


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def event_key(row: dict[str, str]) -> str:
    slug = row.get("event_slug", "").strip().lower() or "unknown"
    year = row.get("year", "").strip() or "unknown"
    edition = row.get("edition", "").strip().lower()
    edition = re.sub(r"[^a-z0-9]+", "-", edition).strip("-") or "unknown"
    return f"ctf42:{slug}:{year}:{edition}"


def write_csv(path: Path, rows: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = ["description", "label_category", "source_id", "event_group", "source_url", "input_kind"]
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    raw = read_csv(RAW)
    used = {row["source_id"] for row in read_csv(CURRENT_TRAIN)}
    heldout_rows = read_csv(HELDOUT)
    heldout = {row["source_id"] for row in heldout_rows}
    heldout_groups = {row["event_group"] for row in heldout_rows}
    excluded = used | heldout
    seen: set[str] = set()
    all_classes: list[dict[str, str]] = []
    six_classes: list[dict[str, str]] = []
    for row in raw:
        source_id = row.get("source_id", "").strip()
        category = row.get("category_label", "").strip().lower()
        title = row.get("challenge_name", "").strip()
        group = event_key(row)
        if not source_id or source_id in excluded or source_id in seen:
            continue
        if group in heldout_groups:
            continue
        if not category or not title:
            continue
        seen.add(source_id)
        candidate = {
            "description": title,
            "label_category": category,
            "source_id": source_id,
            "event_group": group,
            "source_url": row.get("source_url", "").strip(),
            "input_kind": "challenge_name_only",
        }
        all_classes.append(candidate)
        if category in SIX:
            six_classes.append(candidate)
    pack_six = PACK_DIR / "category_title_only_six_class.csv"
    router_six = ROUTER_DIR / "category_title_only_candidate.csv"
    pack_all = PACK_DIR / "category_title_only_all_classes.csv"
    router_all = ROUTER_DIR / "category_title_only_all_classes.csv"
    write_csv(pack_six, six_classes)
    write_csv(router_six, six_classes)
    write_csv(pack_all, all_classes)
    write_csv(router_all, all_classes)
    counts: dict[str, int] = {label: 0 for label in sorted(SIX)}
    for row in six_classes:
        counts[row["label_category"]] += 1
    print(f"all_rows={len(all_classes)} six_class_rows={len(six_classes)} unique_ids={len(seen)} event_groups={len({r['event_group'] for r in all_classes})} excluded_heldout_groups={len(heldout_groups)}")
    print("by_category=" + ", ".join(f"{key}:{value}" for key, value in counts.items()))
    print(f"pack_six={pack_six}")
    print(f"pack_all={pack_all}")
    print(f"router_six={router_six}")
    print(f"router_all={router_all}")


if __name__ == "__main__":
    main()
