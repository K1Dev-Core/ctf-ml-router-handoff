"""Compare simple text classifiers using repeated event-year grouped CV."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, f1_score
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.naive_bayes import ComplementNB, MultinomialNB
from sklearn.pipeline import FeatureUnion, Pipeline
from sklearn.svm import LinearSVC

ROOT = Path(__file__).parent


def features() -> FeatureUnion:
    return FeatureUnion([
        ("word", TfidfVectorizer(ngram_range=(1, 2), min_df=1, max_features=8000,
                                  sublinear_tf=True, strip_accents="unicode")),
        ("char", TfidfVectorizer(analyzer="char", ngram_range=(3, 5), min_df=1,
                                  max_features=8000, sublinear_tf=True)),
    ])


def make_model(name: str) -> Pipeline:
    if name == "linearsvc_c05":
        clf = LinearSVC(class_weight="balanced", C=0.5, random_state=42)
    elif name == "logistic_c1":
        clf = LogisticRegression(C=1.0, class_weight="balanced", max_iter=2000,
                                 solver="lbfgs", random_state=42)
    elif name == "multinomial_nb_a01":
        clf = MultinomialNB(alpha=0.1)
    elif name == "complement_nb_a01":
        clf = ComplementNB(alpha=0.1)
    else:
        raise ValueError(name)
    return Pipeline([("features", features()), ("classifier", clf)])


def score_matrix(model: Pipeline, x: list[str]) -> tuple[np.ndarray, list[str]]:
    clf = model.named_steps["classifier"]
    classes = list(clf.classes_)
    if hasattr(clf, "decision_function"):
        scores = np.asarray(model.decision_function(x))
    else:
        scores = np.asarray(model.predict_proba(x))
    return scores, classes


def main() -> None:
    rows = [json.loads(line) for line in (ROOT / "data" / "ctf42_challenge_sample.jsonl").read_text(encoding="utf-8").splitlines() if line]
    rows = [row for row in rows if row["pre_solve_text"].strip()]
    x = [row["pre_solve_text"] for row in rows]
    y = np.asarray([row["category_label"] for row in rows])
    groups = np.asarray([row["event_group"] for row in rows])
    results = []
    for name in ("linearsvc_c05", "logistic_c1", "multinomial_nb_a01", "complement_nb_a01"):
        fold_scores = []
        for seed in (13, 29, 47, 61, 79):
            cv = StratifiedGroupKFold(n_splits=4, shuffle=True, random_state=seed)
            for train_idx, valid_idx in cv.split(x, y, groups):
                model = make_model(name).fit([x[i] for i in train_idx], y[train_idx])
                pred = model.predict([x[i] for i in valid_idx])
                scores, classes = score_matrix(model, [x[i] for i in valid_idx])
                order = np.argsort(scores, axis=1)[:, -2:]
                top2 = np.mean([y[valid_idx[i]] in {classes[j] for j in order[i]}
                                for i in range(len(valid_idx))])
                fold_scores.append({
                    "accuracy": float(accuracy_score(y[valid_idx], pred)),
                    "macro_f1": float(f1_score(y[valid_idx], pred, average="macro", zero_division=0)),
                    "top2_accuracy": float(top2),
                })
        summary = {metric: {"mean": float(np.mean([f[metric] for f in fold_scores]),),
                            "std": float(np.std([f[metric] for f in fold_scores]))}
                   for metric in fold_scores[0]}
        results.append({"model": name, "n_records": len(rows), "event_year_groups": len(set(groups)),
                        "repeats": 5, "folds": 4, "metrics": summary, "fold_metrics": fold_scores})
        print(f"{name:20s} macroF1={summary['macro_f1']['mean']:.3f} "
              f"top2={summary['top2_accuracy']['mean']:.3f} acc={summary['accuracy']['mean']:.3f}")
    results.sort(key=lambda item: item["metrics"]["macro_f1"]["mean"], reverse=True)
    out = ROOT / "reports" / "category_model_comparison.json"
    out.write_text(json.dumps({"protocol": "5x repeated 4-fold StratifiedGroupKFold by event-year",
                               "feature_set": "challenge description; word 1-2gram + char 3-5gram TF-IDF",
                               "ranked_results": results}, indent=2), encoding="utf-8")
    print(f"Best: {results[0]['model']}; saved {out}")


if __name__ == "__main__":
    main()
