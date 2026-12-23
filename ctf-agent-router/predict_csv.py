"""Run the trained CTF router on a CSV of challenge descriptions."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import joblib
import numpy as np

from predict_tool_router import rank

ROOT = Path(__file__).parent
MODEL = ROOT / "models" / "tool_router.joblib"


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Predict challenge categories and rank tool families from a CSV."
    )
    parser.add_argument("--input", required=True, type=Path, help="CSV with description (or prompt) and optional category")
    parser.add_argument("--output", required=True, type=Path, help="Where to write prediction CSV")
    parser.add_argument("--top-k", type=int, default=3, help="Number of tool families to include (default: 3)")
    args = parser.parse_args()

    if not MODEL.exists():
        raise SystemExit(f"Model not found: {MODEL}. Run: python train_tool_router.py")
    if not args.input.exists():
        raise SystemExit(f"Input CSV not found: {args.input}")

    package = joblib.load(MODEL)
    known_categories = list(package["category_classifier"].named_steps["classifier"].classes_)
    top_k = max(1, min(args.top_k, len(package["families"])))
    output_rows = []

    with args.input.open("r", encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if not reader.fieldnames:
            raise SystemExit("Input CSV is empty or has no header row.")
        description_column = "description" if "description" in reader.fieldnames else "prompt" if "prompt" in reader.fieldnames else None
        if not description_column:
            raise SystemExit("Input CSV needs a 'description' or 'prompt' column.")

        for row_number, row in enumerate(reader, start=2):
            description = (row.get(description_column) or "").strip()
            if not description:
                raise SystemExit(f"Row {row_number} has an empty {description_column!r}.")
            category = (row.get("category") or "").strip().lower()
            if category and category not in known_categories:
                raise SystemExit(
                    f"Row {row_number} has unknown category {category!r}; use one of: {', '.join(known_categories)}"
                )

            prediction = rank(package, {"description": description, "category": category}, top_k=top_k)
            probabilities = package["category_classifier"].predict_proba([description])[0]
            order = np.argsort(probabilities)[::-1][:2]
            top2 = [known_categories[index] for index in order]

            result = {
                "source_id": row.get("source_id", ""),
                "input_description": description,
                "category_input": category,
                "category_source": "provided" if category else "predicted",
                "predicted_category": prediction["category_used"],
                "category_top2": json.dumps(top2, ensure_ascii=False),
            }
            for item in prediction["recommendations"]:
                rank_number = item["rank"]
                result[f"tool_family_{rank_number}"] = item["tool_family"]
                result[f"ranking_score_{rank_number}"] = item["ranking_score"]
            output_rows.append(result)

    if not output_rows:
        raise SystemExit("Input CSV has a header but no data rows.")

    args.output.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = list(output_rows[0])
    with args.output.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(output_rows)

    print(f"Predicted {len(output_rows)} rows -> {args.output.resolve()}")
    print("Tool ranking scores are ordering scores, not probabilities.")


if __name__ == "__main__":
    main()
