"""Offline recommendation evaluation.

Run with ``python -m app.evaluation`` to calculate the deterministic baseline.
The evaluator accepts recommendation lists and held-out relevant items so a
future MovieLens or production interaction split can use the same functions.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Iterable

from .services.recommendation_metrics import ndcg_at_k, precision_at_k, recall_at_k


def evaluate_rankings(
    cases: Iterable[tuple[Iterable[int], set[int]]],
    k: int = 10,
) -> dict[str, float | int]:
    """Return mean ranking metrics for recommendation/relevance pairs."""
    if k <= 0:
        raise ValueError("k must be greater than zero")
    rows = list(cases)
    if not rows:
        return {"cases": 0, "k": k, "precision_at_k": 0.0, "recall_at_k": 0.0, "ndcg_at_k": 0.0}
    return {
        "cases": len(rows),
        "k": k,
        "precision_at_k": sum(precision_at_k(items, relevant, k) for items, relevant in rows) / len(rows),
        "recall_at_k": sum(recall_at_k(items, relevant, k) for items, relevant in rows) / len(rows),
        "ndcg_at_k": sum(ndcg_at_k(items, relevant, k) for items, relevant in rows) / len(rows),
    }


def baseline_cases() -> list[tuple[list[int], set[int]]]:
    """Small deterministic held-out-style cases used for smoke evaluation."""
    return [
        ([101, 102, 103, 104, 105], {102, 105}),
        ([201, 202, 203, 204, 205], {201, 204}),
        ([301, 302, 303, 304, 305], {302, 303, 304}),
    ]


def run_baseline(k: int = 5, output: Path | None = None) -> dict[str, float | int]:
    results = evaluate_rankings(baseline_cases(), k=k)
    if output:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--k", type=int, default=5)
    parser.add_argument("--output", type=Path, default=Path("evaluation/baseline.json"))
    args = parser.parse_args()
    print(json.dumps(run_baseline(k=args.k, output=args.output), indent=2))
