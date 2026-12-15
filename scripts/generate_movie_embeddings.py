"""Generate local FAISS content-search artifacts from movie metadata."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import joblib
import numpy as np
from sqlalchemy import select

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.config import get_settings
from app.database import SessionLocal
from app.models import Movie
from app.services.embeddings import generate_embeddings, movie_embedding_text


def generate(output_dir: Path) -> dict[str, int]:
    from sentence_transformers import SentenceTransformer
    import faiss

    settings = get_settings()
    with SessionLocal() as db:
        movies = db.scalars(select(Movie).where(Movie.embedding_row.is_not(None)).order_by(Movie.embedding_row)).all()
    if not movies:
        raise RuntimeError("No movies with embedding rows were found")

    model = SentenceTransformer(settings.sentence_transformer_model)
    embeddings = generate_embeddings(model, [movie_embedding_text(movie) for movie in movies])
    output_dir.mkdir(parents=True, exist_ok=True)

    index = faiss.IndexFlatIP(embeddings.shape[1])
    index.add(embeddings)
    faiss.write_index(index, str(output_dir / "movie_embeddings.faiss"))
    embeddings.astype(np.float32).tofile(output_dir / "movie_embeddings.dat")
    joblib.dump({movie.title.lower(): int(movie.embedding_row) for movie in movies}, output_dir / "movie_indices.pkl")
    joblib.dump([movie.movielens_id for movie in movies], output_dir / "movie_index.pkl")
    (output_dir / "embedding_metadata.json").write_text(
        json.dumps({"model": settings.sentence_transformer_model, "movies": len(movies), "dimensions": int(embeddings.shape[1])}, indent=2),
        encoding="utf-8",
    )
    return {"movies": len(movies), "dimensions": int(embeddings.shape[1])}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    print(generate(args.output_dir))
