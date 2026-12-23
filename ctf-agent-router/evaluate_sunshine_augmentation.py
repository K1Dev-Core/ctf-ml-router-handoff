"""Paired grouped-CV check: current prompt set vs plus licensed Sunshine descriptions."""
from __future__ import annotations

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
DATA = ROOT / "data"
BASE_PATH = DATA / "training_category.csv"
CANDIDATE_PATH = ROOT / "datasets" / "train" / "sunshinectf_description_candidates.csv"
HELDOUT_PATH = DATA / "unseen_challenge_test.csv"
REPORTS = ROOT / "reports"
CLASSES = ["crypto", "forensics", "misc", "pwn", "rev", "web"]
SEEDS = (13, 29, 47, 61, 79)
MODELS = {
    "ComplementNB": lambda: ComplementNB(alpha=0.1),
    "MultinomialNB": lambda: MultinomialNB(alpha=0.1),
    "LogisticRegression": lambda: LogisticRegression(C=1.0, class_weight="balanced", max_iter=2000, solver="lbfgs", random_state=42),
    "RidgeClassifier": lambda: RidgeClassifier(class_weight="balanced", alpha=1.0),
    "LinearSVC": lambda: LinearSVC(C=0.5, class_weight="balanced", random_state=42),
}


def make_model(name: str) -> Pipeline:
    features = FeatureUnion([
        ("word", TfidfVectorizer(ngram_range=(1, 2), min_df=1, max_features=8000, sublinear_tf=True, strip_accents="unicode")),
        ("char", TfidfVectorizer(analyzer="char", ngram_range=(3, 5), min_df=1, max_features=8000, sublinear_tf=True)),
    ])
    return Pipeline([("features", features), ("classifier", MODELS[name]())])


def scores(model: Pipeline, text: np.ndarray) -> np.ndarray:
    clf = model.named_steps["classifier"]
    return np.asarray(model.predict_proba(text) if hasattr(clf, "predict_proba") else model.decision_function(text))


def metrics(model: Pipeline, text: np.ndarray, gold: np.ndarray) -> dict[str, float]:
    pred = model.predict(text)
    ranking = scores(model, text)
    classes = list(model.named_steps["classifier"].classes_)
    top2 = np.argsort(ranking, axis=1)[:, -2:]
    return {
        "accuracy": float(accuracy_score(gold, pred)),
        "macro_f1": float(f1_score(gold, pred, labels=CLASSES, average="macro", zero_division=0)),
        "weighted_f1": float(f1_score(gold, pred, labels=CLASSES, average="weighted", zero_division=0)),
        "top2_accuracy": float(np.mean([gold[i] in {classes[j] for j in top2[i]} for i in range(len(gold))])),
    }


def main() -> None:
    base = pd.read_csv(BASE_PATH).fillna("")[ ["description", "label_category", "source_id", "event_group"] ].copy()
    added = pd.read_csv(CANDIDATE_PATH).fillna("")[ ["description", "label_category", "source_id", "event_group"] ].copy()
    combined = pd.concat([base.assign(dataset="baseline"), added.assign(dataset="sunshine")], ignore_index=True)
    x = combined.description.astype(str).to_numpy()
    y = combined.label_category.astype(str).to_numpy()
    groups = combined.event_group.astype(str).to_numpy()
    rows = []
    for model_name in MODELS:
        for seed in SEEDS:
            cv = StratifiedGroupKFold(n_splits=4, shuffle=True, random_state=seed)
            for fold, (train_idx, valid_idx) in enumerate(cv.split(x, y, groups), start=1):
                train_groups = set(groups[train_idx])
                valid_groups = set(groups[valid_idx])
                base_train = base.event_group.astype(str).isin(train_groups).to_numpy()
                base_valid = base.event_group.astype(str).isin(valid_groups).to_numpy()
                augmented_train = combined.event_group.astype(str).isin(train_groups).to_numpy()
                base_model = make_model(model_name).fit(base.loc[base_train, "description"].astype(str).to_numpy(),
                                                        base.loc[base_train, "label_category"].astype(str).to_numpy())
                augmented_model = make_model(model_name).fit(combined.loc[augmented_train, "description"].astype(str).to_numpy(),
                                                             combined.loc[augmented_train, "label_category"].astype(str).to_numpy())
                eval_sets = {
                    "current_prompt_validation": (base.loc[base_valid, "description"].astype(str).to_numpy(),
                                                   base.loc[base_valid, "label_category"].astype(str).to_numpy()),
                    "sunshine_description_validation": (added.loc[added.event_group.astype(str).isin(valid_groups), "description"].astype(str).to_numpy(),
                                                         added.loc[added.event_group.astype(str).isin(valid_groups), "label_category"].astype(str).to_numpy()),
                }
                for eval_domain, (x_eval, y_eval) in eval_sets.items():
                    if not len(y_eval):
                        continue
                    for version, model in (("baseline", base_model), ("plus_sunshine", augmented_model)):
                        rows.append({"model": model_name, "seed": seed, "fold": fold, "version": version,
                                     "eval_domain": eval_domain, "n_eval": len(y_eval), **metrics(model, x_eval, y_eval)})
        print("finished", model_name, flush=True)

    REPORTS.mkdir(parents=True, exist_ok=True)
    folds = pd.DataFrame(rows)
    folds.to_csv(REPORTS / "sunshine_augmentation_paired_cv_folds.csv", index=False, encoding="utf-8-sig")
    means = folds.groupby(["model", "eval_domain", "version"], as_index=False)[["accuracy", "macro_f1", "weighted_f1", "top2_accuracy"]].mean()
    pivot = means.pivot(index=["model", "eval_domain"], columns="version")
    summary = []
    for name in MODELS:
        for eval_domain in means.eval_domain.unique():
            row = {"model": name, "eval_domain": eval_domain, "n_train_base": len(base), "n_added": len(added), "n_train_combined": len(combined)}
            for metric in ("accuracy", "macro_f1", "weighted_f1", "top2_accuracy"):
                old = float(pivot.loc[(name, eval_domain), (metric, "baseline")])
                new = float(pivot.loc[(name, eval_domain), (metric, "plus_sunshine")])
                row[f"{metric}_baseline"] = old
                row[f"{metric}_plus_sunshine"] = new
                row[f"{metric}_delta"] = new - old
            summary.append(row)
    summary_df = pd.DataFrame(summary)
    summary_df.to_csv(REPORTS / "sunshine_augmentation_paired_cv_summary.csv", index=False, encoding="utf-8-sig")
    (REPORTS / "sunshine_augmentation_paired_cv_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

    # One held-out sanity check, kept fully out of all fit folds and excluded by the importer.
    heldout = pd.read_csv(HELDOUT_PATH).fillna("")
    hx = heldout.description.astype(str).to_numpy()
    hy = heldout.gold_category.astype(str).to_numpy()
    heldout_rows = []
    for name in MODELS:
        old = make_model(name).fit(base.description.astype(str).to_numpy(), base.label_category.astype(str).to_numpy())
        new = make_model(name).fit(combined.description.astype(str).to_numpy(), combined.label_category.astype(str).to_numpy())
        for version, model in (("baseline", old), ("plus_sunshine", new)):
            heldout_rows.append({"model": name, "version": version, "n_test": len(hy), **metrics(model, hx, hy)})
    pd.DataFrame(heldout_rows).to_csv(REPORTS / "sunshine_augmentation_heldout18.csv", index=False, encoding="utf-8-sig")
    print("saved paired CV and heldout reports", flush=True)


if __name__ == "__main__":
    main()
