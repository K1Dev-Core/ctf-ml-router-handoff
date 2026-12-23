"""Import MIT-licensed player-facing SunshineCTF challenge descriptions only."""
from __future__ import annotations

import csv
import re
import subprocess
import unicodedata
from pathlib import Path, PurePosixPath


ROOT = Path(__file__).parent
PACK = ROOT.parent / "ctf_ml_dataset_pack"
WORK = ROOT.parent.parent / "work"
CATALOG = PACK / "00_raw_reference" / "ctf42_full_catalog_21980.csv"
CURRENT_TRAIN = PACK / "01_train_actual" / "category_train_1200.csv"
HELDOUT = PACK / "02_test_sets" / "01_heldout" / "category_heldout_18.csv"
OUTPUTS = [
    PACK / "01_train_candidates" / "sunshinectf_description_candidates.csv",
    ROOT / "datasets" / "train" / "sunshinectf_description_candidates.csv",
]
CATEGORY = {"crypto": "crypto", "forensics": "forensics", "misc": "misc", "pwn": "pwn", "re": "rev", "reversing": "rev", "web": "web"}
YEARS = ("2019", "2020", "2021", "2022", "2023", "2024", "2025")


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def normalize(value: str) -> str:
    value = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "", value)


def run_git(repo: Path, *args: str) -> str:
    return subprocess.check_output(["git", "--git-dir", str(repo), *args], text=True, encoding="utf-8", errors="replace").strip()


def event_key(row: dict[str, str]) -> str:
    edition = re.sub(r"[^a-z0-9]+", "-", row["edition"].lower()).strip("-") or "unknown"
    return f"ctf42:{row['event_slug']}:{row['year']}:{edition}"


def write_csv(path: Path, rows: list[dict[str, str]]) -> None:
    fields = ["description", "label_category", "source_id", "event_group", "source_url", "input_kind",
              "source_repo", "source_commit", "license_status", "record_status"]
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    catalog = read_csv(CATALOG)
    train = read_csv(CURRENT_TRAIN)
    heldout = read_csv(HELDOUT)
    catalog_by_event_title = {
        (normalize(row["event_slug"]), row["year"], normalize(row["challenge_name"])): row
        for row in catalog
    }
    train_ids = {row["source_id"] for row in train}
    heldout_ids = {row["source_id"] for row in heldout}
    heldout_groups = {row["event_group"] for row in heldout}
    train_texts = {(normalize(row["description"]), row["label_category"]) for row in train}
    kept: list[dict[str, str]] = []
    excluded: dict[str, int] = {}
    seen_names: set[tuple[str, str]] = set()
    for year in YEARS:
        repo = WORK / f"sunshine-{year}.git"
        commit = run_git(repo, "rev-parse", "HEAD")
        paths = run_git(repo, "ls-tree", "-r", "--name-only", "HEAD").splitlines()
        for path in paths:
            if not path.lower().endswith("/description.md"):
                continue
            parts = PurePosixPath(path).parts
            label = CATEGORY.get(parts[0].lower())
            if not label:
                excluded["unsupported_category"] = excluded.get("unsupported_category", 0) + 1
                continue
            name = PurePosixPath(path).parent.name
            text = run_git(repo, "show", f"HEAD:{path}").strip()
            if not text:
                excluded["blank_description"] = excluded.get("blank_description", 0) + 1
                continue
            if re.search(r"(?i)(?:flag|sunshine|shctf|ctf)\{[^}]{3,}\}", text):
                excluded["answer_like_text"] = excluded.get("answer_like_text", 0) + 1
                continue
            key = (normalize(name), label)
            if key in seen_names:
                excluded["duplicate_candidate_name"] = excluded.get("duplicate_candidate_name", 0) + 1
                continue
            seen_names.add(key)
            catalog_row = catalog_by_event_title.get(("sunshinectf", year, normalize(name)))
            if catalog_row and catalog_row["category_label"] != label:
                excluded["category_conflict_with_catalog"] = excluded.get("category_conflict_with_catalog", 0) + 1
                continue
            source_id = catalog_row["source_id"] if catalog_row else f"sunshinectf-{year}:{parts[0]}:{name}"
            group = event_key(catalog_row) if catalog_row else f"ctf42:sunshinectf:{year}:{year}"
            if source_id in train_ids:
                excluded["already_in_current_train"] = excluded.get("already_in_current_train", 0) + 1
                continue
            if source_id in heldout_ids or group in heldout_groups:
                excluded["heldout_id_or_group"] = excluded.get("heldout_id_or_group", 0) + 1
                continue
            if (normalize(text), label) in train_texts:
                excluded["duplicate_training_text"] = excluded.get("duplicate_training_text", 0) + 1
                continue
            status = "description_enrichment_for_catalog_title" if catalog_row else "new_to_ctf42_catalog"
            url = f"https://github.com/SunshineCTF/SunshineCTF-{year}-Public/blob/{commit}/{path}"
            kept.append({
                "description": text,
                "label_category": label,
                "source_id": source_id,
                "event_group": group,
                "source_url": url,
                "input_kind": "player_facing_description",
                "source_repo": f"SunshineCTF-{year}-Public",
                "source_commit": commit,
                "license_status": f"MIT per {year} repository README/license",
                "record_status": status,
            })
    kept.sort(key=lambda row: (row["source_repo"], row["label_category"], row["source_id"]))
    for output in OUTPUTS:
        write_csv(output, kept)
    by_category: dict[str, int] = {}
    by_status: dict[str, int] = {}
    for row in kept:
        by_category[row["label_category"]] = by_category.get(row["label_category"], 0) + 1
        by_status[row["record_status"]] = by_status.get(row["record_status"], 0) + 1
    print(f"kept={len(kept)} categories={by_category} status={by_status} excluded={excluded}")
    for output in OUTPUTS:
        print(output)


if __name__ == "__main__":
    main()
