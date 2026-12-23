"""Fit final multi-label tool-family rankers on ctf42 weak technique labels."""

from __future__ import annotations

import json
import re
from collections import defaultdict
from pathlib import Path

import joblib
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.multiclass import OneVsRestClassifier
from sklearn.naive_bayes import ComplementNB
from sklearn.pipeline import FeatureUnion, Pipeline

ROOT = Path(__file__).parent
DATA = ROOT / "data"
MODEL_DIR = ROOT / "models"
FLAG_LIKE = re.compile(r"(?i)(?:flag|ctf|picoctf)\s*\{[^\s}]{3,}\}")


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


def make_category_model() -> Pipeline:
    return Pipeline([
        ("features", FeatureUnion([
            ("word", TfidfVectorizer(ngram_range=(1, 2), min_df=1, max_features=8000,
                                      sublinear_tf=True, strip_accents="unicode")),
            ("char", TfidfVectorizer(analyzer="char", ngram_range=(3, 5), min_df=1,
                                      max_features=8000, sublinear_tf=True)),
        ])),
        ("classifier", ComplementNB(alpha=0.1)),
    ])


def main() -> None:
    records = [json.loads(line) for line in (DATA / "ctf42_challenge_sample.jsonl").read_text(encoding="utf-8").splitlines() if line]
    leaked = [r.get("source_id") for r in records if FLAG_LIKE.search(r.get("pre_solve_text", ""))]
    if leaked:
        raise ValueError(f"Answer-like text remains in pre-solve inputs; sanitize first: {leaked[:10]}")
    labels = [json.loads(line) for line in (DATA / "ctf42_tool_labels.jsonl").read_text(encoding="utf-8").splitlines() if line]
    category_rows = [r for r in records if r["pre_solve_text"].strip() and r.get("category_label")]
    label_by_id = {row["source_id"]: row for row in labels}
    rows = [r for r in records if r["source_id"] in label_by_id and r["pre_solve_text"].strip()]
    family_groups: dict[str, list[str]] = defaultdict(list)
    for row in rows:
        for family in label_by_id[row["source_id"]]["weak_tool_families"]:
            family_groups[family].append(row["event_group"])
    families = sorted(f for f, groups in family_groups.items()
                      if len(groups) >= 8 and len(set(groups)) >= 6)
    rows = [r for r in rows if set(label_by_id[r["source_id"]]["weak_tool_families"]) & set(families)]
    y = np.zeros((len(rows), len(families)), dtype=int)
    for i, row in enumerate(rows):
        for family in label_by_id[row["source_id"]]["weak_tool_families"]:
            if family in families:
                y[i, families.index(family)] = 1

    text_x = [row["pre_solve_text"] for row in rows]
    category_x = [f"visible_category_{row['category_label']}\n{row['pre_solve_text']}" for row in rows]
    text_model = make_model().fit(text_x, y)
    category_model = make_model().fit(category_x, y)
    # Category prediction is also the no-category fallback at inference. Train
    # it on every usable prompt, not only the much smaller weak-label subset.
    category_classifier = make_category_model().fit(
        [row["pre_solve_text"] for row in category_rows],
        [row["category_label"] for row in category_rows],
    )

    global_prior = y.mean(axis=0)
    by_category = {}
    categories = [row["category_label"] for row in rows]
    for category in sorted(set(categories)):
        indices = [i for i, value in enumerate(categories) if value == category]
        by_category[category] = y[indices].mean(axis=0)

    package = {
        "model_version": "0.4.0",
        "label_note": "Weak tool-family proxies mapped from ctf42 technique tags; not observed first-action labels.",
        "training_source": "ctf42 metadata API; writeup bodies excluded",
        "n_training_examples": len(rows),
        "n_category_examples": len(category_rows),
        "families": families,
        "positive_support": {f: int(y[:, j].sum()) for j, f in enumerate(families)},
        "text_model": text_model,
        "category_model": category_model,
        "category_classifier": category_classifier,
        "category_prior": by_category,
        "global_prior": global_prior,
        "hybrid_alpha": 1.0,
        "hybrid_selection_note": "v0.4 uses equal-weight category-prior/text blend (alpha=1.0) after grouped-CV comparison; Mix-02 held-out check showed no top-1/top-3 regression. File-content features and new specialist families remain unavailable.",
        "ranking_score_is_probability": False,
    }
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    dest = MODEL_DIR / "tool_router.joblib"
    joblib.dump(package, dest)
    print(f"Saved {dest}; examples={len(rows)}, families={families}")
    for family, count in package["positive_support"].items():
        print(f"  {family}: {count}")


if __name__ == "__main__":
    main()
