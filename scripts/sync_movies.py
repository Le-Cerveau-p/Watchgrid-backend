from __future__ import annotations

import argparse

from app.database import SessionLocal
from app.services.movie_sync import sync_from_tmdb


def main() -> None:
    parser = argparse.ArgumentParser(description="Import newly discovered movies from TMDB")
    parser.add_argument("--pages", type=int, default=1, help="Number of TMDB discovery pages to import")
    args = parser.parse_args()
    with SessionLocal() as db:
        result = sync_from_tmdb(db, pages=args.pages)
    print(result)


if __name__ == "__main__":
    main()
