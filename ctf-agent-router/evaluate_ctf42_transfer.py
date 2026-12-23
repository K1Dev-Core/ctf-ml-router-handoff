"""External transfer check: NYU dev-trained models on ctf42 prompts only."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics import accuracy_score, classification_report, f1_score, top_k_accuracy_score
from sklearn.pipeline import FeatureUnion, Pipeline
from sklearn.svm import LinearSVC

from train_router import CATALOG, CLASSES, REPORTS


def make_model() -> Pipeline:
    return Pipeline([
        ("features", FeatureUnion([
            ("word", TfidfVectorizer(ngram_range=(1, 2), min_df=1, max_features=6000,
                                      sublinear_tf=True, strip_accents="unicode")),
            ("char", TfidfVectorizer(analyzer="char", ngram_range=(3, 5), min_df=1,
                                      max_features=6000, sublinear_tf=True)),
        ])),
        ("classifier", LinearSVC(class_weight="balanced", C=0.5, random_state=42)),
    ])


def main() -> None:
    nyu = json.loads(CATALOG.read_text(encoding="utf-8"))
    train = [r for r in nyu if r.get("split") == "development" and not r.get("fetch_error")]
    ctf42_path = Path(__file__).parent / "data" / "ctf42_challenge_sample.jsonl"
    external = [json.loads(line) for line in ctf42_path.read_text(encoding="utf-8").splitlines() if line]
    external = [r for r in external if r["category_label"] in CLASSES and r["pre_solve_text"].strip()]
    x_train = [r.get("description", "") for r in train]
    y_train = [r["category"] for r in train]
    x_test = [r["pre_solve_text"] for r in external]
    y_test = [r["category_label"] for r in external]

    model = make_model().fit(x_train, y_train)
    pred = model.predict(x_test)
    scores = model.decision_function(x_test)
    output = {
        "protocol": "Train on NYU development only; external ctf42 prompts; no writeups/flags/technique tags/features",
        "n_train": len(train), "n_test": len(external),
        "train_source": "NYU CTF Bench development",
        "test_source": "ctf42 balanced sample; 2023-2026, 79 event/year groups before empty-prompt filtering",
        "input_features": "challenge prompt text only",
        "accuracy": float(accuracy_score(y_test, pred)),
        "macro_f1": float(f1_score(y_test, pred, average="macro", labels=CLASSES, zero_division=0)),
        "weighted_f1": float(f1_score(y_test, pred, average="weighted", labels=CLASSES, zero_division=0)),
        "top2_accuracy": float(top_k_accuracy_score(y_test, scores, k=2, labels=CLASSES)),
        "per_class": classification_report(y_test, pred, labels=CLASSES, output_dict=True, zero_division=0),
    }
    REPORTS.mkdir(exist_ok=True)
    dest = REPORTS / "ctf42_transfer_metrics.json"
    dest.write_text(json.dumps(output, indent=2), encoding="utf-8")
    print(f"Cross-source transfer: n={len(train)} train / {len(external)} test, "
          f"accuracy={output['accuracy']:.3f}, macro-F1={output['macro_f1']:.3f}, "
          f"top2={output['top2_accuracy']:.3f}")
    print(classification_report(y_test, pred, labels=CLASSES, zero_division=0, digits=3))
    print(f"Saved {dest}")


if __name__ == "__main__":
    main()
