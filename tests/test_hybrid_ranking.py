from __future__ import annotations

from app.models import UserMovieInteraction
from app.services.recommender import RecommendationService

from test_api import create_movie


def test_genre_preferences_score_matching_movies(db, regular_user):
    liked = create_movie(db, title="Liked Sci-Fi", genres='["Sci-Fi"]', embedding_row=0)
    matching = create_movie(db, title="Matching Sci-Fi", genres='["Sci-Fi"]', embedding_row=1)
    other = create_movie(db, title="Other Genre", genres='["Drama"]', embedding_row=None)
    liked.genres = '["Sci-Fi"]'
    matching.genres = '["Sci-Fi"]'
    other.genres = '["Drama"]'
    db.commit()
    interaction = UserMovieInteraction(user_id=regular_user.id, movie_id=liked.id, liked="loved")
    db.add(interaction)
    db.commit()

    scores = RecommendationService(db, artifacts=None)._genre_preference_scores([interaction], {liked.id})

    assert scores[matching.id] > 0
    assert other.id not in scores
