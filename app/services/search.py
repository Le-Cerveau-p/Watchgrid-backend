from __future__ import annotations

from typing import Any

import numpy as np
from sqlalchemy import String, case, cast, func, select
from sqlalchemy.orm import Session

from ..models import Movie, SearchHistory
from .artifact_store import ArtifactStore
from .movie_service import MovieService, movie_to_dict


class SearchService:
    def __init__(self, db: Session, artifacts: ArtifactStore):
        self.db = db
        self.artifacts = artifacts
        self.movie_service = MovieService(db)

    def _record(self, user_id: str | None, query: str, search_type: str) -> None:
        self.db.add(SearchHistory(user_id=user_id, query=query, search_type=search_type))

    def _paginate_movies(self, movies: list[Movie], limit: int, offset: int) -> tuple[list[Movie], int]:
        total = len(movies)
        return movies[offset : offset + limit], total

    def title_search(self, query: str, limit: int = 20, offset: int = 0, user_id: str | None = None) -> tuple[list[dict[str, Any]], int]:
        needle = query.strip().lower()
        q = f"%{needle}%"
        prefix_rank = case((func.lower(Movie.title).like(f"{needle}%"), 0), else_=1)
        stmt = select(Movie).where(func.lower(Movie.title).like(q)).order_by(prefix_rank, func.lower(Movie.title))
        movies = self.db.scalars(stmt).all()
        if user_id:
            self._record(user_id, query, "title")
        page, total = self._paginate_movies(movies, limit, offset)
        return [movie_to_dict(movie, include_internal=True) for movie in page], total

    def genre_search(self, query: str, limit: int = 20, offset: int = 0, user_id: str | None = None) -> tuple[list[dict[str, Any]], int]:
        needle = query.lower()
        stmt = select(Movie).where(func.lower(cast(Movie.genres, String)).like(f"%{needle}%")).order_by(Movie.vote_average.desc())
        movies = self.db.scalars(stmt).all()
        if user_id:
            self._record(user_id, query, "genre")
        page, total = self._paginate_movies(movies, limit, offset)
        return [movie_to_dict(movie, include_internal=True) for movie in page], total

    def director_search(self, query: str, limit: int = 20, offset: int = 0, user_id: str | None = None) -> tuple[list[dict[str, Any]], int]:
        needle = query.lower()
        stmt = select(Movie).where(func.lower(Movie.director).like(f"%{needle}%")).order_by(Movie.vote_average.desc())
        movies = self.db.scalars(stmt).all()
        if user_id:
            self._record(user_id, query, "director")
        page, total = self._paginate_movies(movies, limit, offset)
        return [movie_to_dict(movie, include_internal=True) for movie in page], total

    def cast_search(self, query: str, limit: int = 20, offset: int = 0, user_id: str | None = None) -> tuple[list[dict[str, Any]], int]:
        needle = query.lower()
        stmt = select(Movie).where(func.lower(cast(Movie.cast, String)).like(f"%{needle}%")).order_by(Movie.vote_average.desc())
        movies = self.db.scalars(stmt).all()
        if user_id:
            self._record(user_id, query, "cast")
        page, total = self._paginate_movies(movies, limit, offset)
        return [movie_to_dict(movie, include_internal=True) for movie in page], total

    def semantic_search(self, query: str, limit: int = 20, offset: int = 0, user_id: str | None = None) -> tuple[list[dict[str, Any]], int]:
        query = query.strip()
        if not query:
            return [], 0
        limit = min(max(limit, 1), 100)
        offset = max(offset, 0)
        if self.artifacts.semantic_model is None:
            raise RuntimeError("SentenceTransformer model is not available")

        query_embedding = self.artifacts.semantic_model.encode([query], normalize_embeddings=True)
        scores, indices = self.artifacts.faiss_index.search(np.asarray(query_embedding, dtype=np.float32), limit + offset)

        rows: list[dict[str, Any]] = []
        seen_movie_ids: set[int] = set()
        for score, idx in zip(scores[0], indices[0], strict=False):
            if idx < 0:
                continue
            movie = self.db.scalar(select(Movie).where(Movie.embedding_row == int(idx)))
            if movie is None or movie.id in seen_movie_ids:
                continue
            seen_movie_ids.add(movie.id)
            rows.append(
                {
                    **movie_to_dict(movie),
                    "similarity_score": float(score),
                    "search_type": "semantic",
                }
            )

        if user_id:
            self._record(user_id, query, "semantic")
        page = rows[offset : offset + limit]
        return page, len(rows)

    def general_search(
        self,
        query: str,
        limit: int = 20,
        offset: int = 0,
        user_id: str | None = None,
    ) -> tuple[list[dict[str, Any]], int]:
        needle = query.strip().lower()
        prefix_rank = case((func.lower(Movie.title).like(f"{needle}%"), 0), else_=1)
        candidates = self.db.scalars(
            select(Movie)
            .where(
                func.lower(Movie.title).like(f"%{needle}%"),
            )
            .order_by(prefix_rank, func.lower(Movie.title))
        ).all()
        if user_id:
            self._record(user_id, query, "general")
        page, total = self._paginate_movies(candidates, limit, offset)
        return [movie_to_dict(movie) for movie in page], total
