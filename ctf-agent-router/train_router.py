"""Train leakage-aware baselines for recommending a CTF tool family."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pandas as pd
from sklearn.dummy import DummyClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics import accuracy_score, classification_report, f1_score, top_k_accuracy_score
from sklearn.pipeline import FeatureUnion, Pipeline
from sklearn.preprocessing import FunctionTransformer
from sklearn.svm import LinearSVC


ROOT = Path(__file__).parent
CATALOG = ROOT / "data" / "nyu_catalog.json"
ARTIFACT_FEATURES = ROOT / "data" / "nyu_artifact_features.json"
REPORTS = ROOT / "reports"
CLASSES = ["crypto", "forensics", "misc", "pwn", "rev", "web"]


def filename_evidence(files: list[str]) -> str:
    """Use artifact extensions only, excluding challenge names and directory paths."""
    extensions = []
    for item in files:
        name = Path(str(item)).name.lower()
        suffix = Path(name).suffix.lstrip(".")
        if suffix:
            extensions.append(suffix)
        else:
            extensions.append("extensionless")
    return " ".join(f"fileext_{suffix}" for suffix in extensions)


def build_inputs(frame: pd.DataFrame, artifact_features: dict | None = None) -> pd.Series:
    descriptions = frame["description"].fillna("").astype(str)
    extensions = frame["files"].apply(filename_evidence)
    artifact_text = []
    for challenge_id in frame["id"]:
        summaries = (artifact_features or {}).get(challenge_id, [])
        tokens = []
        for item in summaries:
            tokens.extend([
                f"magic_{item.get('magic', 'unknown')}",
                f"fileext_{item.get('extension', 'none')}",
                f"entropy_{int(float(item.get('entropy', 0)))}",
                f"printable_{int(float(item.get('printable_ratio', 0)) * 4)}",
                f"size_{int(float(item.get('size_observed', 0)) > 65536)}",
                f"truncated_{int(bool(item.get('truncated', False)))}",
            ])
        artifact_text.append(" ".join(tokens))
    return descriptions + "\n" + extensions + "\n" + pd.Series(artifact_text, index=frame.index)


def main() -> None:
    records = json.loads(CATALOG.read_text(encoding="utf-8"))
    artifact_features = json.loads(ARTIFACT_FEATURES.read_text(encoding="utf-8")) if ARTIFACT_FEATURES.exists() else {}
    frame = pd.DataFrame(row for row in records if not row["fetch_error"])
    train = frame[frame.split == "development"].copy()
    test = frame[frame.split == "test"].copy()
    if train.empty or test.empty:
        raise RuntimeError("Need non-empty development and test splits")

    x_train = build_inputs(train, artifact_features)
    x_test = build_inputs(test, artifact_features)
    y_train = train.category
    y_test = test.category

    dummy = DummyClassifier(strategy="most_frequent").fit(x_train.to_frame(), y_train)
    dummy_pred = dummy.predict(x_test.to_frame())

    model = Pipeline([
        ("features", FeatureUnion([
            ("word", TfidfVectorizer(ngram_range=(1, 2), min_df=1, max_features=6000,
                                      sublinear_tf=True, strip_accents="unicode")),
            ("char", TfidfVectorizer(analyzer="char", ngram_range=(3, 5), min_df=1,
                                     max_features=6000, sublinear_tf=True)),
        ])),
        ("classifier", LinearSVC(class_weight="balanced", C=0.5, random_state=42)),
    ])
    model.fit(x_train, y_train)
    predictions = model.predict(x_test)
    scores = model.decision_function(x_test)

    def emit(name: str, pred, score=None) -> dict:
        result = {
            "model": name,
            "accuracy": accuracy_score(y_test, pred),
            "macro_f1": f1_score(y_test, pred, average="macro", labels=CLASSES, zero_division=0),
            "weighted_f1": f1_score(y_test, pred, average="weighted", labels=CLASSES, zero_division=0),
            "n_train": len(train),
            "n_test": len(test),
        }
        if score is not None:
            result["top2_accuracy"] = top_k_accuracy_score(y_test, score, k=2, labels=CLASSES)
        print(f"\n{name}: acc={result['accuracy']:.3f}, macro-F1={result['macro_f1']:.3f}, "
              f"weighted-F1={result['weighted_f1']:.3f}" +
              (f", top-2={result['top2_accuracy']:.3f}" if score is not None else ""))
        print(classification_report(y_test, pred, labels=CLASSES, zero_division=0, digits=3))
        return result

    results = [emit("majority", dummy_pred), emit("description + file metadata TF-IDF LinearSVC", predictions, scores)]
    REPORTS.mkdir(parents=True, exist_ok=True)
    (REPORTS / "baseline_metrics.json").write_text(json.dumps(results, indent=2), encoding="utf-8")

    output = test[["id", "category", "description", "files"]].copy()
    output["predicted_category"] = predictions
    output["top2_categories"] = [
        [CLASSES[i] for i in row.argsort()[-2:][::-1]] for row in scores
    ]
    output.to_json(REPORTS / "test_predictions.json", orient="records", indent=2, force_ascii=False)
    print(f"\nWrote reports to {REPORTS}")


if __name__ == "__main__":
    main()
