from __future__ import annotations

import math
from collections.abc import Iterable


def precision_at_k(recommended: Iterable[int], relevant: set[int], k: int) -> float:
    if k <= 0:
        return 0.0
    items = list(recommended)[:k]
    return sum(item in relevant for item in items) / len(items) if items else 0.0


def recall_at_k(recommended: Iterable[int], relevant: set[int], k: int) -> float:
    if k <= 0 or not relevant:
        return 0.0
    return sum(item in relevant for item in list(recommended)[:k]) / len(relevant)


def ndcg_at_k(recommended: Iterable[int], relevant: set[int], k: int) -> float:
    if k <= 0:
        return 0.0
    items = list(recommended)[:k]
    dcg = sum((1.0 / math.log2(index + 2)) for index, item in enumerate(items) if item in relevant)
    ideal_hits = min(len(relevant), k)
    idcg = sum(1.0 / math.log2(index + 2) for index in range(ideal_hits))
    return dcg / idcg if idcg else 0.0


def rmse(predictions: Iterable[tuple[float, float]]) -> float:
    pairs = list(predictions)
    if not pairs:
        return 0.0
    return math.sqrt(sum((actual - predicted) ** 2 for predicted, actual in pairs) / len(pairs))
