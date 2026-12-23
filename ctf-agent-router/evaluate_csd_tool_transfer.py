"""External action-label check on CSD writeup traces (no CSD training)."""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.multiclass import OneVsRestClassifier
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.pipeline import FeatureUnion, Pipeline

from evaluate_csd_transfer import map_category
from train_router import CLASSES

ROOT = Path(__file__).parent


def make_model() -> Pipeline:
    return Pipeline([
        ("features", FeatureUnion([
            ("word", TfidfVectorizer(ngram_range=(1, 2), min_df=1, max_features=8000,
                                      sublinear_tf=True, strip_accents="unicode")),
            ("char", TfidfVectorizer(analyzer="char", ngram_range=(3, 5), min_df=1,
                                      max_features=8000, sublinear_tf=True)),
        ])),
        ("classifier", OneVsRestClassifier(LogisticRegression(C=1.0, class_weight="balanced",
                                                               max_iter=2000, solver="liblinear", random_state=42))),
    ])


def main() -> None:
    root_data = ROOT / "data"
    train_data = [json.loads(line) for line in (root_data / "ctf42_challenge_sample.jsonl").read_text(encoding="utf-8").splitlines() if line]
    train_labels = [json.loads(line) for line in (root_data / "ctf42_tool_labels.jsonl").read_text(encoding="utf-8").splitlines() if line]
    label_by_id = {r["source_id"]: r for r in train_labels}
    support = defaultdict(list)
    for row in train_data:
        for family in label_by_id[row["source_id"]]["weak_tool_families"]:
            support[family].append(row["event_group"])
    families = sorted(f for f, groups in support.items() if len(groups) >= 8 and len(set(groups)) >= 6)
    training = [row for row in train_data if set(label_by_id[row["source_id"]]["weak_tool_families"]) & set(families)
                and row["pre_solve_text"].strip()]
    y_train = np.zeros((len(training), len(families)), dtype=int)
    for i, row in enumerate(training):
        for family in label_by_id[row["source_id"]]["weak_tool_families"]:
            if family in families:
                y_train[i, families.index(family)] = 1
    train_cats = [row["category_label"] for row in training]
    x_train = [f"visible_category_{cat}\n{row['pre_solve_text']}" for row, cat in zip(training, train_cats)]
    model = make_model().fit(x_train, y_train)

    csd_records = [json.loads(line) for line in (root_data / "csd_ctf_examples.jsonl").read_text(encoding="utf-8").splitlines() if line]
    test = []
    for row in csd_records:
        category = map_category(row["category_label"])
        actual = sorted(set(row["tool_labels"]) & set(families))
        if category in CLASSES and actual:
            test.append((row, category, actual))
    texts = [f"visible_category_{cat}\n{row['pre_solve_text']}" for row, cat, _ in test]
    ml_scores = np.asarray(model.decision_function(texts))

    # Separate, transparent category->tool prior baseline from the ML ranker.
    by_category = {}
    for cat in set(train_cats):
        indexes = [i for i, value in enumerate(train_cats) if value == cat]
        by_category[cat] = y_train[indexes].mean(axis=0)
    global_prior = y_train.mean(axis=0)
    prior_scores = np.array([by_category.get(cat, global_prior) for _, cat, _ in test])

    def metrics(scores: np.ndarray) -> dict:
        topk_hits, top1_hits, reciprocal_ranks = [], [], []
        for values, (_, _, actual) in zip(scores, test):
            ranking = np.argsort(values)[::-1]
            ranks = [int(np.where(ranking == families.index(f))[0][0]) + 1 for f in actual]
            best_rank = min(ranks)
            top1_hits.append(best_rank <= 1)
            topk_hits.append(best_rank <= 3)
            reciprocal_ranks.append(1 / best_rank)
        return {"top1_hit_rate": float(np.mean(top1_hits)), "top3_hit_rate": float(np.mean(topk_hits)),
                "mrr_first_observed_family": float(np.mean(reciprocal_ranks))}

    results = {
        "n_training_examples": len(training), "n_external_examples": len(test),
        "families": families,
        "external_labels": "tool-family mentions/actions extracted from CC BY CSD official writeups; partial/noisy labels",
        "model": metrics(ml_scores), "category_prior": metrics(prior_scores),
    }
    out = ROOT / "reports" / "csd_tool_transfer_metrics.json"
    out.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print("CSD external labels:", results)
    print("Saved", out)


if __name__ == "__main__":
    main()
