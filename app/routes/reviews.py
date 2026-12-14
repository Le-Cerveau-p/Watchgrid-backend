from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..dependencies import get_current_user, get_db_session
from ..models import Movie, MovieComment, User
from ..schemas.review import CommentCreate, CommentRead, CommentUpdate

router = APIRouter(prefix="/api", tags=["reviews"])


@router.get("/movies/{movie_id}/reviews")
def list_movie_comments(movie_id: int, db: Session = Depends(get_db_session)):
    comments = db.scalars(
        select(MovieComment).where(MovieComment.movie_id == movie_id).order_by(MovieComment.created_at.desc())
    ).all()
    return [
        {
            "id": comment.id,
            "user_id": comment.user_id,
            "movie_id": comment.movie_id,
            "comment": comment.comment,
            "created_at": comment.created_at,
            "updated_at": comment.updated_at,
            "author_name": comment.user.display_name if comment.user else None,
            "author_avatar": comment.user.avatar_url if comment.user else None,
        }
        for comment in comments
    ]


@router.post("/movies/{movie_id}/reviews", status_code=status.HTTP_201_CREATED)
def create_movie_comment(
    movie_id: int,
    payload: CommentCreate,
    db: Session = Depends(get_db_session),
    current_user: User = Depends(get_current_user),
):
    movie = db.get(Movie, movie_id)
    if movie is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Movie not found")
    comment = MovieComment(user_id=current_user.id, movie_id=movie_id, comment=payload.comment)
    db.add(comment)
    db.commit()
    db.refresh(comment)
    return {
        "id": comment.id,
        "user_id": comment.user_id,
        "movie_id": comment.movie_id,
        "comment": comment.comment,
        "created_at": comment.created_at,
        "updated_at": comment.updated_at,
    }


@router.put("/reviews/{review_id}")
def update_movie_comment(
    review_id: int,
    payload: CommentUpdate,
    db: Session = Depends(get_db_session),
    current_user: User = Depends(get_current_user),
):
    comment = db.get(MovieComment, review_id)
    if comment is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Comment not found")
    if comment.user_id != current_user.id and not current_user.is_admin:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Forbidden")
    comment.comment = payload.comment
    db.commit()
    db.refresh(comment)
    return {"detail": "Comment updated"}


@router.delete("/reviews/{review_id}")
def delete_movie_comment(
    review_id: int,
    db: Session = Depends(get_db_session),
    current_user: User = Depends(get_current_user),
):
    comment = db.get(MovieComment, review_id)
    if comment is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Comment not found")
    if comment.user_id != current_user.id and not current_user.is_admin:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Forbidden")
    db.delete(comment)
    db.commit()
    return {"detail": "Comment deleted"}
