"""contributor archived_at: each person can archive a trip for themselves

Revision ID: f1c8a5d3e7b2
Revises: c6a9e2f47b18
Create Date: 2026-12-30 12:00:00.000000

When someone archived a trip, or NULL. On contributors, not trips, because
archiving only tidies that person's own Trips screen. Nullable with nothing
to backfill: no trip starts out archived.
"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'f1c8a5d3e7b2'
down_revision = 'c6a9e2f47b18'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('contributors', sa.Column('archived_at', sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column('contributors', 'archived_at')
