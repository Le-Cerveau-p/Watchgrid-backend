from dataclasses import asdict

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..dependencies import get_db_session, require_admin
from ..models import Movie, MovieComment, MovieRequest, RecommendationEvent, SearchHistory, User, UserMovieInteraction
from ..schemas.movie import MovieBase
from ..services.movie_service import MovieService, movie_to_dict
from ..services.notification_service import NotificationService
from ..services.movie_sync import sync_from_tmdb
from ..services.index_rebuild import rebuild_movie_index, rebuild_status

router = APIRouter(prefix="/api/admin", tags=["admin"])


@router.get("/stats")
def stats(db: Session = Depends(get_db_session), _: User = Depends(require_admin)):
    return {
        "users": db.scalar(select(func.count(User.id))) or 0,
        "active_users": db.scalar(select(func.count(User.id)).where(User.is_active.is_(True))) or 0,
        "movies": db.scalar(select(func.count(Movie.id))) or 0,
        "requests": db.scalar(select(func.count(MovieRequest.id))) or 0,
        "comments": db.scalar(select(func.count(MovieComment.id))) or 0,
        "searches": db.scalar(select(func.count(SearchHistory.id))) or 0,
        "recommendation_events": db.scalar(select(func.count(RecommendationEvent.id))) or 0,
    }


@router.get("/users")
def list_users(db: Session = Depends(get_db_session), _: User = Depends(require_admin)):
    users = db.scalars(select(User).order_by(User.created_at.desc())).all()
    results = []
    for user in users:
        watched_count = db.scalar(
            select(func.count()).select_from(UserMovieInteraction).where(
                UserMovieInteraction.user_id == user.id,
                UserMovieInteraction.watched.is_(True),
            )
        ) or 0
        liked_count = db.scalar(
            select(func.count()).select_from(UserMovieInteraction).where(
                UserMovieInteraction.user_id == user.id,
                UserMovieInteraction.liked.is_not(None),
            )
        ) or 0
        results.append(
            {
                "id": user.id,
                "email": user.email,
                "username": user.username,
                "display_name": user.display_name,
                "avatar_url": user.avatar_url,
                "is_active": user.is_active,
                "is_admin": user.is_admin,
                "created_at": user.created_at,
                "updated_at": user.updated_at,
                "watched_count": watched_count,
                "liked_count": liked_count,
            }
        )
    return results


@router.patch("/users/{user_id}")
def update_user(user_id: str, is_active: bool | None = None, is_admin: bool | None = None, db: Session = Depends(get_db_session), _: User = Depends(require_admin)):
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    if is_active is not None:
        user.is_active = is_active
    if is_admin is not None:
        user.is_admin = is_admin
    db.commit()
    return {"detail": "User updated"}


@router.delete("/users/{user_id}")
def delete_user(user_id: str, db: Session = Depends(get_db_session), _: User = Depends(require_admin)):
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    db.delete(user)
    db.commit()
    return {"detail": "User deleted"}


@router.get("/movies")
def list_movies(db: Session = Depends(get_db_session), _: User = Depends(require_admin)):
    movies = db.scalars(select(Movie).order_by(Movie.created_at.desc())).all()
    return [movie_to_dict(movie, include_internal=True) for movie in movies]


@router.post("/movies")
def create_movie(movie: MovieBase, db: Session = Depends(get_db_session), _: User = Depends(require_admin)):
    service = MovieService(db)
    created = service.upsert_movie(movie.model_dump())
    db.commit()
    db.refresh(created)
    NotificationService.movie_added(db, created)
    db.commit()
    return movie_to_dict(created, include_internal=True)


@router.post("/movies/sync")
def sync_movie_catalog(request: Request, background_tasks: BackgroundTasks, pages: int = 1, db: Session = Depends(get_db_session), _: User = Depends(require_admin)):
    if pages < 1 or pages > 10:
        raise HTTPException(status_code=400, detail="pages must be between 1 and 10")
    try:
        result = sync_from_tmdb(db, pages=pages)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    background_tasks.add_task(rebuild_movie_index, request.app)
    return {**asdict(result), "index_rebuild": "queued"}


@router.get("/movies/sync/status")
def movie_sync_status(db: Session = Depends(get_db_session), _: User = Depends(require_admin)):
    return rebuild_status()


@router.patch("/movies/{movie_id}")
def update_movie(movie_id: int, payload: MovieBase, db: Session = Depends(get_db_session), _: User = Depends(require_admin)):
    movie = db.get(Movie, movie_id)
    if movie is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Movie not found")
    for key, value in payload.model_dump().items():
        if hasattr(movie, key) and value is not None:
            setattr(movie, key, value)
    db.commit()
    db.refresh(movie)
    return movie_to_dict(movie, include_internal=True)


@router.delete("/movies/{movie_id}")
def delete_movie(movie_id: int, db: Session = Depends(get_db_session), _: User = Depends(require_admin)):
    movie = db.get(Movie, movie_id)
    if movie is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Movie not found")
    db.delete(movie)
    db.commit()
    return {"detail": "Movie deleted"}


@router.get("/requests")
def admin_requests(db: Session = Depends(get_db_session), _: User = Depends(require_admin)):
    return db.scalars(select(MovieRequest).order_by(MovieRequest.created_at.desc())).all()


@router.get("/search-history")
def search_history(db: Session = Depends(get_db_session), _: User = Depends(require_admin)):
    return db.scalars(select(SearchHistory).order_by(SearchHistory.created_at.desc()).limit(200)).all()


@router.get("/recommendation-events")
def recommendation_events(db: Session = Depends(get_db_session), _: User = Depends(require_admin)):
    return db.scalars(select(RecommendationEvent).order_by(RecommendationEvent.created_at.desc()).limit(200)).all()


@router.get("/activity")
def activity_logs(db: Session = Depends(get_db_session), _: User = Depends(require_admin)):
    search_logs = [
        {
            "timestamp": row.created_at,
            "user": row.user_id,
            "action": f"Search: {row.search_type}",
            "target": row.query,
        }
        for row in db.scalars(select(SearchHistory).order_by(SearchHistory.created_at.desc()).limit(50)).all()
    ]
    rec_logs = [
        {
            "timestamp": row.created_at,
            "user": row.user_id,
            "action": f"Recommendation: {row.recommendation_type}",
            "target": row.recommended_movie_id,
        }
        for row in db.scalars(select(RecommendationEvent).order_by(RecommendationEvent.created_at.desc()).limit(50)).all()
    ]
    return sorted(search_logs + rec_logs, key=lambda item: item["timestamp"], reverse=True)
