"""store user preference profile embeddings

Revision ID: 0004_profile_embedding
Revises: 0003_notifications
"""

from alembic import op
import sqlalchemy as sa


revision = "0004_profile_embedding"
down_revision = "0003_notifications"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("user_taste_profiles", sa.Column("profile_embedding", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("user_taste_profiles", "profile_embedding")
