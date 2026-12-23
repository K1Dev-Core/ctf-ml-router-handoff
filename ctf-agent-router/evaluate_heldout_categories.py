"""Compare the production ComplementNB and KNN candidate on the same held-out 18 prompts."""

from __future__ import annotations

import csv
import json
from pathlib import Path

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics import accuracy_score, f1_score
from sklearn.neighbors import KNeighborsClassifier
from sklearn.pipeline import FeatureUnion, Pipeline

from train_tool_router import make_category_model

ROOT = Path(__file__).parent
DATA = ROOT / "data"
REPORTS = ROOT / "reports"
CATEGORIES = ("crypto", "forensics", "misc", "pwn", "rev", "web")


def make_knn_model() -> Pipeline:
    """Use the same word/character TF-IDF feature setup as the current classifier."""
    return Pipeline([
        ("features", FeatureUnion([
            ("word", TfidfVectorizer(ngram_range=(1, 2), min_df=1, max_features=8000,
                                      sublinear_tf=True, strip_accents="unicode")),
            ("char", TfidfVectorizer(analyzer="char", ngram_range=(3, 5), min_df=1,
                                      max_features=8000, sublinear_tf=True)),
        ])),
        ("classifier", KNeighborsClassifier(n_neighbors=5, weights="distance", metric="cosine",
                                            algorithm="brute", n_jobs=-1)),
    ])


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def score_model(name: str, model: Pipeline, x_train: list[str], y_train: list[str],
                x_test: list[str], y_test: list[str]) -> tuple[dict, list[str], list[list[str]]]:
    model.fit(x_train, y_train)
    predictions = model.predict(x_test).tolist()
    raw = np.asarray(model.predict_proba(x_test))
    classes = list(model.named_steps["classifier"].classes_)
    order = np.argsort(raw, axis=1)[:, ::-1]
    top2 = [[classes[index] for index in row[:2]] for row in order]
    metrics = {
        "model": name,
        "accuracy": float(accuracy_score(y_test, predictions)),
        "macro_f1": float(f1_score(y_test, predictions, labels=CATEGORIES,
                                   average="macro", zero_division=0)),
        "top2_accuracy": float(np.mean([gold in ranked for gold, ranked in zip(y_test, top2)])),
        "correct": int(sum(gold == pred for gold, pred in zip(y_test, predictions))),
        "test_rows": len(y_test),
    }
    return metrics, predictions, top2


def main() -> None:
    training = read_jsonl(DATA / "ctf42_challenge_sample.jsonl")
    testing = read_jsonl(DATA / "unseen_challenge_test.jsonl")
    training = [row for row in training if row.get("pre_solve_text", "").strip()
                and row.get("category_label")]
    x_train = [row["pre_solve_text"] for row in training]
    y_train = [row["category_label"] for row in training]
    x_test = [row["description"] for row in testing]
    y_test = [row["gold_category"] for row in testing]

    models = (
        ("ComplementNB", make_category_model()),
        ("KNN cosine", make_knn_model()),
    )
    results = {}
    predictions = {}
    for name, model in models:
        metrics, predicted, top2 = score_model(name, model, x_train, y_train, x_test, y_test)
        results[name] = metrics
        predictions[name] = (predicted, top2)

    REPORTS.mkdir(parents=True, exist_ok=True)
    out_csv = REPORTS / "heldout_category_model_comparison_18.csv"
    with out_csv.open("w", encoding="utf-8-sig", newline="") as stream:
        fields = ["source_id", "source_url", "gold_category", "predicted_complementnb",
                  "correct_complementnb", "top2_complementnb", "predicted_knn_cosine",
                  "correct_knn_cosine", "top2_knn_cosine"]
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        cn, knn = predictions["ComplementNB"], predictions["KNN cosine"]
        for i, row in enumerate(testing):
            writer.writerow({
                "source_id": row["source_id"], "source_url": row["source_url"],
                "gold_category": y_test[i], "predicted_complementnb": cn[0][i],
                "correct_complementnb": y_test[i] == cn[0][i],
                "top2_complementnb": json.dumps(cn[1][i], ensure_ascii=False),
                "predicted_knn_cosine": knn[0][i],
                "correct_knn_cosine": y_test[i] == knn[0][i],
                "top2_knn_cosine": json.dumps(knn[1][i], ensure_ascii=False),
            })

    report = {
        "protocol": "No category supplied; both models fit on the same sanitized 1,200-row training set and evaluated on the same 18 held-out prompts.",
        "training_rows": len(training), "heldout_rows": len(testing),
        "models": results,
        "interpretation": "KNN is a candidate, not a production replacement. The held-out set has only 18 prompts.",
    }
    (REPORTS / "heldout_category_model_comparison_18.json").write_text(
        json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
    print(f"Wrote {out_csv}")


if __name__ == "__main__":
    main()
