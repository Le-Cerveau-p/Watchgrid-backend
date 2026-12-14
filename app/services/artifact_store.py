from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from scipy import sparse

from ..config import Settings


def _resolve_candidate_path(base: Path, value: str) -> Path:
    candidate = Path(value)
    if candidate.is_absolute():
        return candidate
    return (base / candidate).resolve()


@dataclass(slots=True)
class ArtifactStore:
    settings: Settings
    artifacts_dir: Path
    movie_indices: dict[str, int]
    movie_index: pd.Index
    collaborative_model: Any
    user_movie_matrix: sparse.csr_matrix
    faiss_index: Any
    movie_embeddings: np.ndarray
    semantic_model: Any | None

    @classmethod
    def load(cls, settings: Settings) -> "ArtifactStore":
        backend_root = settings.backend_root
        artifacts_dir = _resolve_candidate_path(backend_root, settings.artifacts_dir)
        if not artifacts_dir.exists():
            for fallback in (
                settings.project_root / "Artifact",
                settings.project_root / "artifacts",
                backend_root / "Artifact",
                backend_root / "artifacts",
            ):
                if fallback.exists():
                    artifacts_dir = fallback
                    break

        # Training publishes releases atomically through this small pointer file.
        # Keeping the pointer outside each release makes rollback a one-file change.
        active_pointer = artifacts_dir / "active.json"
        if active_pointer.exists():
            try:
                pointer = json.loads(active_pointer.read_text(encoding="utf-8"))
                release = pointer.get("release")
                candidate = (artifacts_dir / release).resolve() if release else None
                if candidate and candidate.is_relative_to(artifacts_dir.resolve()) and candidate.is_dir():
                    artifacts_dir = candidate
            except (OSError, ValueError, TypeError):
                pass

        movie_indices = joblib.load(artifacts_dir / "movie_indices.pkl")
        movie_index = joblib.load(artifacts_dir / "movie_index.pkl")
        collaborative_model = joblib.load(artifacts_dir / "collaborative_model.pkl")

        matrix_npz = np.load(artifacts_dir / "user_movie_matrix.npz", allow_pickle=True)
        user_movie_matrix = sparse.csr_matrix(
            (matrix_npz["data"], matrix_npz["indices"], matrix_npz["indptr"]),
            shape=tuple(matrix_npz["shape"].tolist()),
        )

        import faiss

        faiss_index = faiss.read_index(str(artifacts_dir / "movie_embeddings.faiss"))
        movie_embeddings = np.memmap(
            artifacts_dir / "movie_embeddings.dat",
            dtype=np.float32,
            mode="r",
            shape=(faiss_index.ntotal, faiss_index.d),
        )

        semantic_model = None
        try:
            from sentence_transformers import SentenceTransformer

            semantic_model = SentenceTransformer(settings.sentence_transformer_model)
        except Exception:
            semantic_model = None

        return cls(
            settings=settings,
            artifacts_dir=artifacts_dir,
            movie_indices=movie_indices,
            movie_index=movie_index,
            collaborative_model=collaborative_model,
            user_movie_matrix=user_movie_matrix,
            faiss_index=faiss_index,
            movie_embeddings=movie_embeddings,
            semantic_model=semantic_model,
        )
