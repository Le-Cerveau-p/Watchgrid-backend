from __future__ import annotations

import math
import json
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

import numpy as np
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import CachedRecommendation, Movie, RecommendationModelVersion, UserMovieInteraction, UserTasteProfile
from .artifact_store import ArtifactStore
from .cache_registry import get_cache
from .movie_service import MovieService, _json_list, movie_to_dict
from .notification_service import NotificationService

POSITIVE_LIKES = {"loved": 1.0, "liked": 0.8}
NEGATIVE_LIKES = {"disliked": -0.8, "okay": -0.15}


@dataclass(slots=True)
class RecommendationCandidate:
    movie: Movie
    content_score: float = 0.0
    collaborative_score: float = 0.0
    popularity_score: float = 0.0
    genre_score: float = 0.0
    final_score: float = 0.0

    def model_type(self) -> str:
        count = sum(value > 0 for value in (self.content_score, self.collaborative_score, self.popularity_score, self.genre_score))
        if count > 1:
            return "hybrid"
        if self.collaborative_score > 0:
            return "collaborative"
        if self.content_score > 0:
            return "content"
        if self.genre_score > 0:
            return "genre"
        return "popularity"


class RecommendationService:
    def __init__(self, db: Session, artifacts: ArtifactStore):
        self.db = db
        self.artifacts = artifacts
        self.movie_service = MovieService(db)
        self.settings = get_settings()

    @staticmethod
    def mark_profile_dirty(db: Session, user_id: str) -> None:
        profile = db.get(UserTasteProfile, user_id)
        if profile is None:
            db.add(UserTasteProfile(user_id=user_id, profile_version=1, dirty=True))
        else:
            profile.profile_version += 1
            profile.dirty = True
            profile.updated_at = datetime.now(timezone.utc)
        db.execute(CachedRecommendation.__table__.delete().where(CachedRecommendation.user_id == user_id))
        cache = get_cache()
        cache.delete(f"recommendations:home:{user_id}")
        cache.delete_prefix("recommendations:popular:")

    def _embedding_row_for_movie(self, movie: Movie) -> int | None:
        return movie.embedding_row if movie.embedding_row is not None else self.artifacts.movie_indices.get(movie.title.lower())

    def _movie_for_embedding_row(self, row: int) -> Movie | None:
        return self.db.scalar(select(Movie).where(Movie.embedding_row == row))

    def _movie_for_movielens_id(self, movielens_id: int) -> Movie | None:
        return self.movie_service.get_by_movielens_id(movielens_id)

    def content_similar_movies(self, source_movie_id: int, limit: int = 10) -> list[dict[str, Any]]:
        movie = self.movie_service.get_movie(source_movie_id)
        if movie is None:
            return []
        row = self._embedding_row_for_movie(movie)
        if row is None:
            return []
        embedding = np.asarray(self.artifacts.movie_embeddings[row], dtype=np.float32).reshape(1, -1)
        scores, indices = self.artifacts.faiss_index.search(embedding, limit + 1)
        results = []
        for score, idx in zip(scores[0], indices[0], strict=False):
            if idx < 0 or idx == row:
                continue
            candidate = self._movie_for_embedding_row(int(idx))
            if candidate is None:
                continue
            value = max(0.0, float(score))
            results.append({"movie": movie_to_dict(candidate), "content_score": value, "collaborative_score": 0.0, "popularity_score": 0.0, "score": value, "recommendation_type": "content"})
            if len(results) >= limit:
                break
        return results

    def collaborative_similar_movies(self, source_movie_id: int, limit: int = 10) -> list[dict[str, Any]]:
        movie = self.movie_service.get_movie(source_movie_id)
        if movie is None or movie.movielens_id is None:
            return []
        try:
            row = self.artifacts.movie_index.get_loc(movie.movielens_id)
            distances, indices = self.artifacts.collaborative_model.kneighbors(self.artifacts.user_movie_matrix[row], n_neighbors=limit + 1)
        except (KeyError, IndexError, TypeError, ValueError):
            return []
        results = []
        for distance, idx in zip(distances[0], indices[0], strict=False):
            if idx == row:
                continue
            candidate = self._movie_for_movielens_id(int(self.artifacts.movie_index[idx]))
            if candidate is None:
                continue
            score = max(0.0, 1.0 - float(distance))
            results.append({"movie": movie_to_dict(candidate), "content_score": 0.0, "collaborative_score": score, "popularity_score": 0.0, "score": score, "recommendation_type": "collaborative"})
            if len(results) >= limit:
                break
        return results

    def _interactions(self, user_id: str) -> list[UserMovieInteraction]:
        return self.db.scalars(select(UserMovieInteraction).where(UserMovieInteraction.user_id == user_id).order_by(UserMovieInteraction.updated_at.desc())).all()

    @staticmethod
    def _signal_weight(interaction: UserMovieInteraction) -> float:
        weight = POSITIVE_LIKES.get(interaction.liked or "", 0.0)
        if interaction.rating is not None:
            weight = max(weight, max(-1.0, min(1.0, (interaction.rating - 5.0) / 4.0)))
        return weight if weight else (0.25 if interaction.watched else 0.0)

    def _profile(self, user_id: str, interactions: list[UserMovieInteraction]) -> UserTasteProfile:
        profile = self.db.get(UserTasteProfile, user_id)
        if profile is None:
            profile = UserTasteProfile(user_id=user_id, profile_version=1, dirty=True)
            self.db.add(profile)
            self.db.flush()
        profile.positive_count = sum(self._signal_weight(item) > 0 for item in interactions)
        profile.negative_count = sum(item.liked in NEGATIVE_LIKES or (item.rating is not None and item.rating <= 4) for item in interactions)
        vector = self.preference_profile_vector(interactions)
        profile.profile_embedding = json.dumps(vector.tolist()) if vector is not None else None
        return profile

    def preference_profile_vector(self, interactions: list[UserMovieInteraction]) -> np.ndarray | None:
        """Build a normalized taste vector from rated and liked movies."""
        vectors: list[np.ndarray] = []
        weights: list[float] = []
        for interaction in interactions:
            movie = interaction.movie
            row = self._embedding_row_for_movie(movie) if movie else None
            if row is None:
                continue
            weight = self._preference_weight(interaction)
            if weight == 0:
                continue
            vectors.append(np.asarray(self.artifacts.movie_embeddings[row], dtype=np.float32))
            weights.append(weight)
        if not vectors:
            return None
        if math.isclose(sum(weights), 0.0):
            return None
        profile_vector = np.average(np.stack(vectors), axis=0, weights=np.asarray(weights, dtype=np.float32))
        norm = np.linalg.norm(profile_vector)
        if not norm:
            return None
        return (profile_vector / norm).astype(np.float32)

    @staticmethod
    def _preference_weight(interaction: UserMovieInteraction) -> float:
        if interaction.liked in POSITIVE_LIKES:
            return POSITIVE_LIKES[interaction.liked]
        if interaction.liked in NEGATIVE_LIKES:
            return NEGATIVE_LIKES[interaction.liked]
        if interaction.rating is not None:
            return max(-1.0, min(1.0, (interaction.rating - 5.0) / 4.0))
        return 0.25 if interaction.watched else 0.0

    @staticmethod
    def _excluded_ids(interactions: list[UserMovieInteraction]) -> set[int]:
        return {item.movie_id for item in interactions if item.watched or item.liked in NEGATIVE_LIKES}

    def _content_scores(self, interactions: list[UserMovieInteraction], excluded: set[int], limit: int) -> dict[int, float]:
        positive = [(item.movie, self._signal_weight(item)) for item in interactions if item.movie and self._signal_weight(item) > 0]
        scores: defaultdict[int, list[float]] = defaultdict(list)
        vectors, weights = [], []
        for movie, weight in positive:
            row = self._embedding_row_for_movie(movie)
            if row is None:
                continue
            vectors.append(np.asarray(self.artifacts.movie_embeddings[row], dtype=np.float32))
            weights.append(weight)
            for payload in self.content_similar_movies(movie.id, max(limit * 2, 20)):
                candidate_id = payload["movie"]["id"]
                if candidate_id not in excluded:
                    scores[candidate_id].append(payload["content_score"] * weight)
        if vectors:
            profile_vector = np.average(np.stack(vectors), axis=0, weights=np.asarray(weights, dtype=np.float32))
            norm = np.linalg.norm(profile_vector)
            if norm:
                profile_vector = (profile_vector / norm).reshape(1, -1).astype(np.float32)
                distances, indices = self.artifacts.faiss_index.search(profile_vector, max(limit * 4, 40))
                for score, idx in zip(distances[0], indices[0], strict=False):
                    candidate = self._movie_for_embedding_row(int(idx)) if idx >= 0 else None
                    if candidate and candidate.id not in excluded:
                        scores[candidate.id].append(max(0.0, float(score)))
        return {movie_id: sum(values) / len(values) for movie_id, values in scores.items()}

    def _collaborative_scores(self, interactions: list[UserMovieInteraction], excluded: set[int], limit: int) -> dict[int, float]:
        scores: defaultdict[int, list[float]] = defaultdict(list)
        for item in interactions:
            if not item.movie or self._signal_weight(item) <= 0 or item.movie.movielens_id is None:
                continue
            for payload in self.collaborative_similar_movies(item.movie_id, max(limit * 2, 20)):
                candidate_id = payload["movie"]["id"]
                if candidate_id not in excluded:
                    scores[candidate_id].append(payload["collaborative_score"] * self._signal_weight(item))
        return {movie_id: sum(values) / len(values) for movie_id, values in scores.items()}

    def _popularity_scores(self, excluded: set[int], limit: int) -> dict[int, float]:
        cache = get_cache()
        cache_key = f"recommendations:popular:{limit}"
        cached = cache.get_json(cache_key)
        if cached is not None:
            return {int(movie_id): float(score) for movie_id, score in cached.items() if int(movie_id) not in excluded}
        mean_rating = float(self.db.scalar(select(func.avg(Movie.vote_average)).where(Movie.vote_average > 0)) or 0.0)
        floor = 100.0
        movies = self.db.scalars(select(Movie).where(Movie.vote_count > 0).order_by(Movie.vote_count.desc()).limit(max(limit * 20, 200))).all()
        current_year = datetime.now(timezone.utc).year
        scores = {}
        for movie in movies:
            if movie.id in excluded:
                continue
            votes = float(movie.vote_count or 0)
            rating = float(movie.vote_average or 0)
            bayesian = (votes / (votes + floor)) * rating + (floor / (votes + floor)) * mean_rating
            recency = 1.0 + max(0.0, min(0.12, ((movie.release_year or current_year) - (current_year - 10)) / 100.0))
            scores[movie.id] = bayesian * recency
        cache.set_json(cache_key, scores, ttl=self.settings.cache_ttl_seconds)
        return {movie_id: score for movie_id, score in scores.items() if movie_id not in excluded}

    def _genre_preference_scores(self, interactions: list[UserMovieInteraction], excluded: set[int]) -> dict[int, float]:
        preferences: defaultdict[str, float] = defaultdict(float)
        for interaction in interactions:
            if not interaction.movie or self._signal_weight(interaction) <= 0:
                continue
            for genre in _json_list(interaction.movie.genres):
                preferences[genre.lower()] += self._signal_weight(interaction)
        if not preferences:
            return {}
        total = sum(preferences.values())
        scores = {}
        for movie in self.db.scalars(select(Movie).where(Movie.id.not_in(excluded))).all():
            overlap = sum(preferences.get(genre.lower(), 0.0) for genre in _json_list(movie.genres))
            if overlap:
                scores[movie.id] = overlap / total
        return scores

    @staticmethod
    def _normalize(scores: dict[int, float]) -> dict[int, float]:
        if not scores:
            return {}
        low, high = min(scores.values()), max(scores.values())
        if math.isclose(low, high):
            return {key: float(value > 0) for key, value in scores.items()}
        return {key: max(0.0, min(1.0, (value - low) / (high - low))) for key, value in scores.items()}

    def _rank_candidates(self, candidates: dict[int, RecommendationCandidate], limit: int, weights: tuple[float, ...]) -> list[RecommendationCandidate]:
        content_weight, collaborative_weight, popularity_weight = weights[:3]
        genre_weight = weights[3] if len(weights) > 3 else 0.0
        content = self._normalize({key: value.content_score for key, value in candidates.items()})
        collaborative = self._normalize({key: value.collaborative_score for key, value in candidates.items()})
        popularity = self._normalize({key: value.popularity_score for key, value in candidates.items()})
        genre = self._normalize({key: value.genre_score for key, value in candidates.items()})
        remaining = []
        for candidate in candidates.values():
            candidate.final_score = content.get(candidate.movie.id, 0.0) * content_weight + collaborative.get(candidate.movie.id, 0.0) * collaborative_weight + popularity.get(candidate.movie.id, 0.0) * popularity_weight + genre.get(candidate.movie.id, 0.0) * genre_weight
            remaining.append(candidate)
        selected, genre_counts = [], defaultdict(int)
        while remaining and len(selected) < limit:
            index = max(
                range(len(remaining)),
                key=lambda i: (remaining[i].final_score - 0.08 * max((genre_counts[g.lower()] for g in _json_list(remaining[i].movie.genres)), default=0), -remaining[i].movie.id),
            )
            candidate = remaining.pop(index)
            selected.append(candidate)
            for genre in _json_list(candidate.movie.genres):
                genre_counts[genre.lower()] += 1
        return selected

    def _generate_home(self, user_id: str, limit: int) -> list[dict[str, Any]]:
        interactions = self._interactions(user_id)
        excluded = self._excluded_ids(interactions)
        content = self._content_scores(interactions, excluded, limit)
        collaborative = self._collaborative_scores(interactions, excluded, limit)
        popularity = self._popularity_scores(excluded, limit)
        genres = self._genre_preference_scores(interactions, excluded)
        mapped = sum(self._signal_weight(item) > 0 and item.movie is not None and item.movie.movielens_id is not None for item in interactions)
        cw = self.settings.recommendation_content_weight if content else 0.0
        lw = self.settings.recommendation_collaborative_weight if mapped >= self.settings.recommendation_min_collaborative_signals and collaborative else 0.0
        pw = self.settings.recommendation_popularity_weight if popularity else 0.0
        gw = self.settings.recommendation_genre_weight if genres else 0.0
        if not content and not collaborative:
            pw = 1.0
        total = cw + lw + pw + gw or 1.0
        candidates: dict[int, RecommendationCandidate] = {}
        for movie_id, score in content.items():
            movie = self.movie_service.get_movie(movie_id)
            if movie:
                candidates[movie_id] = RecommendationCandidate(movie, content_score=score)
        for movie_id, score in collaborative.items():
            movie = self.movie_service.get_movie(movie_id)
            if movie:
                candidate = candidates.setdefault(movie_id, RecommendationCandidate(movie))
                candidate.collaborative_score = score
        for movie_id, score in popularity.items():
            movie = self.movie_service.get_movie(movie_id)
            if movie:
                candidate = candidates.setdefault(movie_id, RecommendationCandidate(movie))
                candidate.popularity_score = score
        for movie_id, score in genres.items():
            movie = self.movie_service.get_movie(movie_id)
            if movie:
                candidates.setdefault(movie_id, RecommendationCandidate(movie)).genre_score = score
        ranked = self._rank_candidates(candidates, limit, (cw / total, lw / total, pw / total, gw / total))
        return [{"movie": movie_to_dict(item.movie), "content_score": round(item.content_score, 6), "collaborative_score": round(item.collaborative_score, 6), "popularity_score": round(item.popularity_score, 6), "score": round(item.final_score, 6), "recommendation_type": item.model_type(), "explanation": "Based on your taste profile, genre preferences, and catalogue popularity."} for item in ranked]

    @staticmethod
    def _cache_fresh(profile: UserTasteProfile, rows: list[CachedRecommendation], stale_minutes: int) -> bool:
        if profile.dirty or not rows:
            return False
        latest = max(row.generated_at for row in rows)
        latest = latest.replace(tzinfo=timezone.utc) if latest.tzinfo is None else latest
        return latest >= datetime.now(timezone.utc) - timedelta(minutes=stale_minutes)

    @staticmethod
    def _cached_items(rows: list[CachedRecommendation]) -> list[dict[str, Any]]:
        return [{"movie": movie_to_dict(row.movie), "content_score": row.content_score, "collaborative_score": row.collaborative_score, "popularity_score": row.popularity_score, "score": row.score, "recommendation_type": row.recommendation_type, "explanation": row.explanation} for row in rows if row.movie]

    def home_recommendations(self, user_id: str, limit: int = 12) -> list[dict[str, Any]]:
        cache = get_cache()
        cache_key = f"recommendations:home:{user_id}"
        cached = cache.get_json(cache_key)
        if cached is not None:
            return cached[:limit]
        interactions = self._interactions(user_id)
        profile = self._profile(user_id, interactions)
        rows = self.db.scalars(select(CachedRecommendation).where(CachedRecommendation.user_id == user_id, CachedRecommendation.profile_version == profile.profile_version, CachedRecommendation.model_version == self.settings.recommendation_model_version).order_by(CachedRecommendation.rank)).all()
        if self._cache_fresh(profile, rows, self.settings.recommendation_stale_minutes):
            return self._cached_items(rows[:limit])
        items = self._generate_home(user_id, max(limit, 30))
        self.db.execute(CachedRecommendation.__table__.delete().where(CachedRecommendation.user_id == user_id))
        now = datetime.now(timezone.utc)
        for rank, item in enumerate(items, 1):
            self.db.add(CachedRecommendation(user_id=user_id, movie_id=item["movie"]["id"], rank=rank, score=item["score"], content_score=item["content_score"], collaborative_score=item["collaborative_score"], popularity_score=item["popularity_score"], recommendation_type=item["recommendation_type"], explanation=item.get("explanation"), profile_version=profile.profile_version, model_version=self.settings.recommendation_model_version, generated_at=now))
        profile.dirty = False
        profile.updated_at = now
        NotificationService.recommendation_updated(self.db, user_id)
        if self.db.get(RecommendationModelVersion, self.settings.recommendation_model_version) is None:
            self.db.add(RecommendationModelVersion(version=self.settings.recommendation_model_version, model_type="hybrid", artifact_path=str(self.artifacts.artifacts_dir), active=True))
        self.db.flush()
        cache.set_json(cache_key, items, ttl=self.settings.cache_ttl_seconds)
        return items[:limit]

    def hybrid_for_movies(self, source_movies: list[Movie], user_id: str | None = None, limit: int = 10, exclude_watched: bool = True) -> list[dict[str, Any]]:
        excluded = set()
        if exclude_watched and user_id:
            excluded = set(self.db.scalars(select(UserMovieInteraction.movie_id).where(UserMovieInteraction.user_id == user_id, (UserMovieInteraction.watched.is_(True)) | UserMovieInteraction.liked.in_(list(NEGATIVE_LIKES)))).all())
        candidates: dict[int, RecommendationCandidate] = {}
        for source in source_movies:
            for payload in self.content_similar_movies(source.id, limit * 2):
                movie_id = payload["movie"]["id"]
                if movie_id not in excluded and (movie := self.movie_service.get_movie(movie_id)):
                    candidates.setdefault(movie_id, RecommendationCandidate(movie)).content_score = max(candidates.get(movie_id, RecommendationCandidate(movie)).content_score, payload["content_score"])
            for payload in self.collaborative_similar_movies(source.id, limit * 2):
                movie_id = payload["movie"]["id"]
                if movie_id not in excluded and (movie := self.movie_service.get_movie(movie_id)):
                    candidate = candidates.setdefault(movie_id, RecommendationCandidate(movie))
                    candidate.collaborative_score = max(candidate.collaborative_score, payload["collaborative_score"])
        ranked = self._rank_candidates(candidates, limit, (0.35, 0.5, 0.15))
        return [{"movie": movie_to_dict(item.movie), "content_score": round(item.content_score, 6), "collaborative_score": round(item.collaborative_score, 6), "popularity_score": 0.0, "score": round(item.final_score, 6), "recommendation_type": item.model_type()} for item in ranked]

    def record_events(self, user_id: str, source_movie_id: int | None, recommendations: list[dict[str, Any]]) -> None:
        from ..models import RecommendationEvent
        for item in recommendations:
            self.db.add(RecommendationEvent(user_id=user_id, source_movie_id=source_movie_id, recommended_movie_id=item["movie"]["id"], recommendation_type=item["recommendation_type"], score=float(item["score"])))
