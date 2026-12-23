"""Ablate category prior vs text reranking on grouped CTF folds and CSD traces."""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path

import numpy as np
from scipy.special import expit
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import f1_score
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.multiclass import OneVsRestClassifier
from sklearn.pipeline import FeatureUnion, Pipeline

from evaluate_csd_transfer import map_category
from train_router import CLASSES

ROOT = Path(__file__).parent


def model() -> Pipeline:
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


def family_support(data, labels):
    label_by_id = {r["source_id"]: r for r in labels}
    pool = [r for r in data if r["source_id"] in label_by_id and label_by_id[r["source_id"]]["weak_tool_families"] and r["pre_solve_text"].strip()]
    groups_by_family = defaultdict(list)
    for row in pool:
        for family in label_by_id[row["source_id"]]["weak_tool_families"]:
            groups_by_family[family].append(row["event_group"])
    families = sorted(f for f, groups in groups_by_family.items() if len(groups) >= 8 and len(set(groups)) >= 6)
    pool = [r for r in pool if set(label_by_id[r["source_id"]]["weak_tool_families"]) & set(families)]
    return pool, label_by_id, families


def make_y(rows, labels, families):
    y = np.zeros((len(rows), len(families)), dtype=int)
    for i, row in enumerate(rows):
        for family in labels[row["source_id"]]["weak_tool_families"]:
            if family in families: y[i, families.index(family)] = 1
    return y


def ranks(scores, y):
    r3, p3, r1 = [], [], []
    for score, true in zip(scores, y):
        order = np.argsort(score)[::-1]
        actual = set(np.flatnonzero(true))
        overlap = len(set(order[:3]) & actual)
        r3.append(overlap / max(1, len(actual)))
        p3.append(overlap / 3)
        r1.append(int(order[0] in actual))
    return {"recall_at_3": float(np.mean(r3)), "precision_at_3": float(np.mean(p3)), "hit_at_1": float(np.mean(r1))}


def category_prior(y_train, cats_train, cats_test):
    glob = y_train.mean(axis=0)
    by_category = {}
    for category in set(cats_train):
        idx = np.flatnonzero(cats_train == category)
        by_category[category] = y_train[idx].mean(axis=0)
    return np.array([by_category.get(cat, glob) for cat in cats_test])


def main() -> None:
    base = ROOT / "data"
    data = [json.loads(l) for l in (base / "ctf42_challenge_sample.jsonl").read_text(encoding="utf-8").splitlines() if l]
    labels = [json.loads(l) for l in (base / "ctf42_tool_labels.jsonl").read_text(encoding="utf-8").splitlines() if l]
    rows, label_by_id, families = family_support(data, labels)
    y = make_y(rows, label_by_id, families)
    cats = np.array([r["category_label"] for r in rows]); groups = np.array([r["event_group"] for r in rows])
    texts = np.array([f"visible_category_{r['category_label']}\n{r['pre_solve_text']}" for r in rows], dtype=object)
    alpha_results = {str(alpha): [] for alpha in (0.0, 0.25, 0.5, 1.0)}
    for seed in (13, 29, 47, 61, 79):
        cv = StratifiedGroupKFold(n_splits=4, shuffle=True, random_state=seed)
        for tr, va in cv.split(texts, cats, groups):
            clf = model().fit(texts[tr].tolist(), y[tr])
            model_scores = expit(np.asarray(clf.decision_function(texts[va].tolist())))
            prior = category_prior(y[tr], cats[tr], cats[va])
            for alpha in (0.0, 0.25, 0.5, 1.0):
                alpha_results[str(alpha)].append(ranks(prior + alpha * model_scores, y[va]))

    cv_summary = {alpha: {metric: {"mean": float(np.mean([fold[metric] for fold in folds])),
                                   "std": float(np.std([fold[metric] for fold in folds]))}
                          for metric in folds[0]} for alpha, folds in alpha_results.items()}

    csd = [json.loads(l) for l in (base / "csd_ctf_examples.jsonl").read_text(encoding="utf-8").splitlines() if l]
    csd_rows = []
    for row in csd:
        category = map_category(row["category_label"])
        actual = sorted(set(row["tool_labels"]) & set(families))
        if category in CLASSES and actual: csd_rows.append((row, category, actual))
    final_clf = model().fit(texts.tolist(), y)
    csd_text = [f"visible_category_{cat}\n{row['pre_solve_text']}" for row, cat, _ in csd_rows]
    csd_scores = expit(np.asarray(final_clf.decision_function(csd_text)))
    csd_y = np.zeros((len(csd_rows), len(families)), dtype=int)
    csd_cats = np.array([cat for _, cat, _ in csd_rows])
    for i, (_, _, actual) in enumerate(csd_rows):
        for family in actual: csd_y[i, families.index(family)] = 1
    full_prior = category_prior(y, cats, csd_cats)
    external = {str(alpha): ranks(full_prior + alpha * csd_scores, csd_y) for alpha in (0.0, 0.25, 0.5, 1.0)}
    result = {"n_ctf42_labeled":len(rows),"n_csd_external":len(csd_rows),"families":families,
              "protocol":"5x 4-fold event-year grouped CV; alpha blends category-frequency prior with sigmoid(OneVsRest logistic score)",
              "grouped_cv":cv_summary,"cc_by_csd_external":external}
    out = ROOT / "reports" / "hybrid_ranker_results.json"
    out.write_text(json.dumps(result,indent=2),encoding="utf-8")
    print(json.dumps(result,indent=2))
    print("Saved",out)


if __name__ == "__main__":
    main()
