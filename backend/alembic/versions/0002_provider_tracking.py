"""Track AI provider on job embeddings and cached gap analyses.

Revision ID: 0002_provider_tracking
Revises: 0001_initial_schema
Create Date: 2026-12-21 13:05:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0002_provider_tracking"
down_revision: str | Sequence[str] | None = "0001_initial_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "job_offers",
        sa.Column("embedding_provider", sa.String(length=32), nullable=True),
    )
    op.add_column(
        "job_matches",
        sa.Column("ai_provider", sa.String(length=32), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("job_matches", "ai_provider")
    op.drop_column("job_offers", "embedding_provider")
