from __future__ import annotations

import pytest

from app.evaluation import baseline_cases, evaluate_rankings
from app.services.recommendation_metrics import ndcg_at_k, precision_at_k, recall_at_k


def test_metrics_handle_empty_and_invalid_k_inputs():
    assert precision_at_k([1, 2], {1}, 0) == 0.0
    assert recall_at_k([1, 2], {1}, 0) == 0.0
    assert ndcg_at_k([1, 2], {1}, 0) == 0.0
    assert evaluate_rankings([]) == {"cases": 0, "k": 10, "precision_at_k": 0.0, "recall_at_k": 0.0, "ndcg_at_k": 0.0}
    with pytest.raises(ValueError):
        evaluate_rankings([], k=0)


def test_evaluation_is_deterministic_and_returns_all_metrics():
    first = evaluate_rankings(baseline_cases(), k=5)
    second = evaluate_rankings(baseline_cases(), k=5)

    assert first == second
    assert first["cases"] == 3
    assert 0 < first["precision_at_k"] < 1
    assert 0 < first["recall_at_k"] <= 1
    assert 0 < first["ndcg_at_k"] < 1
