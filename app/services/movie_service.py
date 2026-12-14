from __future__ import annotations

import json
from datetime import date, datetime
from typing import Any

from sqlalchemy import Select, String, asc, case, cast, desc, func, select
from sqlalchemy.orm import Session

from ..models import Movie, UserMovieInteraction


def _json_list(value: str | list[str] | None) -> list[str]:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    value = value.strip()
    if not value:
        return []
    try:
        parsed = json.loads(value)
        if isinstance(parsed, list):
            return [str(item) for item in parsed if str(item).strip()]
    except json.JSONDecodeError:
        pass
    return [part.strip() for part in value.split("|") if part.strip()]


def _json_string(value: list[str] | str | None) -> str | None:
    if value is None:
        return None
    if isinstance(value, str):
        return value
    return json.dumps([item for item in value if str(item).strip()])


def normalize_movie_payload(movie_data: dict[str, Any]) -> dict[str, Any]:
    normalized = dict(movie_data)
    for field in ("writer", "cast", "genres"):
        normalized[field] = _json_string(normalized.get(field))
    if normalized.get("vote_average") is not None:
        normalized["vote_average"] = float(normalized["vote_average"])
    if normalized.get("vote_count") is not None:
        normalized["vote_count"] = int(normalized["vote_count"])
    if normalized.get("runtime") is not None:
        normalized["runtime"] = int(normalized["runtime"])
    if normalized.get("release_year") is not None:
        normalized["release_year"] = int(normalized["release_year"])
    if normalized.get("movielens_id") is not None:
        normalized["movielens_id"] = int(normalized["movielens_id"])
    if normalized.get("embedding_row") is not None:
        normalized["embedding_row"] = int(normalized["embedding_row"])
    return normalized


def movie_to_dict(movie: Movie, include_internal: bool = False) -> dict[str, Any]:
    payload = {
        "id": movie.id,
        "title": movie.title,
        "overview": movie.overview,
        "release_year": movie.release_year,
        "rating": movie.vote_average,
        "genres": _json_list(movie.genres),
        "poster_path": movie.poster_path,
        "backdrop_path": movie.backdrop_path,
    }
    if include_internal:
        payload.update(
            {
                "imdb_id": movie.imdb_id,
                "tmdb_id": movie.tmdb_id,
                "movielens_id": movie.movielens_id,
                "release_date": movie.release_date.isoformat() if movie.release_date else None,
                "vote_average": movie.vote_average,
                "vote_count": movie.vote_count,
                "runtime": movie.runtime,
                "director": movie.director,
                "writer": _json_list(movie.writer),
                "cast": _json_list(movie.cast),
                "created_at": movie.created_at.isoformat(),
                "updated_at": movie.updated_at.isoformat(),
                "embedding_row": movie.embedding_row,
            }
        )
    return payload


class MovieService:
    def __init__(self, db: Session):
        self.db = db

    def get_movie(self, movie_id: int) -> Movie | None:
        return self.db.get(Movie, movie_id)

    def get_by_movielens_id(self, movielens_id: int) -> Movie | None:
        return self.db.scalar(select(Movie).where(Movie.movielens_id == movielens_id))

    def list_movies(
        self,
        *,
        query: str | None = None,
        genre: str | None = None,
        director: str | None = None,
        cast_member: str | None = None,
        release_year: int | None = None,
        min_rating: float | None = None,
        limit: int = 20,
        offset: int = 0,
        order_by: str = "rating",
    ) -> tuple[list[Movie], int]:
        stmt: Select = select(Movie)
        count_stmt: Select = select(func.count(Movie.id))
        conditions = []

        search_term = query.strip().lower() if query else ""
        if search_term:
            q = f"%{search_term}%"
            conditions.append(func.lower(Movie.title).like(q))
        if genre:
            conditions.append(func.lower(cast(Movie.genres, String)).like(f'%"{genre.lower()}"%'))
        if director:
            conditions.append(func.lower(Movie.director).like(f"%{director.lower()}%"))
        if cast_member:
            conditions.append(func.lower(cast(Movie.cast, String)).like(f"%{cast_member.lower()}%"))
        if release_year:
            conditions.append(Movie.release_year == release_year)
        if min_rating is not None:
            conditions.append(Movie.vote_average >= min_rating)

        for condition in conditions:
            stmt = stmt.where(condition)
            count_stmt = count_stmt.where(condition)

        if search_term:
            prefix_rank = case(
                (func.lower(Movie.title).like(f"{search_term}%"), 0),
                else_=1,
            )
            stmt = stmt.order_by(prefix_rank, asc(func.lower(Movie.title)))
        elif order_by == "year":
            stmt = stmt.order_by(desc(Movie.release_year), desc(Movie.vote_average))
        elif order_by == "title":
            stmt = stmt.order_by(asc(Movie.title))
        else:
            stmt = stmt.order_by(desc(Movie.vote_average), desc(Movie.vote_count))

        total = self.db.scalar(count_stmt) or 0
        items = self.db.scalars(stmt.offset(offset).limit(limit)).all()
        return items, total

    def upsert_movie(
        self,
        movie_data: dict[str, Any],
        existing_id: int | None = None,
        match_title: bool = True,
    ) -> Movie:
        movie_data = normalize_movie_payload(movie_data)
        existing = self.db.get(Movie, existing_id) if existing_id is not None else None
        if existing is None:
            for key in ("imdb_id", "tmdb_id", "movielens_id"):
                value = movie_data.get(key)
                if value is not None:
                    existing = self.db.scalar(select(Movie).where(getattr(Movie, key) == value))
                    if existing:
                        break
        if existing is None and match_title:
            existing = self.db.scalar(select(Movie).where(func.lower(Movie.title) == movie_data["title"].lower()))

        if existing is None:
            movie = Movie(**movie_data)
            self.db.add(movie)
            self.db.flush()
            return movie

        for key, value in movie_data.items():
            if hasattr(existing, key) and value is not None:
                setattr(existing, key, value)
        self.db.flush()
        return existing

    def set_interaction(
        self,
        *,
        user_id: str,
        movie_id: int,
        watched: bool | None = None,
        liked: str | None = None,
        rating: float | None = None,
        in_list: bool | None = None,
        watched_at: datetime | None = None,
    ) -> UserMovieInteraction:
        interaction = self.db.scalar(
            select(UserMovieInteraction).where(
                UserMovieInteraction.user_id == user_id,
                UserMovieInteraction.movie_id == movie_id,
            )
        )
        if interaction is None:
            interaction = UserMovieInteraction(user_id=user_id, movie_id=movie_id)
            self.db.add(interaction)

        if watched is not None:
            interaction.watched = watched
        if liked is not None:
            interaction.liked = liked
        if rating is not None:
            interaction.rating = rating
        if in_list is not None:
            interaction.in_list = in_list
        if watched_at is not None:
            interaction.watched_at = watched_at
        self.db.flush()
        return interaction
