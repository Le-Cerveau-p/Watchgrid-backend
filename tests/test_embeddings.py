from __future__ import annotations

import numpy as np

from app.services.embeddings import generate_embeddings, movie_embedding_text
from app.services.search import SearchService

from test_api import create_movie


class FakeEmbeddingModel:
    def encode(self, texts, normalize_embeddings=True):
        return np.arange(len(texts) * 3, dtype=np.float32).reshape(len(texts), 3)


def test_movie_embedding_text_contains_metadata():
    text = movie_embedding_text(
        {
            "title": "Inception",
            "overview": "A dream thriller",
            "director": "Christopher Nolan",
            "genres": '["Sci-Fi", "Thriller"]',
            "cast": '["Leonardo DiCaprio"]',
            "writer": '["Christopher Nolan"]',
        }
    )

    assert "Inception" in text
    assert "A dream thriller" in text
    assert "Sci-Fi, Thriller" in text
    assert "Leonardo DiCaprio" in text


def test_generate_embeddings_returns_float32_matrix_and_handles_empty_input():
    embeddings = generate_embeddings(FakeEmbeddingModel(), ["one", "two"])

    assert embeddings.shape == (2, 3)
    assert embeddings.dtype == np.float32
    assert generate_embeddings(FakeEmbeddingModel(), []).shape == (0, 0)


def test_semantic_search_handles_empty_query_and_respects_limit(db):
    create_movie(db, title="Inception", embedding_row=0)
    create_movie(db, title="Interstellar", embedding_row=1)
    service = SearchService(db, type("Artifacts", (), {
        "semantic_model": FakeEmbeddingModel(),
        "faiss_index": type("Index", (), {
            "search": lambda self, vectors, k: (
                np.array([[0.9, 0.8][:k]], dtype=np.float32),
                np.array([[0, 1][:k]], dtype=np.int64),
            )
        })(),
    })())

    assert service.semantic_search("   ") == ([], 0)
    items, total = service.semantic_search("space", limit=1)

    assert total == 1
    assert len(items) == 1
    assert items[0]["title"] == "Inception"
