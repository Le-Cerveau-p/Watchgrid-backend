from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from ..dependencies import get_artifact_store, get_current_user, get_db_session
from ..models import Movie
from ..schemas.recommendation import RecommendationResponse
from ..services.recommender import RecommendationService

router = APIRouter(prefix="/api/recommendations", tags=["recommendations"])


@router.get("/home")
def home_recommendations(
    limit: int = 12,
    db: Session = Depends(get_db_session),
    artifacts=Depends(get_artifact_store),
    current_user=Depends(get_current_user),
):
    recommender = RecommendationService(db, artifacts)
    items = recommender.home_recommendations(current_user.id, limit=min(limit, 50))
    recommender.record_events(current_user.id, None, items)
    db.commit()
    return {"items": items, "total": len(items)}


@router.get("/movie/{movie_id}")
def movie_recommendations(
    movie_id: int,
    limit: int = 10,
    db: Session = Depends(get_db_session),
    artifacts=Depends(get_artifact_store),
    current_user=Depends(get_current_user),
):
    movie = db.get(Movie, movie_id)
    if movie is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Movie not found")
    recommender = RecommendationService(db, artifacts)
    items = recommender.hybrid_for_movies([movie], user_id=current_user.id, limit=min(limit, 50), exclude_watched=True)
    recommender.record_events(current_user.id, movie_id, items)
    db.commit()
    return {"movie": movie_id, "items": items, "total": len(items)}
