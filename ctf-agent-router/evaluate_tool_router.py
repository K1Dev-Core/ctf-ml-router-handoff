"""Grouped CV for weakly supervised multi-label CTF tool-family routing."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import f1_score
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.multiclass import OneVsRestClassifier
from sklearn.naive_bayes import MultinomialNB
from sklearn.pipeline import FeatureUnion, Pipeline
from sklearn.svm import LinearSVC

ROOT = Path(__file__).parent
DATA = ROOT / "data" / "ctf42_challenge_sample.jsonl"
LABELS = ROOT / "data" / "ctf42_tool_labels.jsonl"
REPORTS = ROOT / "reports"


def model_for(kind: str, n_labels: int) -> Pipeline:
    if kind == "ovr_linear_svc":
        clf = OneVsRestClassifier(LinearSVC(class_weight="balanced", C=0.5, random_state=42))
    elif kind == "ovr_logistic":
        clf = OneVsRestClassifier(LogisticRegression(C=1.0, class_weight="balanced", max_iter=2000,
                                                       solver="liblinear", random_state=42))
    elif kind == "ovr_multinomial_nb":
        clf = OneVsRestClassifier(MultinomialNB(alpha=0.1))
    else:
        raise ValueError(kind)
    return Pipeline([
        ("features", FeatureUnion([
            ("word", TfidfVectorizer(ngram_range=(1, 2), min_df=1, max_features=8000,
                                      sublinear_tf=True, strip_accents="unicode")),
            ("char", TfidfVectorizer(analyzer="char", ngram_range=(3, 5), min_df=1,
                                      max_features=8000, sublinear_tf=True)),
        ])),
        ("classifier", clf),
    ])


def scores_of(model: Pipeline, x: list[str]) -> np.ndarray:
    classifier = model.named_steps["classifier"]
    if hasattr(classifier, "decision_function"):
        scores = np.asarray(model.decision_function(x))
    else:
        scores = np.asarray(model.predict_proba(x))
    return scores.reshape(len(x), -1)


def top_k_metrics(scores: np.ndarray, y: np.ndarray, k: int = 3) -> tuple[float, float]:
    hits, precision = [], []
    for row, truth in zip(scores, y):
        top = np.argsort(row)[-k:]
        actual = set(np.flatnonzero(truth))
        overlap = len(set(top) & actual)
        hits.append(overlap / max(1, len(actual)))
        precision.append(overlap / k)
    return float(np.mean(hits)), float(np.mean(precision))


def main() -> None:
    data = [json.loads(x) for x in DATA.read_text(encoding="utf-8").splitlines() if x]
    labels = [json.loads(x) for x in LABELS.read_text(encoding="utf-8").splitlines() if x]
    label_by_id = {row["source_id"]: row for row in labels}
    pool = [row for row in data if row["source_id"] in label_by_id
            and label_by_id[row["source_id"]]["weak_tool_families"]
            and row["pre_solve_text"].strip()]
    support = {}
    for row in pool:
        for family in label_by_id[row["source_id"]]["weak_tool_families"]:
            support.setdefault(family, []).append(row["event_group"])
    # Sparse tags cause one-class folds, which cannot support reliable routing.
    all_families = sorted(family for family, group_ids in support.items()
                          if len(group_ids) >= 8 and len(set(group_ids)) >= 6)
    rows = [row for row in pool if set(label_by_id[row["source_id"]]["weak_tool_families"]) & set(all_families)]
    support = {family: sum(family in label_by_id[row["source_id"]]["weak_tool_families"] for row in rows)
               for family in all_families}
    groups = np.array([row["event_group"] for row in rows])
    strata = np.array([row["category_label"] for row in rows])
    mlb = {name: idx for idx, name in enumerate(all_families)}
    y = np.zeros((len(rows), len(all_families)), dtype=int)
    for i, row in enumerate(rows):
        for family in label_by_id[row["source_id"]]["weak_tool_families"]:
            if family in mlb:
                y[i, mlb[family]] = 1

    candidates = ["ovr_multinomial_nb", "ovr_logistic", "ovr_linear_svc"]
    results = []
    for feature_mode in ("description_only", "description+visible_category"):
      x = [row["pre_solve_text"] if feature_mode == "description_only"
           else f"visible_category_{row['category_label']}\\n{row['pre_solve_text']}" for row in rows]
      for kind in candidates:
        fold = []
        for seed in (13, 29, 47, 61, 79):
            splitter = StratifiedGroupKFold(n_splits=4, shuffle=True, random_state=seed)
            for tr, va in splitter.split(x, strata, groups):
                model = model_for(kind, len(all_families))
                model.fit([x[i] for i in tr], y[tr])
                score = scores_of(model, [x[i] for i in va])
                pred = score >= 0 if kind != "ovr_multinomial_nb" else score >= 0.5
                recall3, precision3 = top_k_metrics(score, y[va], 3)
                fold.append({
                    "micro_f1": float(f1_score(y[va], pred, average="micro", zero_division=0)),
                    "macro_f1": float(f1_score(y[va], pred, average="macro", zero_division=0)),
                    "samples_f1": float(f1_score(y[va], pred, average="samples", zero_division=0)),
                    "recall_at_3": recall3,
                    "precision_at_3": precision3,
                })
        metrics = {key: {"mean": float(np.mean([row[key] for row in fold])),
                             "std": float(np.std([row[key] for row in fold]))}
                    for key in fold[0]}
        results.append({"feature_mode": feature_mode, "model": kind, "n_rows": len(rows), "n_groups": len(set(groups)),
                        "families": all_families, "labels_per_row": float(y.sum(axis=1).mean()),
                        "positive_support_per_family": support,
                        "protocol": "5x repeated 4-fold StratifiedGroupKFold by event-year, ctf42 weak tags",
                        "metrics": metrics, "fold_metrics": fold})
        print(f"{feature_mode:28s} {kind:20s} macroF1={metrics['macro_f1']['mean']:.3f} "
              f"microF1={metrics['micro_f1']['mean']:.3f} R@3={metrics['recall_at_3']['mean']:.3f}")

    results.sort(key=lambda row: row["metrics"]["macro_f1"]["mean"], reverse=True)
    REPORTS.mkdir(exist_ok=True)
    output = REPORTS / "tool_router_grouped_cv.json"
    output.write_text(json.dumps({"label_caveat": "Target families are weak mappings from technique tags, not observed first actions.",
                                  "results": results}, indent=2), encoding="utf-8")
    print(f"Best by weak-label macro-F1: {results[0]['feature_mode']} + {results[0]['model']}; saved {output}")


if __name__ == "__main__":
    main()
