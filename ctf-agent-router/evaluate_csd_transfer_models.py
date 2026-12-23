"""Exploratory source-held-out check for selected text models on CC BY CSD."""

from __future__ import annotations

import json
import re
from pathlib import Path

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics import accuracy_score, f1_score
from sklearn.naive_bayes import ComplementNB
from sklearn.pipeline import FeatureUnion, Pipeline
from sklearn.svm import LinearSVC

ROOT = Path(__file__).parent
CLASSES = ("crypto", "forensics", "misc", "pwn", "rev", "web")


def map_category(raw: str) -> str | None:
    value = raw.lower()
    hits = set()
    if re.search(r"\bpwn\b|binex|binary exploitation", value): hits.add("pwn")
    if re.search(r"reverse|\brev\b", value): hits.add("rev")
    if "crypto" in value or "cipher" in value: hits.add("crypto")
    if "web" in value: hits.add("web")
    if "forensic" in value or "steg" in value: hits.add("forensics")
    if len(hits) > 1: return None
    if hits: return next(iter(hits))
    if any(term in value for term in ("misc", "osint", "programming", "password", "pwd", "google")):
        return "misc"
    return None


def vectorizer() -> FeatureUnion:
    return FeatureUnion([
        ("word", TfidfVectorizer(ngram_range=(1, 2), min_df=1, max_features=8000,
                                  sublinear_tf=True, strip_accents="unicode")),
        ("char", TfidfVectorizer(analyzer="char", ngram_range=(3, 5), min_df=1,
                                  max_features=8000, sublinear_tf=True)),
    ])


def make_model(kind: str) -> Pipeline:
    classifier = (LinearSVC(class_weight="balanced", C=0.5, random_state=42)
                  if kind == "linearsvc_c05" else ComplementNB(alpha=0.1))
    return Pipeline([("features", vectorizer()), ("classifier", classifier)])


def main() -> None:
    train = [json.loads(line) for line in (ROOT / "data" / "ctf42_challenge_sample.jsonl").read_text(encoding="utf-8").splitlines() if line]
    csd = [json.loads(line) for line in (ROOT / "data" / "csd_ctf_examples.jsonl").read_text(encoding="utf-8").splitlines() if line]
    csd = [row for row in csd if map_category(row["category_label"]) in CLASSES and row["pre_solve_text"].strip()]
    x_train = [row["pre_solve_text"] for row in train]
    y_train = [row["category_label"] for row in train]
    x_test = [row["pre_solve_text"] for row in csd]
    y_test = [map_category(row["category_label"]) for row in csd]
    results = []
    for kind in ("linearsvc_c05", "complement_nb_a01"):
        model = make_model(kind).fit(x_train, y_train)
        pred = model.predict(x_test)
        classifier = model.named_steps["classifier"]
        raw = (model.decision_function(x_test) if hasattr(classifier, "decision_function")
               else model.predict_proba(x_test))
        order = np.argsort(np.asarray(raw), axis=1)[:, -2:]
        classes = list(classifier.classes_)
        top2 = float(np.mean([y_test[i] in {classes[j] for j in order[i]} for i in range(len(y_test))]))
        row = {"model": kind, "n_train": len(train), "n_external": len(csd),
               "accuracy": float(accuracy_score(y_test, pred)),
               "macro_f1": float(f1_score(y_test, pred, labels=CLASSES, average="macro", zero_division=0)),
               "top2_accuracy": top2}
        results.append(row)
        print(row)
    out = ROOT / "reports" / "csd_transfer_model_comparison.json"
    out.write_text(json.dumps({"note": "Small exploratory CC BY CSD external set; not used for model selection.",
                               "results": results}, indent=2), encoding="utf-8")
    print(f"Saved {out}")


if __name__ == "__main__":
    main()
