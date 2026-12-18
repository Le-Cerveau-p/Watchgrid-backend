from __future__ import annotations

import json
import logging
import shutil
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import select

from ..config import get_settings
from ..database import SessionLocal
from ..models import Movie
from .artifact_store import ArtifactStore

logger = logging.getLogger("watchgrid.index_rebuild")
_rebuild_lock = threading.Lock()
_status: dict[str, Any] = {"state": "idle"}


def rebuild_movie_index(app=None) -> dict[str, Any]:
    if not _rebuild_lock.acquire(blocking=False):
        return {"state": "already_running"}
    try:
        _status.update(state="running", started_at=datetime.now(timezone.utc).isoformat())
        settings = get_settings()
        root = Path(settings.artifacts_dir)
        if not root.is_absolute():
            root = (settings.backend_root / root).resolve()
        active = root / "active.json"
        current = root
        if active.exists():
            pointer = json.loads(active.read_text(encoding="utf-8"))
            current = root / pointer["release"]
        if not (current / "collaborative_model.pkl").exists():
            raise RuntimeError("A complete artifact release is required before rebuilding the content index")

        with SessionLocal() as db:
            movies = db.scalars(select(Movie).order_by(Movie.id)).all()
            for row, movie in enumerate(movies):
                movie.embedding_row = row
            db.commit()

        release_name = f"release-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S%f')}"
        release = root / release_name
        shutil.copytree(current, release)
        from scripts.generate_movie_embeddings import generate

        result = generate(release)
        active.write_text(json.dumps({"release": release_name}, indent=2), encoding="utf-8")
        if app is not None:
            app.state.artifact_store = ArtifactStore.load(settings)
        _status.update(state="completed", completed_at=datetime.now(timezone.utc).isoformat(), **result)
        return dict(_status)
    except Exception as exc:
        logger.exception("movie_index_rebuild_failed", extra={"error_type": type(exc).__name__})
        _status.update(state="failed", error_type=type(exc).__name__)
        return dict(_status)
    finally:
        _rebuild_lock.release()


def rebuild_status() -> dict[str, Any]:
    return dict(_status)
