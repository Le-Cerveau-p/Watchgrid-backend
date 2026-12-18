from datetime import date, datetime, timezone

from sqlalchemy import Date, DateTime, Float, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Movie(Base):
    __tablename__ = "movies"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True, autoincrement=True)
    imdb_id: Mapped[str | None] = mapped_column(String(32), unique=True, index=True, nullable=True)
    tmdb_id: Mapped[str | None] = mapped_column(String(32), unique=True, index=True, nullable=True)
    movielens_id: Mapped[int | None] = mapped_column(Integer, unique=True, index=True, nullable=True)
    title: Mapped[str] = mapped_column(String(500), index=True, nullable=False)
    overview: Mapped[str | None] = mapped_column(Text, nullable=True)
    language: Mapped[str | None] = mapped_column(String(16), index=True, nullable=True)
    release_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    release_year: Mapped[int | None] = mapped_column(Integer, index=True, nullable=True)
    vote_average: Mapped[float | None] = mapped_column(Float, nullable=True, default=0.0)
    vote_count: Mapped[int | None] = mapped_column(Integer, nullable=True, default=0)
    runtime: Mapped[int | None] = mapped_column(Integer, nullable=True)
    director: Mapped[str | None] = mapped_column(String(255), nullable=True)
    writer: Mapped[str | None] = mapped_column(Text, nullable=True)
    cast: Mapped[str | None] = mapped_column(Text, nullable=True)
    genres: Mapped[str | None] = mapped_column(Text, nullable=True)
    poster_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    backdrop_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    embedding_row: Mapped[int | None] = mapped_column(Integer, index=True, nullable=True, unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    interactions = relationship("UserMovieInteraction", back_populates="movie", cascade="all, delete-orphan")
    comments = relationship("MovieComment", back_populates="movie", cascade="all, delete-orphan")
    reviews = relationship("MovieReview", back_populates="movie", cascade="all, delete-orphan")
    recommendation_events = relationship(
        "RecommendationEvent",
        foreign_keys="RecommendationEvent.recommended_movie_id",
        back_populates="movie",
    )
