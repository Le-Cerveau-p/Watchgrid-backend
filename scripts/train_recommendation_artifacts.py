"""Build and safely publish a versioned recommendation-artifact release.

The default mode reuses the expensive content artifacts and retrains only the
MovieLens item-neighbor model. Use --rebuild-content deliberately; it requires
the sentence-transformers model and can take hours on modest hardware.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
from scipy import sparse

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.config import get_settings

REQUIRED_FILES = (
    "movie_indices.pkl",
    "movie_index.pkl",
    "collaborative_model.pkl",
    "user_movie_matrix.npz",
    "movie_embeddings.faiss",
    "movie_embeddings.dat",
)


def resolve_artifacts() -> Path:
    settings = get_settings()
    path = Path(settings.artifacts_dir)
    if not path.is_absolute():
        path = (ROOT / path).resolve()
    if not path.exists():
        raise FileNotFoundError(f"Artifact directory does not exist: {path}")
    pointer = path / "active.json"
    if pointer.exists():
        data = json.loads(pointer.read_text(encoding="utf-8"))
        release = data.get("release")
        if release and (path / release).is_dir():
            return (path / release).resolve()
    return path


def link_or_copy(source: Path, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.link(source, destination)
    except (OSError, NotImplementedError):
        shutil.copy2(source, destination)


def copy_base_artifacts(source: Path, destination: Path, *, retrain_collaborative_model: bool) -> None:
    for name in REQUIRED_FILES:
        source_file = source / name
        if not source_file.exists():
            raise FileNotFoundError(f"Missing required artifact: {source_file}")
        if name == "collaborative_model.pkl" and retrain_collaborative_model:
            # This file will be replaced, so do not hard-link it to a live model.
            shutil.copy2(source_file, destination / name)
        else:
            link_or_copy(source_file, destination / name)


def retrain_collaborative(destination: Path) -> dict[str, int]:
    from sklearn.neighbors import NearestNeighbors

    matrix_npz = np.load(destination / "user_movie_matrix.npz", allow_pickle=True)
    matrix = sparse.csr_matrix(
        (matrix_npz["data"], matrix_npz["indices"], matrix_npz["indptr"]),
        shape=tuple(matrix_npz["shape"].tolist()),
    )
    # The artifact maps movie rows to neighboring movies, so fit on matrix rows.
    model = NearestNeighbors(metric="cosine", algorithm="brute", n_jobs=-1)
    model.fit(matrix.tocsr())
    # The release initially uses hard links for large files. Detach this output
    # before writing so retraining cannot modify the active release in place.
    (destination / "collaborative_model.pkl").unlink()
    joblib.dump(model, destination / "collaborative_model.pkl", compress=0)
    return {"users": int(matrix.shape[0]), "movies": int(matrix.shape[1]), "nnz": int(matrix.nnz)}


def validate(destination: Path) -> dict[str, object]:
    missing = [name for name in REQUIRED_FILES if not (destination / name).exists()]
    if missing:
        raise RuntimeError(f"Release is missing files: {', '.join(missing)}")

    movie_index = joblib.load(destination / "movie_index.pkl")
    movie_indices = joblib.load(destination / "movie_indices.pkl")
    matrix_npz = np.load(destination / "user_movie_matrix.npz", allow_pickle=True)
    shape = tuple(int(value) for value in matrix_npz["shape"])
    if len(movie_index) != shape[0]:
        raise RuntimeError(f"Movie index has {len(movie_index)} entries but matrix has {shape[0]} movie rows")
    if not movie_indices:
        raise RuntimeError("Movie title index is empty")

    import faiss

    index = faiss.read_index(str(destination / "movie_embeddings.faiss"))
    expected_bytes = index.ntotal * index.d * np.dtype(np.float32).itemsize
    actual_bytes = (destination / "movie_embeddings.dat").stat().st_size
    if actual_bytes < expected_bytes:
        raise RuntimeError(f"Embedding file is incomplete: expected at least {expected_bytes:,} bytes, found {actual_bytes:,}")
    joblib.load(destination / "collaborative_model.pkl")
    return {"embedding_rows": int(index.ntotal), "embedding_dimensions": int(index.d), "movie_count": int(len(movie_index)), "matrix_shape": list(shape)}


def activate(artifact_root: Path, release: Path, version: str, metadata: dict[str, object]) -> None:
    pointer = artifact_root / "active.json"
    temporary = artifact_root / f".active-{version}.json.tmp"
    payload = {"release": str(release.relative_to(artifact_root)).replace("\\", "/"), "model_version": version, "published_at": datetime.now(timezone.utc).isoformat(), **metadata}
    temporary.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    os.replace(temporary, pointer)


def record_database_version(version: str, release: Path, metadata: dict[str, object]) -> None:
    try:
        from app.database import SessionLocal
        from app.models import RecommendationModelVersion

        with SessionLocal() as db:
            previous = db.query(RecommendationModelVersion).filter(RecommendationModelVersion.active.is_(True)).all()
            for item in previous:
                item.active = False
            current = db.get(RecommendationModelVersion, version)
            if current is None:
                current = RecommendationModelVersion(version=version, model_type="hybrid")
                db.add(current)
            current.active = True
            current.artifact_path = str(release)
            current.metadata_json = json.dumps(metadata)
            db.commit()
    except Exception as exc:
        print(f"Warning: release published but database model-version record was not updated: {exc}", file=sys.stderr)


def train(*, retrain_collaborative_model: bool, version: str | None = None) -> Path:
    source = resolve_artifacts()
    artifact_root = source.parent.parent if source.parent.name == "releases" else source
    version = version or datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    releases = artifact_root / "releases"
    releases.mkdir(parents=True, exist_ok=True)
    final_release = releases / version
    if final_release.exists():
        raise FileExistsError(f"Release already exists: {final_release}")

    metadata: dict[str, object] = {"source_artifacts": str(source), "content_rebuilt": False, "collaborative_retrained": retrain_collaborative_model}
    if not retrain_collaborative_model:
        # A validation-only release does not duplicate or hard-link gigabytes of
        # files. It points at the current artifact root and still records a new
        # model version for the scheduler and API.
        metadata.update(validate(source))
        activate(artifact_root, source, version, metadata)
        record_database_version(version, source, metadata)
        return source

    with tempfile.TemporaryDirectory(prefix=f"watchgrid-{version}-", dir=releases, ignore_cleanup_errors=True) as temporary:
        staging = Path(temporary) / "release"
        staging.mkdir()
        copy_base_artifacts(source, staging, retrain_collaborative_model=retrain_collaborative_model)
        if retrain_collaborative_model:
            metadata["collaborative"] = retrain_collaborative(staging)
        metadata.update(validate(staging))
        os.replace(staging, final_release)

    activate(artifact_root, final_release, version, metadata)
    record_database_version(version, final_release, metadata)
    return final_release


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Train and publish WatchGrid recommendation artifacts safely.")
    parser.add_argument("--version", help="Release identifier; defaults to UTC timestamp")
    parser.add_argument("--reuse-collaborative", action="store_true", help="Do not retrain the collaborative model")
    args = parser.parse_args()
    release_path = train(retrain_collaborative_model=not args.reuse_collaborative, version=args.version)
    print(f"Published recommendation release: {release_path}")
    print("Restart the FastAPI process to load the newly active artifacts.")
