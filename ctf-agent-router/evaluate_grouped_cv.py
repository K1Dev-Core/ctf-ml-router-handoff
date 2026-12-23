"""Compare small-data CTF category models using event-grouped CV on dev only."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.dummy import DummyClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, f1_score
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.naive_bayes import MultinomialNB
from sklearn.pipeline import FeatureUnion, Pipeline
from sklearn.svm import LinearSVC

from train_router import ARTIFACT_FEATURES, CATALOG, CLASSES, REPORTS, filename_evidence


def build_inputs(frame: pd.DataFrame, summaries: dict, mode: str) -> pd.Series:
    text = frame["description"].fillna("").astype(str)
    if mode in ("description+extension", "description+file-stats"):
        ext = frame["files"].apply(filename_evidence)
        text = text + "\n" + ext
    if mode == "description+file-stats":
        rows = []
        for cid in frame["id"]:
            tokens = []
            for item in summaries.get(cid, []):
                tokens.extend((
                    f"magic_{item.get('magic', 'unknown')}",
                    f"fileext_{item.get('extension', 'none')}",
                    f"entropy_{int(float(item.get('entropy', 0)))}",
                    f"printable_{int(float(item.get('printable_ratio', 0)) * 4)}",
                    f"size_{int(float(item.get('size_observed', 0)) > 65536)}",
                    f"truncated_{int(bool(item.get('truncated', False)))}",
                ))
            rows.append(" ".join(tokens))
        text = text + "\n" + pd.Series(rows, index=frame.index)
    return text.reset_index(drop=True)


def make_features() -> FeatureUnion:
    return FeatureUnion([
        ("word", TfidfVectorizer(ngram_range=(1, 2), min_df=1, max_features=6000,
                                  sublinear_tf=True, strip_accents="unicode")),
        ("char", TfidfVectorizer(analyzer="char", ngram_range=(3, 5), min_df=1,
                                  max_features=6000, sublinear_tf=True)),
    ])


def make_estimator(name: str) -> Pipeline:
    if name == "majority":
        classifier = DummyClassifier(strategy="most_frequent")
    elif name == "multinomial_nb":
        classifier = MultinomialNB(alpha=0.1)
    elif name == "logistic_regression":
        classifier = LogisticRegression(C=1.0, class_weight="balanced", max_iter=3000,
                                        solver="lbfgs", random_state=42)
    elif name == "linear_svc_c05":
        classifier = LinearSVC(class_weight="balanced", C=0.5, random_state=42)
    elif name == "linear_svc_c1":
        classifier = LinearSVC(class_weight="balanced", C=1.0, random_state=42)
    else:
        raise ValueError(name)
    return Pipeline([("features", make_features()), ("classifier", classifier)])


def decision_matrix(model: Pipeline, x: pd.Series) -> np.ndarray:
    classifier = model.named_steps["classifier"]
    if hasattr(classifier, "decision_function"):
        raw = np.asarray(model.decision_function(x))
    elif hasattr(classifier, "predict_proba"):
        raw = np.asarray(model.predict_proba(x))
    else:
        pred = model.predict(x)
        raw = np.full((len(pred), len(CLASSES)), -1.0)
        for i, value in enumerate(pred):
            raw[i, CLASSES.index(value)] = 1.0
        return raw
    classes = list(classifier.classes_)
    if raw.ndim == 1:
        raw = np.column_stack([-raw, raw])
        classes = classes
    full = np.full((len(x), len(CLASSES)), -1e9)
    for j, label in enumerate(classes):
        full[:, CLASSES.index(label)] = raw[:, j]
    return full


def main() -> None:
    catalog = json.loads(CATALOG.read_text(encoding="utf-8"))
    summaries = json.loads(ARTIFACT_FEATURES.read_text(encoding="utf-8"))
    dev = pd.DataFrame(r for r in catalog if r.get("split") == "development" and not r.get("fetch_error"))
    y = dev["category"].to_numpy()
    groups = (dev["event"].fillna("") + "-" + dev["year"].fillna("").astype(str)).to_numpy()
    if len(set(groups)) < 4:
        raise RuntimeError("Need at least four event/year groups for grouped CV")

    feature_modes = ["description", "description+extension", "description+file-stats"]
    estimators = ["majority", "multinomial_nb", "logistic_regression", "linear_svc_c05", "linear_svc_c1"]
    results = []
    for mode in feature_modes:
        x = build_inputs(dev, summaries, mode)
        for estimator_name in estimators:
            fold_scores = []
            for seed in (11, 23, 37, 41, 53):
                cv = StratifiedGroupKFold(n_splits=4, shuffle=True, random_state=seed)
                for train_idx, valid_idx in cv.split(x, y, groups):
                    model = make_estimator(estimator_name)
                    model.fit(x.iloc[train_idx], y[train_idx])
                    pred = model.predict(x.iloc[valid_idx])
                    if estimator_name == "majority":
                        top2_accuracy = None
                    else:
                        score_matrix = decision_matrix(model, x.iloc[valid_idx])
                        top2_idx = np.argsort(score_matrix, axis=1)[:, -2:]
                        top2_ok = [y[valid_idx[i]] in [CLASSES[j] for j in top2_idx[i]]
                                   for i in range(len(valid_idx))]
                        top2_accuracy = float(np.mean(top2_ok))
                    fold_scores.append({
                        "accuracy": float(accuracy_score(y[valid_idx], pred)),
                        "macro_f1": float(f1_score(y[valid_idx], pred, average="macro", labels=CLASSES, zero_division=0)),
                        "weighted_f1": float(f1_score(y[valid_idx], pred, average="weighted", labels=CLASSES, zero_division=0)),
                        "top2_accuracy": top2_accuracy,
                        "n_valid": len(valid_idx),
                    })
            summary = {}
            for key in ("accuracy", "macro_f1", "weighted_f1", "top2_accuracy"):
                values = [s[key] for s in fold_scores if s[key] is not None]
                summary[key] = ({"mean": float(np.mean(values)), "std": float(np.std(values))}
                                if values else None)
            results.append({"features": mode, "estimator": estimator_name,
                            "n_dev": len(dev), "n_groups": len(set(groups)),
                            "repeats": 5, "folds": 4, "metrics": summary,
                            "fold_results": fold_scores})
            top2 = "n/a" if summary["top2_accuracy"] is None else f"{summary['top2_accuracy']['mean']:.3f}"
            print(f"{mode:25s} {estimator_name:20s} macroF1={summary['macro_f1']['mean']:.3f} "
                  f"±{summary['macro_f1']['std']:.3f} top2={top2}")

    results.sort(key=lambda row: (row["metrics"]["macro_f1"]["mean"],
                                  row["metrics"]["top2_accuracy"]["mean"] if row["metrics"]["top2_accuracy"] else -1), reverse=True)
    REPORTS.mkdir(exist_ok=True)
    out = REPORTS / "grouped_cv_results.json"
    out.write_text(json.dumps({"protocol":"5x repeated 4-fold StratifiedGroupKFold, development set only",
                               "group":"event-year", "classes":CLASSES, "ranked_results":results},
                              indent=2), encoding="utf-8")
    print(f"\nBest by grouped-CV macro-F1: {results[0]['features']} + {results[0]['estimator']}")
    print(f"Saved {out}")


if __name__ == "__main__":
    main()
