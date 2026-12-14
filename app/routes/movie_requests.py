from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..dependencies import get_current_user, get_db_session, require_admin
from ..models import MovieRequest, User
from ..schemas.movie import MovieRequestCreate
from ..services.notification_service import NotificationService

router = APIRouter(prefix="/api/movie-requests", tags=["movie-requests"])


@router.post("", status_code=status.HTTP_201_CREATED)
def create_movie_request(
    payload: MovieRequestCreate,
    db: Session = Depends(get_db_session),
    current_user: User = Depends(get_current_user),
):
    request = MovieRequest(
        user_id=current_user.id,
        title=payload.title,
        release_year=payload.release_year,
        external_url=payload.external_url,
        director=payload.director,
        reason=payload.reason,
    )
    db.add(request)
    db.commit()
    db.refresh(request)
    return request


@router.get("/me")
def my_requests(db: Session = Depends(get_db_session), current_user: User = Depends(get_current_user)):
    return db.scalars(select(MovieRequest).where(MovieRequest.user_id == current_user.id).order_by(MovieRequest.created_at.desc())).all()


@router.get("")
def list_requests(db: Session = Depends(get_db_session), _: User = Depends(require_admin)):
    return db.scalars(select(MovieRequest).order_by(MovieRequest.created_at.desc())).all()


@router.patch("/{request_id}")
def update_request_status(
    request_id: int,
    status_value: str,
    admin_note: str | None = None,
    db: Session = Depends(get_db_session),
    _: User = Depends(require_admin),
):
    request = db.get(MovieRequest, request_id)
    if request is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Request not found")
    allowed = {"pending", "under_review", "approved", "added", "rejected"}
    if status_value not in allowed:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Invalid status")
    request.status = status_value
    if admin_note is not None:
        request.admin_note = admin_note
    NotificationService.request_updated(db, request, status_value)
    db.commit()
    db.refresh(request)
    return request
