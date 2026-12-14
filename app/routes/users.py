from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..dependencies import get_current_user, get_db_session
from ..models import Movie, User, UserMovieInteraction
from ..schemas.movie import MovieRead
from ..schemas.user import UserRead, UserUpdate
from ..services.movie_service import movie_to_dict

router = APIRouter(prefix="/api/users", tags=["users"])


@router.get("/me", response_model=UserRead)
def get_me(current_user: User = Depends(get_current_user)):
    return current_user


@router.patch("/me", response_model=UserRead)
def update_me(payload: UserUpdate, db: Session = Depends(get_db_session), current_user: User = Depends(get_current_user)):
    if payload.display_name is not None:
        current_user.display_name = payload.display_name
    if payload.avatar_url is not None:
        current_user.avatar_url = payload.avatar_url
    db.commit()
    db.refresh(current_user)
    return current_user


@router.get("/me/interactions")
def my_interactions(db: Session = Depends(get_db_session), current_user: User = Depends(get_current_user)):
    interactions = db.scalars(
        select(UserMovieInteraction).where(UserMovieInteraction.user_id == current_user.id).order_by(UserMovieInteraction.updated_at.desc())
    ).all()
    return [
        {
            "id": interaction.id,
            "watched": interaction.watched,
            "liked": interaction.liked,
            "rating": interaction.rating,
            "in_list": interaction.in_list,
            "watched_at": interaction.watched_at,
            "movie": movie_to_dict(interaction.movie) if interaction.movie else None,
        }
        for interaction in interactions
    ]


@router.get("/me/list")
def my_list(db: Session = Depends(get_db_session), current_user: User = Depends(get_current_user)):
    interactions = db.scalars(
        select(UserMovieInteraction)
        .where(UserMovieInteraction.user_id == current_user.id, UserMovieInteraction.in_list.is_(True))
        .order_by(UserMovieInteraction.updated_at.desc())
    ).all()
    return [movie_to_dict(interaction.movie) for interaction in interactions if interaction.movie]


@router.get("/{user_id}", response_model=UserRead)
def get_user_profile(user_id: str, db: Session = Depends(get_db_session), current_user: User = Depends(get_current_user)):
    if current_user.id != user_id and not current_user.is_admin:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Forbidden")
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    return user
