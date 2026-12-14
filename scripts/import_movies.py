from __future__ import annotations

import csv
import json
import sys
import argparse
import ast
import os
import tempfile
from datetime import date, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import Base, SessionLocal, engine
from app.models import Movie
from app.services.movie_service import MovieService

INDEX_FILENAME = "movie_import_index.json"


COLUMN_ALIASES = {
    "title": ["title", "movie_title", "name"],
    "overview": ["overview", "plot", "description", "synopsis", "summary"],
    "release_date": ["release_date", "released", "releaseDate", "date"],
    "release_year": ["release_year", "year", "movie_year", "releaseYear"],
    "vote_average": ["vote_average", "rating", "average_rating", "voteAverage"],
    "vote_count": ["vote_count", "votes", "voteCount"],
    "runtime": ["runtime", "runtime_minutes", "duration"],
    "director": ["director", "Director", "directed_by"],
    "writer": ["writer", "Writer", "writers", "screenwriter", "screenwriters"],
    "cast": ["cast", "Cast_list", "actors", "starring", "cast_list"],
    "genres": ["genres", "genres_list", "genre", "listed_in"],
    "poster_path": ["poster_path", "poster", "poster_url"],
    "backdrop_path": ["backdrop_path", "backdrop", "backdrop_url"],
    "imdb_id": ["imdb_id", "imdbId", "imdb"],
    "tmdb_id": ["tmdb_id", "tmdbId", "tmdb", "id"],
    "movielens_id": ["movielens_id", "movieId", "movie_id", "ml_id"],
}


def pick(row: dict[str, str], field: str) -> str | None:
    for alias in COLUMN_ALIASES.get(field, [field]):
        value = row.get(alias)
        if value is not None and str(value).strip():
            return str(value).strip()
    return None


def parse_int(value: str | None) -> int | None:
    if value is None or not str(value).strip():
        return None
    try:
        return int(float(str(value).strip()))
    except ValueError:
        return None


def parse_float(value: str | None) -> float | None:
    if value is None or not str(value).strip():
        return None
    try:
        return float(str(value).strip())
    except ValueError:
        return None


def parse_date(value: str | None) -> date | None:
    if value is None or not str(value).strip():
        return None
    text = str(value).strip()
    for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%d/%m/%Y", "%Y"):
        try:
            parsed = datetime.strptime(text, fmt)
            if fmt == "%Y":
                return date(parsed.year, 1, 1)
            return parsed.date()
        except ValueError:
            continue
    return None


def parse_list(value: str | None) -> list[str]:
    if value is None or not str(value).strip():
        return []
    text = str(value).strip()
    try:
        parsed = json.loads(text)
        if isinstance(parsed, list):
            return [str(item).strip() for item in parsed if str(item).strip()]
    except Exception:
        try:
            parsed = ast.literal_eval(text)
            if isinstance(parsed, (list, tuple)):
                return [str(item).strip() for item in parsed if str(item).strip()]
        except (ValueError, SyntaxError):
            pass
    separators = ["|", ";", "/", ","]
    for separator in separators:
        if separator in text:
            return [part.strip() for part in text.split(separator) if part.strip()]
    return [text]


def resolve_embedding_row(title: str | None, title_lookup: dict[str, int]) -> int | None:
    if not title:
        return None
    return title_lookup.get(title.lower())


def build_movie_payload(row: dict[str, str], title_lookup: dict[str, int]) -> dict[str, Any] | None:
    title = pick(row, "title")
    if not title:
        return None

    payload = {
        "title": title,
        "overview": pick(row, "overview"),
        "release_date": parse_date(pick(row, "release_date")),
        "release_year": parse_int(pick(row, "release_year")),
        "vote_average": parse_float(pick(row, "vote_average")),
        "vote_count": parse_int(pick(row, "vote_count")),
        "runtime": parse_int(pick(row, "runtime")),
        "director": pick(row, "director"),
        "writer": parse_list(pick(row, "writer")),
        "cast": parse_list(pick(row, "cast")),
        "genres": parse_list(pick(row, "genres")),
        "poster_path": pick(row, "poster_path"),
        "backdrop_path": pick(row, "backdrop_path"),
        "imdb_id": pick(row, "imdb_id"),
        "tmdb_id": pick(row, "tmdb_id"),
        "movielens_id": parse_int(pick(row, "movielens_id")),
        "embedding_row": resolve_embedding_row(title, title_lookup),
    }

    if payload["release_year"] is None and payload["release_date"] is not None:
        payload["release_year"] = payload["release_date"].year

    return payload


def ensure_schema() -> None:
    Base.metadata.create_all(bind=engine)


def _index_keys(payload: dict[str, Any]) -> list[str]:
    keys = []
    for field in ("imdb_id", "tmdb_id", "movielens_id"):
        if payload.get(field) is not None:
            keys.append(f"{field}:{payload[field]}")
    keys.append(f"title:{payload['title'].strip().casefold()}")
    return keys


def _load_import_index(path: Path) -> dict[str, int]:
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return {str(key): int(value) for key, value in data.items()}
    except (OSError, ValueError, TypeError):
        print(f"Warning: ignoring invalid import index: {path}")
        return {}


def _save_import_index(path: Path, index: dict[str, int]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix=f"{path.stem}-", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(index, handle, ensure_ascii=False, indent=2, sort_keys=True)
            handle.write("\n")
        os.replace(temp_name, path)
    finally:
        if os.path.exists(temp_name):
            os.unlink(temp_name)


def import_movies(csv_path: Path, batch_size: int = 500, index_path: Path | None = None) -> None:
    settings = get_settings()
    if not csv_path.exists():
        raise FileNotFoundError(f"CSV file not found: {csv_path}")

    ensure_schema()

    index_path = index_path or csv_path.parent / INDEX_FILENAME
    import_index = _load_import_index(index_path)

    title_lookup = {}
    artifacts_dir = Path(settings.backend_root) / settings.artifacts_dir
    if not artifacts_dir.exists():
        for fallback in (
            settings.project_root / "Artifact",
            settings.project_root / "artifacts",
            settings.backend_root / "Artifact",
            settings.backend_root / "artifacts",
        ):
            if fallback.exists():
                artifacts_dir = fallback
                break

    import joblib

    title_lookup = joblib.load(artifacts_dir / "movie_indices.pkl")

    with csv_path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        rows = list(reader)

    total = len(rows)
    if total == 0:
        print("No rows found in CSV.")
        return

    db: Session = SessionLocal()
    try:
        service = MovieService(db)
        embedding_owners = {
            embedding_row: movie_id
            for movie_id, embedding_row in db.execute(select(Movie.id, Movie.embedding_row))
            if embedding_row is not None
        }
        processed = 0
        imported = 0
        for start in range(0, total, batch_size):
            batch = rows[start : start + batch_size]
            for row in batch:
                payload = build_movie_payload(row, title_lookup)
                if payload is None:
                    continue
                stable_keys = [
                    key
                    for key in ("imdb_id", "tmdb_id", "movielens_id")
                    if payload.get(key) is not None
                ]
                indexed_id = next(
                    (
                        import_index[f"{key}:{payload[key]}"]
                        for key in stable_keys
                        if f"{key}:{payload[key]}" in import_index
                    ),
                    None,
                )
                if indexed_id is None and not stable_keys:
                    indexed_id = import_index.get(f"title:{payload['title'].strip().casefold()}")
                embedding_row = payload.get("embedding_row")
                if embedding_row is not None:
                    owner_id = embedding_owners.get(embedding_row)
                    if owner_id is not None and owner_id != indexed_id:
                        # The artifact index is title-keyed, so duplicate titles share one vector.
                        # Keep that vector on one canonical DB row to preserve its unique mapping.
                        payload["embedding_row"] = None
                movie = service.upsert_movie(
                    payload,
                    existing_id=indexed_id,
                    match_title=not stable_keys,
                )
                if movie.embedding_row is not None:
                    embedding_owners[movie.embedding_row] = movie.id
                for key in _index_keys(payload):
                    import_index[key] = movie.id
                imported += 1
            db.commit()
            _save_import_index(index_path, import_index)
            processed += len(batch)
            print(f"Processed {processed}/{total} rows | imported or updated: {imported}")
        print(f"Completed import. Imported/updated {imported} movies.")
        print(f"Import index: {index_path}")
    finally:
        db.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Import movies and maintain a persistent import index.")
    parser.add_argument("csv_path", nargs="?", type=Path)
    parser.add_argument("--index", type=Path, dest="index_path")
    args = parser.parse_args()
    settings = get_settings()
    csv_path = args.csv_path or Path(settings.backend_root) / settings.movies_data_path
    if not csv_path.exists():
        fallback = settings.project_root / "data" / "movies_clean.csv"
        if fallback.exists():
            csv_path = fallback
    import_movies(csv_path, index_path=args.index_path)
