from __future__ import annotations

import argparse
import csv
import json
import sqlite3
import sys
import time
from datetime import date, datetime, timezone
from pathlib import Path

from sqlalchemy import create_engine

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.database import Base
from app.models import Movie
from scripts.import_movies import build_movie_payload


INSERT_COLUMNS = (
    "title",
    "overview",
    "release_date",
    "release_year",
    "vote_average",
    "vote_count",
    "runtime",
    "director",
    "writer",
    "cast",
    "genres",
    "poster_path",
    "backdrop_path",
    "imdb_id",
    "tmdb_id",
    "movielens_id",
    "embedding_row",
    "created_at",
    "updated_at",
)


def as_sql_value(value):
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    return value


def payload_to_tuple(payload: dict, timestamp: str) -> tuple:
    values = []
    for column in INSERT_COLUMNS[:-2]:
        value = payload.get(column)
        if column in {"writer", "cast", "genres"}:
            value = json.dumps(value or [], ensure_ascii=False)
        values.append(as_sql_value(value))
    values.extend((timestamp, timestamp))
    return tuple(values)


def movie_indexes() -> list[tuple[str, bool, list[str]]]:
    return [
        (index.name, bool(index.unique), [column.name for column in index.columns])
        for index in Movie.__table__.indexes
        if index.name
    ]


def rebuild(csv_path: Path, output_path: Path, batch_size: int = 10_000) -> None:
    if not csv_path.exists():
        raise FileNotFoundError(f"CSV file not found: {csv_path}")
    if output_path.exists():
        raise FileExistsError(f"Refusing to overwrite existing database: {output_path}")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(f"sqlite:///{output_path.resolve().as_posix()}")
    Base.metadata.create_all(bind=engine)
    engine.dispose()

    connection = sqlite3.connect(output_path)
    connection.execute("PRAGMA journal_mode=OFF")
    connection.execute("PRAGMA synchronous=OFF")
    connection.execute("PRAGMA temp_store=MEMORY")
    connection.execute("PRAGMA cache_size=-262144")

    indexes = movie_indexes()
    for index_name, _, _ in indexes:
        connection.execute(f'DROP INDEX IF EXISTS "{index_name}"')

    settings_artifact = ROOT.parent / "Artifact" / "movie_indices.pkl"
    if not settings_artifact.exists():
        raise FileNotFoundError(f"Movie artifact not found: {settings_artifact}")

    import joblib

    title_lookup = joblib.load(settings_artifact)
    used_embedding_rows: set[int] = set()
    placeholders = ", ".join("?" for _ in INSERT_COLUMNS)
    statement = (
        f"INSERT INTO movies ({', '.join(INSERT_COLUMNS)}) "
        f"VALUES ({placeholders})"
    )

    total = 0
    skipped = 0
    started = time.perf_counter()
    timestamp = datetime.now(timezone.utc).replace(tzinfo=None).isoformat(sep=" ")
    batch: list[tuple] = []

    try:
        with csv_path.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            connection.execute("BEGIN")
            for row in reader:
                payload = build_movie_payload(row, title_lookup)
                if payload is None:
                    skipped += 1
                    continue

                embedding_row = payload.get("embedding_row")
                if embedding_row is not None:
                    if embedding_row in used_embedding_rows:
                        payload["embedding_row"] = None
                    else:
                        used_embedding_rows.add(embedding_row)

                batch.append(payload_to_tuple(payload, timestamp))
                total += 1
                if len(batch) >= batch_size:
                    connection.executemany(statement, batch)
                    connection.commit()
                    batch.clear()
                    elapsed = max(time.perf_counter() - started, 0.001)
                    print(f"Inserted {total:,} rows ({total / elapsed:,.0f}/sec)", flush=True)
                    connection.execute("BEGIN")

            if batch:
                connection.executemany(statement, batch)
            connection.commit()

        for index_name, unique, columns in indexes:
            unique_sql = "UNIQUE " if unique else ""
            column_sql = ", ".join(f'"{column}"' for column in columns)
            try:
                connection.execute(f'CREATE {unique_sql}INDEX "{index_name}" ON movies ({column_sql})')
            except sqlite3.IntegrityError:
                # Source datasets can contain repeated external IDs; retain every row
                # and provide a normal lookup index instead of losing catalogue data.
                connection.execute(f'CREATE INDEX "{index_name}" ON movies ({column_sql})')
        connection.commit()
        connection.execute("PRAGMA journal_mode=DELETE")
        connection.execute("PRAGMA synchronous=NORMAL")
        connection.close()
    except Exception:
        connection.rollback()
        connection.close()
        raise

    elapsed = max(time.perf_counter() - started, 0.001)
    print(f"Completed: {total:,} rows inserted, {skipped:,} skipped in {elapsed / 60:.1f} minutes")
    print(f"Database: {output_path}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Bulk rebuild the WatchGrid movie database.")
    parser.add_argument("csv_path", type=Path)
    parser.add_argument("output_path", type=Path)
    parser.add_argument("--batch-size", type=int, default=10_000)
    args = parser.parse_args()
    rebuild(args.csv_path, args.output_path, batch_size=args.batch_size)
