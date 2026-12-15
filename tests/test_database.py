from __future__ import annotations

import pytest
from sqlalchemy.exc import IntegrityError

from app.models import Movie, UserMovieInteraction

from test_api import create_movie


def test_persistent_movie_and_interaction_relationships(db, regular_user):
    movie = create_movie(db, title="Persistent Movie", movielens_id=9001)
    interaction = UserMovieInteraction(
        user_id=regular_user.id,
        movie_id=movie.id,
        watched=True,
        liked="loved",
        rating=9.0,
    )
    db.add(interaction)
    db.commit()

    stored_movie = db.get(Movie, movie.id)
    stored_interaction = db.get(UserMovieInteraction, interaction.id)

    assert stored_movie is not None
    assert stored_interaction is not None
    assert stored_interaction.user_id == regular_user.id
    assert stored_interaction.movie.title == "Persistent Movie"
    assert stored_interaction.rating == 9.0


def test_user_cannot_have_duplicate_movie_interactions(db, regular_user):
    movie = create_movie(db, title="Unique Interaction Movie", movielens_id=9002)
    db.add(UserMovieInteraction(user_id=regular_user.id, movie_id=movie.id, watched=True))
    db.commit()

    db.add(UserMovieInteraction(user_id=regular_user.id, movie_id=movie.id, watched=True))
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()
