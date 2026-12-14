from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import EmailStr
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..dependencies import get_artifact_store, get_current_user, get_db_session
from ..models import Movie, User, UserMovieInteraction
from ..schemas.auth import LoginRequest, RegisterRequest, TokenResponse
from ..schemas.user import UserRead
from ..security import create_access_token, hash_password, verify_password
from ..services.recommender import RecommendationService

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.get("/availability")
def availability(email: EmailStr, username: str, db: Session = Depends(get_db_session)):
    email_taken = db.scalar(select(User.id).where(func.lower(User.email) == str(email).lower())) is not None
    username_taken = db.scalar(select(User.id).where(func.lower(User.username) == username.lower())) is not None
    return {
        "available": not email_taken and not username_taken,
        "email_available": not email_taken,
        "username_available": not username_taken,
    }


@router.post("/register", response_model=UserRead, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, db: Session = Depends(get_db_session), artifacts=Depends(get_artifact_store)):
    existing = db.scalar(
        select(User).where(
            (func.lower(User.email) == payload.email.lower())
            | (func.lower(User.username) == payload.username.lower())
        )
    )
    if existing:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Email or username already exists")

    user = User(
        email=payload.email.lower(),
        username=payload.username,
        display_name=payload.display_name,
        avatar_url=payload.avatar_url,
        password_hash=hash_password(payload.password),
    )
    db.add(user)
    selected_ids = list(dict.fromkeys(payload.selected_movie_ids))[:10]
    selected_movies = db.scalars(select(Movie).where(Movie.id.in_(selected_ids))).all() if selected_ids else []
    for movie in selected_movies:
        db.add(UserMovieInteraction(user=user, movie=movie, watched=True, liked="loved"))
    db.commit()
    db.refresh(user)
    # Generate the first cache before the registration response, so the home page
    # can show personalized results immediately after the automatic login.
    recommender = RecommendationService(db, artifacts)
    initial_recommendations = recommender.home_recommendations(user.id, limit=12)
    recommender.record_events(user.id, None, initial_recommendations)
    db.commit()
    return user


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db_session)):
    user = db.scalar(
        select(User).where(
            (func.lower(User.email) == payload.username_or_email.lower())
            | (func.lower(User.username) == payload.username_or_email.lower())
        )
    )
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is disabled")

    return TokenResponse(access_token=create_access_token(user.id, user.is_admin))


@router.get("/me", response_model=UserRead)
def me(current_user: User = Depends(get_current_user)):
    return current_user
