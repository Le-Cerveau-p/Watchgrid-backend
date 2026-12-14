"""add recommendation profiles and cache

Revision ID: 0002_recommendation_state
Revises: 0001_initial
"""

from alembic import op
import sqlalchemy as sa


revision = "0002_recommendation_state"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "user_taste_profiles",
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("profile_version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("dirty", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("positive_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("negative_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "cached_recommendations",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("movie_id", sa.Integer(), sa.ForeignKey("movies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("rank", sa.Integer(), nullable=False),
        sa.Column("score", sa.Float(), nullable=False),
        sa.Column("content_score", sa.Float(), nullable=False, server_default="0"),
        sa.Column("collaborative_score", sa.Float(), nullable=False, server_default="0"),
        sa.Column("popularity_score", sa.Float(), nullable=False, server_default="0"),
        sa.Column("recommendation_type", sa.String(30), nullable=False),
        sa.Column("explanation", sa.Text(), nullable=True),
        sa.Column("profile_version", sa.Integer(), nullable=False),
        sa.Column("model_version", sa.String(100), nullable=False),
        sa.Column("generated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_cached_recommendations_user_id", "cached_recommendations", ["user_id"])
    op.create_index("ix_cached_recommendations_movie_id", "cached_recommendations", ["movie_id"])
    op.create_index("ix_cached_recommendations_user_rank", "cached_recommendations", ["user_id", "profile_version", "rank"])
    op.create_index("ix_cached_recommendations_generated", "cached_recommendations", ["user_id", "generated_at"])
    op.create_table(
        "recommendation_model_versions",
        sa.Column("version", sa.String(100), primary_key=True),
        sa.Column("model_type", sa.String(30), nullable=False),
        sa.Column("artifact_path", sa.Text(), nullable=True),
        sa.Column("metadata_json", sa.Text(), nullable=True),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_recommendation_model_versions_model_type", "recommendation_model_versions", ["model_type"])
    op.create_index("ix_recommendation_model_versions_active", "recommendation_model_versions", ["active"])


def downgrade() -> None:
    op.drop_index("ix_recommendation_model_versions_active", table_name="recommendation_model_versions")
    op.drop_index("ix_recommendation_model_versions_model_type", table_name="recommendation_model_versions")
    op.drop_table("recommendation_model_versions")
    op.drop_index("ix_cached_recommendations_generated", table_name="cached_recommendations")
    op.drop_index("ix_cached_recommendations_user_rank", table_name="cached_recommendations")
    op.drop_index("ix_cached_recommendations_movie_id", table_name="cached_recommendations")
    op.drop_index("ix_cached_recommendations_user_id", table_name="cached_recommendations")
    op.drop_table("cached_recommendations")
    op.drop_table("user_taste_profiles")
