from __future__ import annotations

from app.services.recommender import RecommendationCandidate, RecommendationService

from test_api import create_movie


def test_root_and_health_endpoints(client):
    root = client.get("/")
    assert root.status_code == 200
    assert root.json() == {"message": "MovieRec API"}

    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"
    assert "artifacts_dir" in health.json()


def test_score_normalization_handles_empty_and_constant_scores():
    assert RecommendationService._normalize({}) == {}
    assert RecommendationService._normalize({1: 0.0, 2: 0.0}) == {1: 0.0, 2: 0.0}
    assert RecommendationService._normalize({1: 2.0, 2: 4.0}) == {1: 0.0, 2: 1.0}


def test_rank_candidates_applies_limit_and_returns_highest_score_first(db):
    first = create_movie(db, title="First", embedding_row=0)
    second = create_movie(db, title="Second", embedding_row=1)
    service = RecommendationService(db, artifacts=None)
    candidates = {
        first.id: RecommendationCandidate(first, content_score=0.2),
        second.id: RecommendationCandidate(second, content_score=0.9),
    }

    ranked = service._rank_candidates(candidates, limit=1, weights=(1.0, 0.0, 0.0))

    assert len(ranked) == 1
    assert ranked[0].movie.id == second.id
    assert ranked[0].final_score == 1.0


def test_rank_candidates_breaks_equal_scores_by_movie_id(db):
    first = create_movie(db, title="First", embedding_row=0)
    second = create_movie(db, title="Second", embedding_row=1)
    service = RecommendationService(db, artifacts=None)
    candidates = {
        second.id: RecommendationCandidate(second, content_score=1.0),
        first.id: RecommendationCandidate(first, content_score=1.0),
    }

    ranked = service._rank_candidates(candidates, limit=2, weights=(1.0, 0.0, 0.0))

    assert [item.movie.id for item in ranked] == sorted([first.id, second.id])
