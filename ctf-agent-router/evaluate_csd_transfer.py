"""Held-out-source category check on CC BY CSD challenges."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pandas as pd
from sklearn.dummy import DummyClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics import accuracy_score, classification_report, f1_score, top_k_accuracy_score
from sklearn.pipeline import FeatureUnion, Pipeline
from sklearn.svm import LinearSVC

from train_router import ARTIFACT_FEATURES, CATALOG, CLASSES, REPORTS, build_inputs

ROOT = Path(__file__).parent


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


def model() -> Pipeline:
    return Pipeline([
        ("features", FeatureUnion([
            ("word", TfidfVectorizer(ngram_range=(1, 2), min_df=1, max_features=6000,
                                      sublinear_tf=True, strip_accents="unicode")),
            ("char", TfidfVectorizer(analyzer="char", ngram_range=(3, 5), min_df=1,
                                      max_features=6000, sublinear_tf=True)),
        ])),
        ("classifier", LinearSVC(class_weight="balanced", C=0.5, random_state=42)),
    ])


def score(name: str, train: pd.DataFrame, y_train: list[str], test: pd.DataFrame,
          y_test: list[str], artifact_features: dict) -> dict:
    x_train = build_inputs(train, artifact_features)
    x_test = build_inputs(test, artifact_features)
    clf = model().fit(x_train, y_train)
    pred = clf.predict(x_test)
    raw_score = clf.decision_function(x_test)
    result = {
        "model": name, "n_train": len(train), "n_test": len(test),
        "accuracy": float(accuracy_score(y_test, pred)),
        "macro_f1": float(f1_score(y_test, pred, average="macro", labels=CLASSES, zero_division=0)),
        "weighted_f1": float(f1_score(y_test, pred, average="weighted", labels=CLASSES, zero_division=0)),
        "top2_accuracy": float(top_k_accuracy_score(y_test, raw_score, k=2, labels=CLASSES)),
        "per_class": classification_report(y_test, pred, labels=CLASSES, output_dict=True, zero_division=0),
    }
    print(f"{name}: acc={result['accuracy']:.3f} macroF1={result['macro_f1']:.3f} "
          f"weightedF1={result['weighted_f1']:.3f} top2={result['top2_accuracy']:.3f}")
    print(classification_report(y_test, pred, labels=CLASSES, zero_division=0, digits=3))
    return result


def main() -> None:
    catalog = json.loads(CATALOG.read_text(encoding="utf-8"))
    nyu_rows = [r for r in catalog if r.get("split") == "development" and not r.get("fetch_error")]
    nyu = pd.DataFrame({"id": [r["id"] for r in nyu_rows],
                        "description": [r["description"] for r in nyu_rows],
                        "files": [r["files"] for r in nyu_rows]})
    nyu_y = [r["category"] for r in nyu_rows]

    ctf42 = [json.loads(line) for line in (ROOT / "data" / "ctf42_challenge_sample.jsonl").read_text(encoding="utf-8").splitlines() if line]
    ctf42_rows = pd.DataFrame({"id": [f"ctf42-{r['source_id']}" for r in ctf42],
                               "description": [r["pre_solve_text"] for r in ctf42],
                               "files": [[] for _ in ctf42]})
    ctf42_y = [r["category_label"] for r in ctf42]

    csd_records = [json.loads(line) for line in (ROOT / "data" / "csd_ctf_examples.jsonl").read_text(encoding="utf-8").splitlines() if line]
    csd_records = [r for r in csd_records if map_category(r["category_label"]) in CLASSES]
    csd = pd.DataFrame({"id": [r["challenge_key_hash"] for r in csd_records],
                        "description": [r["pre_solve_text"] for r in csd_records],
                        "files": [[f"artifact.{ext}" for ext in r["file_extensions"]] for r in csd_records]})
    csd_y = [map_category(r["category_label"]) for r in csd_records]
    feature_map = json.loads(ARTIFACT_FEATURES.read_text(encoding="utf-8"))
    for r in csd_records:
        feature_map[r["challenge_key_hash"]] = r["artifact_features"]

    combined = pd.concat([nyu, ctf42_rows], ignore_index=True)
    combined_y = nyu_y + ctf42_y
    results = [
        score("NYU-dev only", nyu, nyu_y, csd, csd_y, feature_map),
        score("NYU-dev + ctf42 prompts", combined, combined_y, csd, csd_y, feature_map),
    ]
    output = REPORTS / "csd_transfer_metrics.json"
    output.write_text(json.dumps({"protocol":"CC BY CSD rounds held out as external source; category remapping documented in script",
                                  "mapped_csd_rows":len(csd),"results":results},indent=2),encoding="utf-8")
    print(f"Saved {output}")


if __name__ == "__main__":
    main()
