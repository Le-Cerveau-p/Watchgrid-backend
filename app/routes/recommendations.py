from fastapi import APIRouter, Depends, HTTPException, Request, status
import logging
import time
from sqlalchemy.orm import Session

from ..dependencies import get_artifact_store, get_current_user, get_db_session
from ..models import Movie
from ..services.recommender import RecommendationService

router = APIRouter(prefix="/api/recommendations", tags=["recommendations"])
logger = logging.getLogger("watchgrid.recommendations")


@router.get("/home")
def home_recommendations(
    request: Request,
    limit: int = 12,
    db: Session = Depends(get_db_session),
    artifacts=Depends(get_artifact_store),
    current_user=Depends(get_current_user),
):
    recommender = RecommendationService(db, artifacts)
    started = time.perf_counter()
    request_id = getattr(request.state, "request_id", None)
    try:
        items = recommender.home_recommendations(current_user.id, limit=min(limit, 50))
    except Exception as exc:
        logger.exception("recommendation_failed", extra={"request_id": request_id, "error_type": type(exc).__name__})
        raise
    finally:
        logger.info("recommendation_completed", extra={"request_id": request_id, "duration_ms": round((time.perf_counter() - started) * 1000, 2)})
    recommender.record_events(current_user.id, None, items)
    db.commit()
    return {"items": items, "total": len(items)}


@router.get("/movie/{movie_id}")
def movie_recommendations(
    request: Request,
    movie_id: int,
    limit: int = 10,
    db: Session = Depends(get_db_session),
    artifacts=Depends(get_artifact_store),
    current_user=Depends(get_current_user),
):
    started = time.perf_counter()
    request_id = getattr(request.state, "request_id", None)
    try:
        movie = db.get(Movie, movie_id)
        if movie is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Movie not found")
        recommender = RecommendationService(db, artifacts)
        items = recommender.hybrid_for_movies([movie], user_id=current_user.id, limit=min(limit, 50), exclude_watched=True)
    except Exception as exc:
        logger.exception("recommendation_failed", extra={"request_id": request_id, "error_type": type(exc).__name__})
        raise
    finally:
        logger.info("recommendation_completed", extra={"request_id": request_id, "duration_ms": round((time.perf_counter() - started) * 1000, 2)})
    recommender.record_events(current_user.id, movie_id, items)
    db.commit()
    return {"movie": movie_id, "items": items, "total": len(items)}
