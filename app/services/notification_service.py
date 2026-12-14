from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Movie, Notification, User, UserMovieInteraction, UserTasteProfile
from .movie_service import _json_list


class NotificationService:
    @staticmethod
    def create(
        db: Session,
        *,
        user_id: str,
        notification_type: str,
        title: str,
        message: str,
        link: str | None = None,
        movie_id: int | None = None,
        request_id: int | None = None,
    ) -> Notification:
        notification = Notification(
            user_id=user_id,
            notification_type=notification_type,
            title=title,
            message=message,
            link=link,
            movie_id=movie_id,
            request_id=request_id,
        )
        db.add(notification)
        return notification

    @staticmethod
    def recommendation_updated(db: Session, user_id: str) -> None:
        NotificationService.create(
            db,
            user_id=user_id,
            notification_type="recommendation_updated",
            title="Your recommendations are ready",
            message="Your personalized recommendations have been updated.",
            link="/",
        )

    @staticmethod
    def _positive_profile_matches(movie: Movie, interaction: UserMovieInteraction) -> bool:
        source = interaction.movie
        if source is None:
            return False
        source_genres = {item.lower() for item in _json_list(source.genres)}
        movie_genres = {item.lower() for item in _json_list(movie.genres)}
        if source_genres & movie_genres:
            return True
        if movie.director and source.director and movie.director.lower() in source.director.lower():
            return True
        movie_cast = {item.lower() for item in _json_list(movie.cast)}
        source_cast = {item.lower() for item in _json_list(source.cast)}
        return bool(movie_cast & source_cast)

    @staticmethod
    def movie_added(db: Session, movie: Movie) -> None:
        users = db.scalars(select(User).where(User.is_active.is_(True))).all()
        if not users:
            return
        interactions = db.scalars(
            select(UserMovieInteraction).where(
                UserMovieInteraction.liked.in_(["loved", "liked"]),
            )
        ).all()
        by_user: dict[str, list[UserMovieInteraction]] = {}
        for interaction in interactions:
            by_user.setdefault(interaction.user_id, []).append(interaction)
        for user in users:
            if any(NotificationService._positive_profile_matches(movie, interaction) for interaction in by_user.get(user.id, [])):
                NotificationService.create(
                    db,
                    user_id=user.id,
                    notification_type="matching_movie_added",
                    title="A movie matches your taste",
                    message=f"{movie.title} was added to MovieRec.",
                    link=f"/movie/{movie.id}",
                    movie_id=movie.id,
                )

    @staticmethod
    def request_updated(db: Session, request, status_value: str) -> None:
        if status_value not in {"approved", "added"}:
            return
        title = "Your movie request was approved" if status_value == "approved" else "Your requested movie was added"
        message = f"{request.title} was approved." if status_value == "approved" else f"{request.title} is now available in MovieRec."
        NotificationService.create(
            db,
            user_id=request.user_id,
            notification_type="movie_request_updated",
            title=title,
            message=message,
            link="/my-movies",
            request_id=request.id,
        )
