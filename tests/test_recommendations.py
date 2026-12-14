from __future__ import annotations

from app.models import Notification, UserMovieInteraction, UserTasteProfile
from app.services.recommender import RecommendationService
from app.services.recommendation_metrics import ndcg_at_k, precision_at_k, recall_at_k, rmse

from test_api import auth_headers, create_movie, register_and_login


def test_recommendation_metrics_are_deterministic():
    recommended = [4, 2, 9, 8]
    relevant = {2, 8, 10}
    assert precision_at_k(recommended, relevant, 3) == 1 / 3
    assert recall_at_k(recommended, relevant, 3) == 1 / 3
    assert 0 < ndcg_at_k(recommended, relevant, 4) < 1
    assert rmse([(4.0, 5.0), (8.0, 7.0)]) == 1.0


def test_onboarding_movies_create_positive_interactions(client, db):
    first = create_movie(db, title="Inception", embedding_row=0)
    second = create_movie(db, title="Interstellar", embedding_row=1)
    response = client.post(
        "/api/auth/register",
        json={
            "email": "onboard@example.com",
            "username": "onboard",
            "password": "Password123!",
            "display_name": "On Board",
            "selected_movie_ids": [first.id, second.id],
        },
    )
    assert response.status_code == 201
    interactions = db.query(UserMovieInteraction).filter(UserMovieInteraction.user_id == response.json()["id"]).all()
    assert {item.movie_id for item in interactions} == {first.id, second.id}
    assert all(item.watched and item.liked == "loved" for item in interactions)
    profile = db.query(UserTasteProfile).filter(UserTasteProfile.user_id == response.json()["id"]).one()
    assert profile.dirty is False


def test_home_recommendations_cache_and_invalidation(client, db):
    source = create_movie(db, title="Inception", embedding_row=0, movielens_id=111)
    candidate = create_movie(db, title="Interstellar", embedding_row=1, movielens_id=222)
    token, user_id = register_and_login(client)
    db.add(UserMovieInteraction(user_id=user_id, movie_id=source.id, watched=True, liked="loved"))
    RecommendationService.mark_profile_dirty(db, user_id)
    db.commit()

    first = client.get("/api/recommendations/home", headers=auth_headers(token))
    assert first.status_code == 200
    assert first.json()["items"][0]["movie"]["id"] == candidate.id
    profile = db.get(UserTasteProfile, user_id)
    assert profile is not None and profile.dirty is False

    second = client.get("/api/recommendations/home", headers=auth_headers(token))
    assert second.status_code == 200
    assert db.query(UserTasteProfile).filter(UserTasteProfile.user_id == user_id).one().dirty is False

    marked = client.post(f"/api/movies/{candidate.id}/watched", headers=auth_headers(token), json={"liked": "liked"})
    assert marked.status_code == 200
    db.expire_all()
    assert db.query(UserTasteProfile).filter(UserTasteProfile.user_id == user_id).one().dirty is True


def test_notifications_are_private_and_track_read_state(client, db):
    token, user_id = register_and_login(client)
    db.add(Notification(
        user_id=user_id,
        notification_type="recommendation_updated",
        title="Your recommendations are ready",
        message="Your personalized recommendations have been updated.",
        link="/",
    ))
    db.commit()

    listed = client.get("/api/notifications", headers=auth_headers(token))
    assert listed.status_code == 200
    assert listed.json()["unread_count"] == 2
    notification_id = listed.json()["items"][0]["id"]

    marked = client.patch(f"/api/notifications/{notification_id}/read", headers=auth_headers(token))
    assert marked.status_code == 200
    assert marked.json()["read"] is True

    refreshed = client.get("/api/notifications", headers=auth_headers(token))
    assert refreshed.json()["unread_count"] == 1
    assert client.get("/api/notifications").status_code == 401
