from __future__ import annotations

from typing import Any, Iterable

import numpy as np

from ..models import Movie
from .movie_service import _json_list


def movie_embedding_text(movie: Movie | dict[str, Any]) -> str:
    """Build the stable text representation used for movie embeddings."""
    value = movie if isinstance(movie, dict) else movie.__dict__
    fields = [
        value.get("title"),
        value.get("overview"),
        value.get("director"),
        ", ".join(_json_list(value.get("genres"))),
        ", ".join(_json_list(value.get("cast"))),
        ", ".join(_json_list(value.get("writer"))),
    ]
    return " | ".join(str(field).strip() for field in fields if field and str(field).strip())


def generate_embeddings(model: Any, texts: Iterable[str]) -> np.ndarray:
    """Generate normalized float32 embeddings for a sequence of texts."""
    values = list(texts)
    if not values:
        return np.empty((0, 0), dtype=np.float32)
    embeddings = model.encode(values, normalize_embeddings=True)
    result = np.asarray(embeddings, dtype=np.float32)
    if result.ndim != 2 or result.shape[0] != len(values):
        raise ValueError("Embedding model returned an invalid shape")
    return result
