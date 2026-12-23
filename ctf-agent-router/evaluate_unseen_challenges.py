"""Score the event-year-held-out challenge set without passing gold labels."""

from __future__ import annotations

import csv
import json
from pathlib import Path

import joblib
import numpy as np
from sklearn.metrics import accuracy_score, f1_score

from predict_tool_router import rank

ROOT = Path(__file__).parent
CLASSES = ("crypto", "forensics", "misc", "pwn", "rev", "web")


def main() -> None:
    rows = [json.loads(line) for line in (ROOT / "data" / "unseen_challenge_test.jsonl").read_text(encoding="utf-8").splitlines() if line]
    package = joblib.load(ROOT / "models" / "tool_router.joblib")
    category_model = package["category_classifier"]
    classes = list(category_model.named_steps["classifier"].classes_)
    predictions = []
    y_true, y_pred, top2_hits = [], [], []
    tool_recall, tool_top1 = [], []

    for row in rows:
        # Deliberately pass no category: evaluate the real no-category pipeline.
        result = rank(package, {"description": row["description"]}, top_k=3)
        probabilities = category_model.predict_proba([row["description"]])[0]
        cat_order = np.argsort(probabilities)[::-1]
        top2 = [classes[i] for i in cat_order[:2]]
        gold = row["gold_category"]
        y_true.append(gold)
        y_pred.append(result["category_used"])
        top2_hits.append(gold in top2)

        gold_tools = set(row.get("gold_weak_tool_families", [])) & set(package["families"])
        ranked_tools = [item["tool_family"] for item in result["recommendations"]]
        if gold_tools:
            tool_recall.append(len(gold_tools & set(ranked_tools)) / len(gold_tools))
            tool_top1.append(float(ranked_tools[0] in gold_tools))
        predictions.append({
            "source_id": row["source_id"], "source_url": row["source_url"],
            "event_group": row["event_group"], "description": row["description"],
            "gold_category": gold, "predicted_category": result["category_used"],
            "category_top2": top2, "category_correct": result["category_used"] == gold,
            "gold_weak_tool_families": sorted(gold_tools),
            "ranked_tool_families": result["recommendations"],
            "training_overlap": row["training_overlap"], "heldout_group": row["heldout_group"],
        })

    metrics = {
        "n_test": len(rows), "unique_event_groups": len({r["event_group"] for r in rows}),
        "category_counts": {category: sum(r["gold_category"] == category for r in rows) for category in CLASSES},
        "category_accuracy": float(accuracy_score(y_true, y_pred)),
        "category_macro_f1": float(f1_score(y_true, y_pred, labels=CLASSES, average="macro", zero_division=0)),
        "category_top2_accuracy": float(np.mean(top2_hits)),
        "tool_labeled_test_rows": len(tool_recall),
        "tool_recall_at_3_weak_labels": float(np.mean(tool_recall)) if tool_recall else None,
        "tool_top1_hit_weak_labels": float(np.mean(tool_top1)) if tool_top1 else None,
        "all_challenge_ids_unseen": all(not r["training_overlap"] for r in rows),
        "all_event_groups_unseen": all(r["heldout_group"] for r in rows),
        "tool_label_caveat": "Technique-tag-to-family proxies, not observed tool actions.",
    }
    (ROOT / "reports" / "unseen_challenge_eval.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    fields = ["source_id", "source_url", "event_group", "description", "gold_category",
              "predicted_category", "category_top2", "category_correct", "gold_weak_tool_families",
              "ranked_tool_families", "training_overlap", "heldout_group"]
    with (ROOT / "data" / "unseen_challenge_predictions.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        for row in predictions:
            writer.writerow({k: json.dumps(row[k], ensure_ascii=False) if isinstance(row[k], (list, dict)) else row[k]
                             for k in fields})
    print(json.dumps(metrics, indent=2))


if __name__ == "__main__":
    main()
