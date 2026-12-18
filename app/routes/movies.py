from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..dependencies import get_artifact_store, get_current_user, get_db_session
from ..models import Movie, User, UserMovieInteraction
from ..schemas.movie import MovieInteractionRequest, MovieListResponse, MovieRead
from ..services.movie_service import MovieService, movie_to_dict
from ..services.recommender import RecommendationService

router = APIRouter(prefix="/api/movies", tags=["movies"])


@router.get("/filters")
def movie_filters(db: Session = Depends(get_db_session)):
    movies = db.scalars(select(Movie)).all()
    genres = sorted({genre.strip() for movie in movies for genre in (movie.genres or "").replace("[", "").replace("]", "").replace('"', "").split(",") if genre.strip()})
    languages = sorted({movie.language for movie in movies if movie.language})
    return {"genres": genres, "languages": languages}


@router.get("", response_model=MovieListResponse)
def list_movies(
    query: str | None = None,
    genre: str | None = None,
    director: str | None = None,
    cast_member: str | None = None,
    release_year: int | None = None,
    min_rating: float | None = None,
    limit: int = 20,
    offset: int = 0,
    sort: str = "rating",
    db: Session = Depends(get_db_session),
):
    service = MovieService(db)
    items, total = service.list_movies(
        query=query,
        genre=genre,
        director=director,
        cast_member=cast_member,
        release_year=release_year,
        min_rating=min_rating,
        limit=min(limit, 100),
        offset=max(offset, 0),
        order_by=sort,
    )
    return {
        "items": [movie_to_dict(movie, include_internal=True) for movie in items],
        "total": total,
        "limit": limit,
        "offset": offset,
    }


@router.get("/{movie_id}", response_model=MovieRead)
def get_movie(movie_id: int, db: Session = Depends(get_db_session)):
    movie = db.get(Movie, movie_id)
    if movie is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Movie not found")
    return movie


def _upsert_interaction(
    db: Session,
    user: User,
    movie_id: int,
    payload: MovieInteractionRequest,
    watched: bool,
):
    service = MovieService(db)
    interaction = service.set_interaction(
        user_id=user.id,
        movie_id=movie_id,
        watched=watched if payload.watched is None else payload.watched,
        liked=payload.liked,
        rating=payload.rating,
        in_list=payload.in_list,
        watched_at=datetime.now(timezone.utc) if watched else None,
    )
    RecommendationService.mark_profile_dirty(db, user.id)
    db.commit()
    db.refresh(interaction)
    return interaction


@router.post("/{movie_id}/watched")
def mark_watched(
    movie_id: int,
    payload: MovieInteractionRequest,
    db: Session = Depends(get_db_session),
    current_user: User = Depends(get_current_user),
    artifacts=Depends(get_artifact_store),
):
    movie = db.get(Movie, movie_id)
    if movie is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Movie not found")

    interaction = _upsert_interaction(db, current_user, movie_id, payload, watched=True)
    recommender = RecommendationService(db, artifacts)
    recommendations = []
    if getattr(payload, "recommend_similar", False):
        recommendations = recommender.content_similar_movies(movie_id, limit=10)
        recommender.record_events(current_user.id, movie_id, recommendations)
        db.commit()
    return {
        "interaction": {
            "id": interaction.id,
            "movie_id": interaction.movie_id,
            "watched": interaction.watched,
            "liked": interaction.liked,
            "rating": interaction.rating,
            "in_list": interaction.in_list,
        },
        "recommendations": recommendations,
    }


@router.delete("/{movie_id}/watched")
def unmark_watched(
    movie_id: int,
    db: Session = Depends(get_db_session),
    current_user: User = Depends(get_current_user),
):
    interaction = db.scalar(
        select(UserMovieInteraction).where(
            UserMovieInteraction.user_id == current_user.id,
            UserMovieInteraction.movie_id == movie_id,
        )
    )
    if interaction is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Interaction not found")
    interaction.watched = False
    interaction.liked = None
    interaction.rating = None
    interaction.watched_at = None
    RecommendationService.mark_profile_dirty(db, current_user.id)
    db.commit()
    return {"detail": "Removed watched flag"}


@router.post("/{movie_id}/list")
def add_to_list(
    movie_id: int,
    db: Session = Depends(get_db_session),
    current_user: User = Depends(get_current_user),
):
    movie = db.get(Movie, movie_id)
    if movie is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Movie not found")
    service = MovieService(db)
    interaction = service.set_interaction(user_id=current_user.id, movie_id=movie_id, in_list=True)
    RecommendationService.mark_profile_dirty(db, current_user.id)
    db.commit()
    db.refresh(interaction)
    return {"detail": "Added to list"}


@router.delete("/{movie_id}/list")
def remove_from_list(
    movie_id: int,
    db: Session = Depends(get_db_session),
    current_user: User = Depends(get_current_user),
):
    interaction = db.scalar(
        select(UserMovieInteraction).where(
            UserMovieInteraction.user_id == current_user.id,
            UserMovieInteraction.movie_id == movie_id,
        )
    )
    if interaction is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Interaction not found")
    interaction.in_list = False
    RecommendationService.mark_profile_dirty(db, current_user.id)
    db.commit()
    return {"detail": "Removed from list"}


@router.get("/{movie_id}/similar")
def similar_movies(
    movie_id: int,
    limit: int = 10,
    db: Session = Depends(get_db_session),
    artifacts=Depends(get_artifact_store),
):
    recommender = RecommendationService(db, artifacts)
    return {"items": recommender.content_similar_movies(movie_id, limit=min(limit, 50))}


@router.get("/{movie_id}/also-liked")
def also_liked_movies(
    movie_id: int,
    limit: int = 10,
    db: Session = Depends(get_db_session),
    artifacts=Depends(get_artifact_store),
):
    recommender = RecommendationService(db, artifacts)
    return {"items": recommender.collaborative_similar_movies(movie_id, limit=min(limit, 50))}
