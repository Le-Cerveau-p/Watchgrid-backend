"""initial schema

Revision ID: 0001_initial
Revises:
Create Date: 2026-09-06
"""

from alembic import op
import sqlalchemy as sa

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("username", sa.String(length=100), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("display_name", sa.String(length=255), nullable=False),
        sa.Column("avatar_url", sa.String(length=1024), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("1")),
        sa.Column("is_admin", sa.Boolean(), nullable=False, server_default=sa.text("0")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_users_email", "users", ["email"], unique=True)
    op.create_index("ix_users_username", "users", ["username"], unique=True)

    op.create_table(
        "movies",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("imdb_id", sa.String(length=32), nullable=True),
        sa.Column("tmdb_id", sa.String(length=32), nullable=True),
        sa.Column("movielens_id", sa.Integer(), nullable=True),
        sa.Column("title", sa.String(length=500), nullable=False),
        sa.Column("overview", sa.Text(), nullable=True),
        sa.Column("release_date", sa.Date(), nullable=True),
        sa.Column("release_year", sa.Integer(), nullable=True),
        sa.Column("vote_average", sa.Float(), nullable=True),
        sa.Column("vote_count", sa.Integer(), nullable=True),
        sa.Column("runtime", sa.Integer(), nullable=True),
        sa.Column("director", sa.String(length=255), nullable=True),
        sa.Column("writer", sa.Text(), nullable=True),
        sa.Column("cast", sa.Text(), nullable=True),
        sa.Column("genres", sa.Text(), nullable=True),
        sa.Column("poster_path", sa.Text(), nullable=True),
        sa.Column("backdrop_path", sa.Text(), nullable=True),
        sa.Column("embedding_row", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_movies_title", "movies", ["title"], unique=False)
    op.create_index("ix_movies_imdb_id", "movies", ["imdb_id"], unique=True)
    op.create_index("ix_movies_tmdb_id", "movies", ["tmdb_id"], unique=True)
    op.create_index("ix_movies_movielens_id", "movies", ["movielens_id"], unique=True)
    op.create_index("ix_movies_release_year", "movies", ["release_year"], unique=False)
    op.create_index("ix_movies_embedding_row", "movies", ["embedding_row"], unique=True)

    op.create_table(
        "movie_requests",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("title", sa.String(length=500), nullable=False),
        sa.Column("release_year", sa.Integer(), nullable=True),
        sa.Column("external_url", sa.Text(), nullable=True),
        sa.Column("director", sa.String(length=255), nullable=True),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("status", sa.Enum("pending", "under_review", "approved", "added", "rejected", name="movie_request_status"), nullable=False),
        sa.Column("admin_note", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_movie_requests_user_id", "movie_requests", ["user_id"], unique=False)
    op.create_index("ix_movie_requests_status", "movie_requests", ["status"], unique=False)

    op.create_table(
        "user_movie_interactions",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("movie_id", sa.Integer(), sa.ForeignKey("movies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("watched", sa.Boolean(), nullable=False, server_default=sa.text("0")),
        sa.Column("liked", sa.String(length=20), nullable=True),
        sa.Column("rating", sa.Float(), nullable=True),
        sa.Column("in_list", sa.Boolean(), nullable=False, server_default=sa.text("0")),
        sa.Column("watched_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("user_id", "movie_id", name="uq_user_movie_interaction"),
    )
    op.create_index("ix_user_movie_interactions_user_id", "user_movie_interactions", ["user_id"], unique=False)
    op.create_index("ix_user_movie_interactions_movie_id", "user_movie_interactions", ["movie_id"], unique=False)

    op.create_table(
        "movie_comments",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("movie_id", sa.Integer(), sa.ForeignKey("movies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("comment", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_movie_comments_user_id", "movie_comments", ["user_id"], unique=False)
    op.create_index("ix_movie_comments_movie_id", "movie_comments", ["movie_id"], unique=False)

    op.create_table(
        "movie_reviews",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("movie_id", sa.Integer(), sa.ForeignKey("movies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=True),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("rating", sa.Float(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_movie_reviews_user_id", "movie_reviews", ["user_id"], unique=False)
    op.create_index("ix_movie_reviews_movie_id", "movie_reviews", ["movie_id"], unique=False)

    op.create_table(
        "recommendation_events",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("source_movie_id", sa.Integer(), sa.ForeignKey("movies.id", ondelete="SET NULL"), nullable=True),
        sa.Column("recommended_movie_id", sa.Integer(), sa.ForeignKey("movies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("recommendation_type", sa.String(length=20), nullable=False),
        sa.Column("score", sa.Float(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_recommendation_events_user_id", "recommendation_events", ["user_id"], unique=False)
    op.create_index("ix_recommendation_events_source_movie_id", "recommendation_events", ["source_movie_id"], unique=False)
    op.create_index("ix_recommendation_events_recommended_movie_id", "recommendation_events", ["recommended_movie_id"], unique=False)
    op.create_index("ix_recommendation_events_recommendation_type", "recommendation_events", ["recommendation_type"], unique=False)

    op.create_table(
        "search_history",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("query", sa.String(length=1000), nullable=False),
        sa.Column("search_type", sa.String(length=50), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_search_history_user_id", "search_history", ["user_id"], unique=False)
    op.create_index("ix_search_history_search_type", "search_history", ["search_type"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_search_history_search_type", table_name="search_history")
    op.drop_index("ix_search_history_user_id", table_name="search_history")
    op.drop_table("search_history")

    op.drop_index("ix_recommendation_events_recommendation_type", table_name="recommendation_events")
    op.drop_index("ix_recommendation_events_recommended_movie_id", table_name="recommendation_events")
    op.drop_index("ix_recommendation_events_source_movie_id", table_name="recommendation_events")
    op.drop_index("ix_recommendation_events_user_id", table_name="recommendation_events")
    op.drop_table("recommendation_events")

    op.drop_index("ix_movie_reviews_movie_id", table_name="movie_reviews")
    op.drop_index("ix_movie_reviews_user_id", table_name="movie_reviews")
    op.drop_table("movie_reviews")

    op.drop_index("ix_movie_comments_movie_id", table_name="movie_comments")
    op.drop_index("ix_movie_comments_user_id", table_name="movie_comments")
    op.drop_table("movie_comments")

    op.drop_index("ix_user_movie_interactions_movie_id", table_name="user_movie_interactions")
    op.drop_index("ix_user_movie_interactions_user_id", table_name="user_movie_interactions")
    op.drop_table("user_movie_interactions")

    op.drop_index("ix_movie_requests_status", table_name="movie_requests")
    op.drop_index("ix_movie_requests_user_id", table_name="movie_requests")
    op.drop_table("movie_requests")

    op.drop_index("ix_movies_embedding_row", table_name="movies")
    op.drop_index("ix_movies_release_year", table_name="movies")
    op.drop_index("ix_movies_movielens_id", table_name="movies")
    op.drop_index("ix_movies_tmdb_id", table_name="movies")
    op.drop_index("ix_movies_imdb_id", table_name="movies")
    op.drop_index("ix_movies_title", table_name="movies")
    op.drop_table("movies")

    op.drop_index("ix_users_username", table_name="users")
    op.drop_index("ix_users_email", table_name="users")
    op.drop_table("users")
