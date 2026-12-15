from app.services.movie_provider import TmdbProvider
from app.services.movie_sync import sync_movies
from app.models import Movie


class FakeProvider:
    def discover(self, *, pages=1):
        return [
            {"id": 101, "title": "New Movie", "overview": "A new film", "release_date": "2026-01-02", "vote_average": 8.0, "vote_count": 100},
            {"id": 101, "title": "New Movie", "overview": "Updated overview", "release_date": "2026-01-02", "vote_average": 8.1, "vote_count": 110},
            {"id": None, "title": "Invalid"},
        ]

    normalize = staticmethod(TmdbProvider.normalize)


def test_movie_sync_is_idempotent_and_skips_invalid_rows(db):
    result = sync_movies(db, FakeProvider())

    assert result.discovered == 3
    assert result.added == 1
    assert result.updated == 1
    assert result.skipped == 1

    movie = db.query(Movie).one()
    assert movie.tmdb_id == "101"
    assert movie.overview == "Updated overview"
