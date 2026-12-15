from __future__ import annotations

import json

import numpy as np

from app.models import UserMovieInteraction
from app.services.recommender import RecommendationService

from test_api import create_movie


def make_service(db):
    class Artifacts:
        movie_indices = {}
        movie_embeddings = np.array([[1.0, 0.0], [0.0, 1.0]], dtype=np.float32)

    return RecommendationService(db, Artifacts())


def test_profile_for_user_with_no_ratings_is_empty(db, regular_user):
    service = make_service(db)

    assert service.preference_profile_vector([]) is None


def test_profile_for_one_liked_movie_is_normalized(db, regular_user):
    movie = create_movie(db, title="Liked Movie", embedding_row=0)
    interaction = UserMovieInteraction(user_id=regular_user.id, movie_id=movie.id, liked="loved")
    db.add(interaction)
    db.commit()

    vector = make_service(db).preference_profile_vector([interaction])

    assert vector is not None
    assert np.allclose(vector, [1.0, 0.0])
    assert np.isclose(np.linalg.norm(vector), 1.0)


def test_profile_for_multiple_ratings_blends_movie_vectors(db, regular_user):
    first = create_movie(db, title="First Preference", embedding_row=0)
    second = create_movie(db, title="Second Preference", embedding_row=1)
    interactions = [
        UserMovieInteraction(user_id=regular_user.id, movie_id=first.id, rating=9.0),
        UserMovieInteraction(user_id=regular_user.id, movie_id=second.id, rating=7.0),
    ]
    db.add_all(interactions)
    db.commit()

    vector = make_service(db).preference_profile_vector(interactions)

    assert vector is not None
    assert vector[0] > vector[1] > 0
    assert np.isclose(np.linalg.norm(vector), 1.0)


def test_conflicting_preferences_preserve_positive_and_negative_signals(db, regular_user):
    first = create_movie(db, title="Loved Movie", embedding_row=0)
    second = create_movie(db, title="Disliked Movie", embedding_row=1)
    interactions = [
        UserMovieInteraction(user_id=regular_user.id, movie_id=first.id, liked="loved"),
        UserMovieInteraction(user_id=regular_user.id, movie_id=second.id, liked="disliked"),
    ]
    db.add_all(interactions)
    db.commit()

    vector = make_service(db).preference_profile_vector(interactions)

    assert vector is not None
    assert vector[0] > 0
    assert vector[1] < 0


def test_home_generation_persists_profile_embedding(db, regular_user):
    movie = create_movie(db, title="Profile Movie", embedding_row=0)
    interaction = UserMovieInteraction(user_id=regular_user.id, movie_id=movie.id, liked="loved")
    db.add(interaction)
    db.commit()
    service = make_service(db)

    profile = service._profile(regular_user.id, [interaction])

    assert profile.profile_embedding is not None
    assert len(json.loads(profile.profile_embedding)) == 2
