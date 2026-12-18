from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any

import httpx

from ..config import Settings


@dataclass(slots=True)
class TmdbProvider:
    settings: Settings

    def discover(self, *, pages: int = 1) -> list[dict[str, Any]]:
        if not self.settings.tmdb_api_key:
            raise RuntimeError("TMDB_API_KEY is not configured")
        movies: list[dict[str, Any]] = []
        with httpx.Client(timeout=20.0) as client:
            for page in range(1, pages + 1):
                response = client.get(
                    f"{self.settings.tmdb_base_url.rstrip('/')}/discover/movie",
                    params={
                        "api_key": self.settings.tmdb_api_key,
                        "language": self.settings.tmdb_language,
                        "sort_by": "popularity.desc",
                        "page": page,
                        "include_adult": "false",
                        "vote_count.gte": self.settings.movie_sync_min_vote_count,
                    },
                )
                response.raise_for_status()
                movies.extend(response.json().get("results", []))
        return movies

    @staticmethod
    def normalize(movie: dict[str, Any]) -> dict[str, Any]:
        release_date = movie.get("release_date") or None
        parsed_date = date.fromisoformat(release_date) if release_date else None
        return {
            "tmdb_id": str(movie["id"]),
            "title": movie.get("title") or movie.get("original_title") or "Untitled",
            "overview": movie.get("overview"),
            "language": movie.get("original_language"),
            "release_date": parsed_date,
            "release_year": parsed_date.year if parsed_date else None,
            "vote_average": movie.get("vote_average", 0),
            "vote_count": movie.get("vote_count", 0),
            "poster_path": movie.get("poster_path"),
            "backdrop_path": movie.get("backdrop_path"),
            "genres": [],
            "cast": [],
            "writer": [],
        }
