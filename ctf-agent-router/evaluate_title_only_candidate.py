"""Evaluate the catalog title-only category data as a separate experiment."""
from __future__ import annotations

import csv
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.pipeline import FeatureUnion, Pipeline
from sklearn.naive_bayes import ComplementNB, MultinomialNB
from sklearn.linear_model import LogisticRegression, RidgeClassifier
from sklearn.svm import LinearSVC
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.metrics import accuracy_score, f1_score


ROOT = Path(__file__).parent
DATA = ROOT / "datasets" / "train" / "category_title_only_candidate.csv"
MIX_INPUT = ROOT.parent / "ctf_ml_dataset_pack" / "02_test_sets" / "03_mix02" / "mix02_inputs_18.csv"
MIX_GOLD = ROOT.parent / "ctf_ml_dataset_pack" / "02_test_sets" / "03_mix02" / "mix02_category_ground_truth_18.csv"
REPORTS = ROOT / "reports"
CLASSES = ["crypto", "forensics", "misc", "pwn", "rev", "web"]
SEEDS = (13, 29, 47, 61, 79)
MODELS = {
    "ComplementNB": lambda: ComplementNB(alpha=0.1),
    "MultinomialNB": lambda: MultinomialNB(alpha=0.1),
    "LogisticRegression": lambda: LogisticRegression(C=1.0, class_weight="balanced", max_iter=2000, random_state=42),
    "RidgeClassifier": lambda: RidgeClassifier(class_weight="balanced", alpha=1.0),
    "LinearSVC": lambda: LinearSVC(C=0.5, class_weight="balanced", random_state=42),
}


def make_pipeline(name: str) -> Pipeline:
    features = FeatureUnion([
        ("word", TfidfVectorizer(ngram_range=(1, 2), min_df=2, max_features=8000,
                                 sublinear_tf=True, strip_accents="unicode")),
        ("char", TfidfVectorizer(analyzer="char", ngram_range=(3, 5), min_df=2,
                                 max_features=8000, sublinear_tf=True)),
    ])
    return Pipeline([("features", features), ("classifier", MODELS[name]())])


def ranking_scores(model: Pipeline, x: np.ndarray) -> np.ndarray:
    classifier = model.named_steps["classifier"]
    if hasattr(classifier, "predict_proba"):
        return np.asarray(model.predict_proba(x))
    return np.asarray(model.decision_function(x))


def top_k_accuracy(scores: np.ndarray, y: np.ndarray, classes: list[str], k: int = 2) -> float:
    ranked = np.argsort(scores, axis=1)[:, -k:]
    return float(np.mean([y[i] in {classes[j] for j in ranked[i]} for i in range(len(y))]))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--external-only", action="store_true", help="skip grouped CV when it already exists")
    args = parser.parse_args()
    frame = pd.read_csv(DATA).fillna("")
    x = frame.description.astype(str).to_numpy()
    y = frame.label_category.astype(str).to_numpy()
    groups = frame.event_group.astype(str).to_numpy()
    REPORTS.mkdir(parents=True, exist_ok=True)
    if not args.external_only:
        records = []
        for name in MODELS:
            fold_rows = []
            for seed in SEEDS:
                splitter = StratifiedGroupKFold(n_splits=4, shuffle=True, random_state=seed)
                for train_idx, valid_idx in splitter.split(x, y, groups):
                    model = make_pipeline(name).fit(x[train_idx], y[train_idx])
                    pred = model.predict(x[valid_idx])
                    scores = ranking_scores(model, x[valid_idx])
                    classes = list(model.named_steps["classifier"].classes_)
                    fold_rows.append({
                        "accuracy": float(accuracy_score(y[valid_idx], pred)),
                        "macro_f1": float(f1_score(y[valid_idx], pred, labels=CLASSES, average="macro", zero_division=0)),
                        "weighted_f1": float(f1_score(y[valid_idx], pred, labels=CLASSES, average="weighted", zero_division=0)),
                        "top2_accuracy": top_k_accuracy(scores, y[valid_idx], classes),
                    })
            metrics = {key: {"mean": float(np.mean([row[key] for row in fold_rows])),
                             "std": float(np.std([row[key] for row in fold_rows]))}
                       for key in ("accuracy", "macro_f1", "weighted_f1", "top2_accuracy")}
            records.append({"model": name, "n_rows": len(frame), "n_groups": int(len(set(groups))),
                            "protocol": "5 repeats x 4-fold StratifiedGroupKFold by event_group; title-only input",
                            "metrics": metrics, "fold_metrics": fold_rows})
            print(name, "macro_f1", round(metrics["macro_f1"]["mean"], 4),
                  "top2", round(metrics["top2_accuracy"]["mean"], 4), flush=True)
        (REPORTS / "title_only_candidate_grouped_cv.json").write_text(json.dumps(records, indent=2), encoding="utf-8")
        summary = []
        for row in records:
            summary.append({"model": row["model"], "n_rows": row["n_rows"], "n_groups": row["n_groups"],
                            "accuracy_mean": row["metrics"]["accuracy"]["mean"], "accuracy_sd": row["metrics"]["accuracy"]["std"],
                            "macro_f1_mean": row["metrics"]["macro_f1"]["mean"], "macro_f1_sd": row["metrics"]["macro_f1"]["std"],
                            "weighted_f1_mean": row["metrics"]["weighted_f1"]["mean"], "weighted_f1_sd": row["metrics"]["weighted_f1"]["std"],
                            "top2_accuracy_mean": row["metrics"]["top2_accuracy"]["mean"], "top2_accuracy_sd": row["metrics"]["top2_accuracy"]["std"]})
        pd.DataFrame(summary).to_csv(REPORTS / "title_only_candidate_grouped_cv.csv", index=False, encoding="utf-8-sig")

    # External Mix-02 uses only challenge names here, matching the title-only input.
    mix_x = pd.read_csv(MIX_INPUT).fillna("")
    mix_y = pd.read_csv(MIX_GOLD).fillna("")[ ["challenge", "gold_category"] ]
    test = mix_x.merge(mix_y, on="challenge", how="inner")
    external_rows = []
    for name in MODELS:
        model = make_pipeline(name).fit(x, y)
        test_x = test.challenge.astype(str).to_numpy()
        test_y = test.gold_category.astype(str).to_numpy()
        pred = model.predict(test_x)
        scores = ranking_scores(model, test_x)
        classes = list(model.named_steps["classifier"].classes_)
        for i, row in test.reset_index(drop=True).iterrows():
            external_rows.append({"model": name, "case": row["case"], "challenge": row["challenge"],
                                  "input_title_only": row["challenge"], "gold_category": test_y[i],
                                  "predicted_category": pred[i], "correct": bool(pred[i] == test_y[i]),
                                  "top2_categories": json.dumps([classes[j] for j in np.argsort(scores[i])[-2:][::-1]])})
    pd.DataFrame(external_rows).to_csv(REPORTS / "title_only_candidate_mix02_predictions.csv", index=False, encoding="utf-8-sig")
    metrics = []
    for name in MODELS:
        rows = [row for row in external_rows if row["model"] == name]
        predicted = np.array([row["predicted_category"] for row in rows])
        gold = np.array([row["gold_category"] for row in rows])
        metrics.append({"model": name, "n_test": len(rows), "accuracy": float(accuracy_score(gold, predicted)),
                        "macro_f1": float(f1_score(gold, predicted, labels=CLASSES, average="macro", zero_division=0))})
    pd.DataFrame(metrics).to_csv(REPORTS / "title_only_candidate_mix02_metrics.csv", index=False, encoding="utf-8-sig")
    print("Saved grouped CV and title-only Mix-02 reports", flush=True)


if __name__ == "__main__":
    main()
