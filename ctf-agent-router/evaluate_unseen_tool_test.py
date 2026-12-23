"""Evaluate recommendations on event-held-out prompts with weak tag targets."""

from __future__ import annotations

import csv
import json
from pathlib import Path

import joblib
import numpy as np

from predict_tool_router import rank

ROOT = Path(__file__).parent


def top_k(scores: np.ndarray, families: list[str], k: int = 3) -> list[str]:
    return [families[i] for i in np.argsort(scores)[::-1][:k]]


def metrics(predictions: list[list[str]], gold: list[set[str]]) -> dict:
    recall = [len(set(pred) & truth) / len(truth) for pred, truth in zip(predictions, gold) if truth]
    top1 = [float(pred[0] in truth) for pred, truth in zip(predictions, gold) if truth]
    return {"rows": len(recall), "recall_at_3": float(np.mean(recall)) if recall else None,
            "top1_hit": float(np.mean(top1)) if top1 else None}


def main() -> None:
    rows = [json.loads(line) for line in (ROOT / "data" / "unseen_tool_test.jsonl").read_text(encoding="utf-8").splitlines() if line]
    package = joblib.load(ROOT / "models" / "tool_router.joblib")
    gold = [set(row["gold_weak_tool_families"]) & set(package["families"]) for row in rows]
    no_category, prior_predicted_category, given_category, priors, out = [], [], [], [], []
    category_correct = []
    for row, truth in zip(rows, gold):
        pred = rank(package, {"description": row["description"]}, top_k=3)
        pred_known = rank(package, {"description": row["description"], "category": row["gold_category"]}, top_k=3)
        no_category.append([r["tool_family"] for r in pred["recommendations"]])
        predicted_prior = np.asarray(package["category_prior"].get(pred["category_used"], package["global_prior"]))
        prior_predicted_category.append(top_k(predicted_prior, package["families"], 3))
        given_category.append([r["tool_family"] for r in pred_known["recommendations"]])
        prior_scores = np.asarray(package["category_prior"].get(row["gold_category"], package["global_prior"]))
        priors.append(top_k(prior_scores, package["families"], 3))
        category_correct.append(pred["category_used"] == row["gold_category"])
        out.append({
            "source_id": row["source_id"], "source_url": row["source_url"],
            "event_group": row["event_group"], "gold_category": row["gold_category"],
            "predicted_category": pred["category_used"], "gold_weak_tool_families": sorted(truth),
            "ranked_tools_no_category": pred["recommendations"],
            "ranked_tools_given_category": pred_known["recommendations"],
            "training_overlap": row["training_overlap"], "heldout_group": row["heldout_group"],
        })
    report = {
        "n_test": len(rows), "unique_event_groups": len({r["event_group"] for r in rows}),
        "category_accuracy": float(np.mean(category_correct)),
        "no_category_pipeline": metrics(no_category, gold),
        "category_prior_after_predicted_category": metrics(prior_predicted_category, gold),
        "given_gold_category": metrics(given_category, gold),
        "category_prior_given_gold_category": metrics(priors, gold),
        "all_ids_unseen": all(not r["training_overlap"] for r in rows),
        "all_event_groups_unseen": all(r["heldout_group"] for r in rows),
        "label_caveat": "Gold labels are weak mappings from technique tags, not recorded tool use.",
    }
    (ROOT / "reports" / "unseen_tool_eval.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    fields = list(out[0])
    with (ROOT / "data" / "unseen_tool_predictions.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        for row in out:
            writer.writerow({key: json.dumps(value, ensure_ascii=False) if isinstance(value, (list, dict)) else value
                             for key, value in row.items()})
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
