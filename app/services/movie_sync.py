from __future__ import annotations

import logging
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import Movie
from .movie_provider import TmdbProvider
from .movie_service import MovieService

logger = logging.getLogger("watchgrid.movie_sync")


@dataclass(slots=True)
class SyncResult:
    discovered: int
    added: int
    updated: int
    skipped: int


def sync_movies(db: Session, provider: TmdbProvider, *, pages: int = 1) -> SyncResult:
    discovered = provider.discover(pages=pages)
    service = MovieService(db)
    added = updated = skipped = 0
    for item in discovered:
        if not item.get("id") or not (item.get("title") or item.get("original_title")):
            skipped += 1
            continue
        normalized = provider.normalize(item)
        before = db.scalar(select(Movie).where(Movie.tmdb_id == normalized["tmdb_id"]))
        service.upsert_movie(normalized, match_title=False)
        if before is None:
            added += 1
        else:
            updated += 1
    db.commit()
    logger.info("movie_sync_completed", extra={"discovered": len(discovered), "added": added, "updated": updated, "skipped": skipped})
    return SyncResult(len(discovered), added, updated, skipped)


def sync_from_tmdb(db: Session, *, pages: int = 1) -> SyncResult:
    return sync_movies(db, TmdbProvider(get_settings()), pages=pages)
