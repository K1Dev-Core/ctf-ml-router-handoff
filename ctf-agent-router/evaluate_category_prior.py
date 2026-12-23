"""Test whether category-to-tool lookup alone explains tool-ranker results."""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from sklearn.model_selection import StratifiedGroupKFold

ROOT = Path(__file__).parent


def ranking_metrics(scores: np.ndarray, truth: np.ndarray, k: int = 3) -> dict:
    recalls, precisions = [], []
    for row, labels in zip(scores, truth):
        selected = set(np.argsort(row)[-k:])
        actual = set(np.flatnonzero(labels))
        overlap = len(selected & actual)
        recalls.append(overlap / max(len(actual), 1))
        precisions.append(overlap / k)
    return {"recall_at_3": float(np.mean(recalls)), "precision_at_3": float(np.mean(precisions))}


def main() -> None:
    data = [json.loads(line) for line in (ROOT / "data" / "ctf42_challenge_sample.jsonl").read_text(encoding="utf-8").splitlines() if line]
    labels = [json.loads(line) for line in (ROOT / "data" / "ctf42_tool_labels.jsonl").read_text(encoding="utf-8").splitlines() if line]
    label_by_id = {row["source_id"]: row for row in labels}
    pool = [row for row in data if row["source_id"] in label_by_id and label_by_id[row["source_id"]]["weak_tool_families"] and row["pre_solve_text"].strip()]
    support = defaultdict(list)
    for row in pool:
        for family in label_by_id[row["source_id"]]["weak_tool_families"]:
            support[family].append(row["event_group"])
    families = sorted(f for f, groups in support.items() if len(groups) >= 8 and len(set(groups)) >= 6)
    pool = [row for row in pool if set(label_by_id[row["source_id"]]["weak_tool_families"]) & set(families)]
    y = np.zeros((len(pool), len(families)), dtype=int)
    for i, row in enumerate(pool):
        for family in label_by_id[row["source_id"]]["weak_tool_families"]:
            if family in families:
                y[i, families.index(family)] = 1
    categories = np.array([r["category_label"] for r in pool])
    groups = np.array([r["event_group"] for r in pool])
    global_rows, category_rows = [], []
    for seed in (13, 29, 47, 61, 79):
        splitter = StratifiedGroupKFold(n_splits=4, shuffle=True, random_state=seed)
        for tr, va in splitter.split(np.zeros(len(pool)), categories, groups):
            global_prior = y[tr].mean(axis=0)
            by_category = {}
            for category in set(categories[tr]):
                ix = tr[categories[tr] == category]
                by_category[category] = y[ix].mean(axis=0)
            global_scores = np.tile(global_prior, (len(va), 1))
            category_scores = np.array([by_category.get(categories[i], global_prior) for i in va])
            global_rows.append(ranking_metrics(global_scores, y[va]))
            category_rows.append(ranking_metrics(category_scores, y[va]))

    def aggregate(rows):
        return {key: {"mean": float(np.mean([r[key] for r in rows])), "std": float(np.std([r[key] for r in rows]))}
                for key in rows[0]}
    result = {
        "protocol": "5x repeated 4-fold event-year grouped; top-3 labels",
        "n_labeled_examples": len(pool), "families": families,
        "global_frequency_only": aggregate(global_rows),
        "visible_category_frequency": aggregate(category_rows),
    }
    out = ROOT / "reports" / "category_prior_baseline.json"
    out.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print("Global prior", result["global_frequency_only"])
    print("Category prior", result["visible_category_frequency"])
    print("Saved", out)


if __name__ == "__main__":
    main()
