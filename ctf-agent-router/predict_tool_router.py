"""Rank CTF analysis tool families from a player-visible prompt and category."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import joblib
import numpy as np
from scipy.special import expit

ROOT = Path(__file__).parent
MODEL = ROOT / "models" / "tool_router.joblib"


def rank(package: dict, challenge: dict, top_k: int = 3) -> dict:
    description = str(challenge.get("description", ""))
    category = str(challenge.get("category", "")).strip().lower()
    if not description.strip():
        raise ValueError("Input JSON must include a non-empty description")

    category_source = "visible"
    if not category:
        category = str(package["category_classifier"].predict([description])[0])
        category_source = "predicted"
    text = f"visible_category_{category}\n{description}"
    model = package["category_model"]
    prior = np.asarray(package["category_prior"].get(category, package["global_prior"]), dtype=float)
    scores = expit(np.asarray(model.decision_function([text]))[0])
    alpha = package["hybrid_alpha"]
    scores = (prior + alpha * scores) / (1 + alpha)
    mode = f"category-assisted hybrid ({category_source} category: {category})"

    order = np.argsort(scores)[::-1][:top_k]
    return {
        "model_version": package["model_version"],
        "mode": mode,
        "category_used": category,
        "recommendations": [
            {"rank": rank, "tool_family": package["families"][idx], "ranking_score": round(float(scores[idx]), 4)}
            for rank, idx in enumerate(order, 1)
        ],
        "score_note": "Ranking scores are not calibrated probabilities. Labels are weak technique-to-tool-family proxies.",
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("input", type=Path, help="JSON with description and optional visible category")
    parser.add_argument("--top-k", type=int, default=3)
    args = parser.parse_args()
    package = joblib.load(MODEL)
    challenge = json.loads(args.input.read_text(encoding="utf-8"))
    print(json.dumps(rank(package, challenge, max(1, min(args.top_k, len(package["families"])))),
                     indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
