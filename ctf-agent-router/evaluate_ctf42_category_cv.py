"""Grouped-CV evaluation for category prediction used by the unknown-category cascade."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics import accuracy_score, f1_score
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.pipeline import FeatureUnion, Pipeline
from sklearn.svm import LinearSVC

ROOT = Path(__file__).parent


def make_model(c: float) -> Pipeline:
    return Pipeline([
        ("features", FeatureUnion([
            ("word", TfidfVectorizer(ngram_range=(1, 2), min_df=1, max_features=8000,
                                      sublinear_tf=True, strip_accents="unicode")),
            ("char", TfidfVectorizer(analyzer="char", ngram_range=(3, 5), min_df=1,
                                      max_features=8000, sublinear_tf=True)),
        ])),
        ("classifier", LinearSVC(class_weight="balanced", C=c, random_state=42)),
    ])


def main() -> None:
    rows = [json.loads(line) for line in (ROOT / "data" / "ctf42_challenge_sample.jsonl").read_text(encoding="utf-8").splitlines() if line]
    rows = [r for r in rows if r["pre_solve_text"].strip()]
    x = [r["pre_solve_text"] for r in rows]
    y = np.array([r["category_label"] for r in rows])
    groups = np.array([r["event_group"] for r in rows])
    results = []
    for c in (0.5, 1.0, 2.0):
        fold = []
        for seed in (13, 29, 47, 61, 79):
            cv = StratifiedGroupKFold(n_splits=4, shuffle=True, random_state=seed)
            for tr, va in cv.split(x, y, groups):
                model = make_model(c).fit([x[i] for i in tr], y[tr])
                pred = model.predict([x[i] for i in va])
                raw = np.asarray(model.decision_function([x[i] for i in va]))
                classes = list(model.named_steps["classifier"].classes_)
                order = np.argsort(raw, axis=1)[:, -2:]
                top2 = [y[va[i]] in [classes[j] for j in order[i]] for i in range(len(va))]
                fold.append({
                    "accuracy": float(accuracy_score(y[va], pred)),
                    "macro_f1": float(f1_score(y[va], pred, average="macro", zero_division=0)),
                    "top2_accuracy": float(np.mean(top2)),
                })
        summary = {k: {"mean": float(np.mean([r[k] for r in fold])), "std": float(np.std([r[k] for r in fold]))}
                   for k in fold[0]}
        results.append({"model":"tfidf_word_char_linearsvc", "C":c, "n_records":len(rows),
                        "event_year_groups":len(set(groups)), "repeats":5, "folds":4,
                        "metrics":summary, "fold_metrics":fold})
        print(f"C={c:g} acc={summary['accuracy']['mean']:.3f} macroF1={summary['macro_f1']['mean']:.3f} "
              f"top2={summary['top2_accuracy']['mean']:.3f}")
    results.sort(key=lambda r:r["metrics"]["macro_f1"]["mean"], reverse=True)
    out=ROOT/"reports"/"ctf42_category_cv.json"
    out.write_text(json.dumps({"protocol":"5x repeated 4-fold StratifiedGroupKFold by event-year", "ranked_results":results},indent=2),encoding="utf-8")
    print("best",results[0]["C"],"saved",out)


if __name__ == "__main__":
    main()
