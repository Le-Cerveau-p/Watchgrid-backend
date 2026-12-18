"""add movie language"""

from alembic import op
import sqlalchemy as sa

revision = "0005_movie_language"
down_revision = "0004_profile_embedding"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("movies", sa.Column("language", sa.String(length=16), nullable=True))
    op.create_index("ix_movies_language", "movies", ["language"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_movies_language", table_name="movies")
    op.drop_column("movies", "language")
