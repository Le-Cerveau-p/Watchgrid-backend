from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.database import Base, SessionLocal, engine
from app.models import User
from app.security import hash_password
from app.services.artifact_store import ArtifactStore
from app.services.cache_registry import get_cache


class FakeSemanticModel:
    def encode(self, texts, normalize_embeddings=True):
        return np.ones((len(texts), 384), dtype=np.float32)


class FakeFaissIndex:
    def __init__(self):
        self.ntotal = 2
        self.d = 384

    def search(self, vectors, k):
        scores = np.array([[0.99, 0.75][:k]], dtype=np.float32)
        indices = np.array([[0, 1][:k]], dtype=np.int64)
        return scores, indices


class FakeCollaborativeModel:
    def kneighbors(self, row, n_neighbors=2):
        distances = np.array([[0.0, 0.2][:n_neighbors]], dtype=np.float32)
        indices = np.array([[0, 1][:n_neighbors]], dtype=np.int64)
        return distances, indices


class FakeMovieIndex:
    def __init__(self):
        self._values = [111, 222]

    def get_loc(self, movie_lens_id):
        return self._values.index(movie_lens_id)

    def __getitem__(self, index):
        return self._values[index]


class FakeArtifactStore:
    def __init__(self):
        self.artifacts_dir = Path(".")
        self.movie_indices = {"inception": 0, "interstellar": 1}
        self.movie_index = FakeMovieIndex()
        self.collaborative_model = FakeCollaborativeModel()
        self.user_movie_matrix = None
        self.faiss_index = FakeFaissIndex()
        self.movie_embeddings = np.zeros((2, 384), dtype=np.float32)
        self.semantic_model = FakeSemanticModel()


ArtifactStore.load = classmethod(lambda cls, settings: FakeArtifactStore())

from app.main import app  # noqa: E402


@pytest.fixture(autouse=True)
def reset_database():
    get_cache().clear()
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)
    get_cache().clear()


@pytest.fixture()
def client():
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def db():
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def admin_user(db):
    user = User(
        email="admin@example.com",
        username="admin",
        display_name="Admin User",
        password_hash=hash_password("Password123!"),
        is_admin=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@pytest.fixture()
def regular_user(db):
    user = User(
        email="user@example.com",
        username="user",
        display_name="Regular User",
        password_hash=hash_password("Password123!"),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user
