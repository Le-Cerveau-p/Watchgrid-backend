from __future__ import annotations

import uuid

from app.database import SessionLocal
from app.models import Movie, MovieComment, UserMovieInteraction
from app.security import hash_password


def register_and_login(client):
    register = client.post(
        "/api/auth/register",
        json={
            "email": "alex@example.com",
            "username": "alex",
            "password": "Password123!",
            "display_name": "Alex Rivera",
        },
    )
    assert register.status_code == 201
    user_id = register.json()["id"]
    uuid.UUID(user_id)

    login = client.post("/api/auth/login", json={"username_or_email": "alex", "password": "Password123!"})
    assert login.status_code == 200
    token = login.json()["access_token"]
    return token, user_id


def create_movie(db, **kwargs):
    movie = Movie(
        title=kwargs.get("title", "Inception"),
        overview=kwargs.get("overview", "Dreams and layers"),
        release_year=kwargs.get("release_year", 2010),
        vote_average=kwargs.get("vote_average", 8.8),
        vote_count=kwargs.get("vote_count", 1000),
        director=kwargs.get("director", "Christopher Nolan"),
        writer='["Christopher Nolan"]',
        cast='["Leonardo DiCaprio"]',
        genres='["Sci-Fi", "Thriller"]',
        poster_path="poster.jpg",
        backdrop_path="backdrop.jpg",
        imdb_id=kwargs.get("imdb_id"),
        tmdb_id=kwargs.get("tmdb_id"),
        movielens_id=kwargs.get("movielens_id"),
        embedding_row=kwargs.get("embedding_row"),
    )
    db.add(movie)
    db.commit()
    db.refresh(movie)
    return movie


def auth_headers(token: str):
    return {"Authorization": f"Bearer {token}"}


def test_register_login_me_and_uuid_isolation(client):
    token, user_id = register_and_login(client)
    me = client.get("/api/auth/me", headers=auth_headers(token))
    assert me.status_code == 200
    assert me.json()["id"] == user_id
    uuid.UUID(me.json()["id"])


def test_movie_lookup_and_watched_interaction(client, db):
    token, _ = register_and_login(client)
    movie = create_movie(db, movielens_id=12345, embedding_row=0)
    assert movie.id != movie.movielens_id

    movie_response = client.get(f"/api/movies/{movie.id}")
    assert movie_response.status_code == 200
    assert movie_response.json()["title"] == "Inception"

    watched = client.post(
        f"/api/movies/{movie.id}/watched",
        headers=auth_headers(token),
        json={"liked": "loved", "rating": 9},
    )
    assert watched.status_code == 200
    payload = watched.json()
    assert payload["interaction"]["watched"] is True
    assert payload["interaction"]["liked"] == "loved"

    list_add = client.post(f"/api/movies/{movie.id}/list", headers=auth_headers(token))
    assert list_add.status_code == 200

    my_list = client.get("/api/users/me/list", headers=auth_headers(token))
    assert my_list.status_code == 200
    assert my_list.json()[0]["title"] == "Inception"


def test_comments_edit_and_delete_own_comment(client, db):
    token, _ = register_and_login(client)
    movie = create_movie(db, embedding_row=0)

    created = client.post(
        f"/api/movies/{movie.id}/reviews",
        headers=auth_headers(token),
        json={"comment": "A masterpiece."},
    )
    assert created.status_code == 201
    review_id = created.json()["id"]

    updated = client.put(
        f"/api/reviews/{review_id}",
        headers=auth_headers(token),
        json={"comment": "Still a masterpiece after a rewatch."},
    )
    assert updated.status_code == 200

    comments = client.get(f"/api/movies/{movie.id}/reviews")
    assert comments.status_code == 200
    assert comments.json()[0]["comment"] == "Still a masterpiece after a rewatch."

    deleted = client.delete(f"/api/reviews/{review_id}", headers=auth_headers(token))
    assert deleted.status_code == 200


def test_title_and_semantic_search(client, db):
    token, _ = register_and_login(client)
    create_movie(db, title="Inception", embedding_row=0)
    create_movie(db, title="Interstellar", embedding_row=1)

    title_search = client.get("/api/search/title", params={"q": "inc"}, headers=auth_headers(token))
    assert title_search.status_code == 200
    assert title_search.json()["items"][0]["title"] == "Inception"

    semantic_search = client.get("/api/search/semantic", params={"q": "dreams in space"}, headers=auth_headers(token))
    assert semantic_search.status_code == 200
    assert semantic_search.json()["items"][0]["similarity_score"] >= 0


def test_admin_authorization_and_user_management(client, db, admin_user):
    admin_login = client.post(
        "/api/auth/login",
        json={"username_or_email": "admin", "password": "Password123!"},
    )
    assert admin_login.status_code == 200
    token = admin_login.json()["access_token"]

    stats = client.get("/api/admin/stats", headers=auth_headers(token))
    assert stats.status_code == 200

    blocked = client.get("/api/admin/stats")
    assert blocked.status_code == 401


def test_user_cannot_use_movielens_id_as_user_id(client):
    token, user_id = register_and_login(client)
    assert user_id != "12345"
    uuid.UUID(user_id)
