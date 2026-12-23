"""Export clean, provenance-aware CSV views of the current training tables."""

from __future__ import annotations

import csv
import json
from pathlib import Path

ROOT = Path(__file__).parent
DATA = ROOT / "data"


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def write_csv(path: Path, fields: list[str], rows: list[dict]) -> None:
    with path.open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    prompts = read_jsonl(DATA / "ctf42_challenge_sample.jsonl")
    labels = {row["source_id"]: row for row in read_jsonl(DATA / "ctf42_tool_labels.jsonl")}
    category_rows = [{
        "description": row["pre_solve_text"],
        "label_category": row["category_label"],
        "source_id": row["source_id"],
        "event_group": row["event_group"],
        "source_url": row["source_url"],
    } for row in prompts]
    write_csv(DATA / "training_category.csv",
              ["description", "label_category", "source_id", "event_group", "source_url"],
              category_rows)

    support: dict[str, list[str]] = {}
    for prompt in prompts:
        label = labels[prompt["source_id"]]
        for family in label["weak_tool_families"]:
            support.setdefault(family, []).append(prompt["event_group"])
    families = {family for family, groups in support.items()
                if len(groups) >= 8 and len(set(groups)) >= 6}
    tool_rows = []
    for prompt in prompts:
        label = labels[prompt["source_id"]]
        kept = sorted(set(label["weak_tool_families"]) & families)
        if not kept:
            continue
        tool_rows.append({
            "description": prompt["pre_solve_text"],
            "visible_category": prompt["category_label"],
            "label_tool_families": json.dumps(kept, ensure_ascii=False),
            "source_id": prompt["source_id"],
            "event_group": prompt["event_group"],
            "source_url": prompt["source_url"],
            "label_method": label["label_method"],
            "label_confidence": label["confidence"],
        })
    write_csv(DATA / "training_tools_weak.csv",
              ["description", "visible_category", "label_tool_families", "source_id",
               "event_group", "source_url", "label_method", "label_confidence"],
              tool_rows)
    print(f"Exported category CSV: {len(category_rows)} rows")
    print(f"Exported tool CSV: {len(tool_rows)} rows; families={sorted(families)}")


if __name__ == "__main__":
    main()
