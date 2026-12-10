"""Initial schema: staging, core, ops and ml.

Revision ID: 0001
Revises:
"""

from __future__ import annotations

from alembic import op

from pitchedge.db.tables import SCHEMAS, metadata

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # The first revision builds the schema from the table definitions; later revisions use explicit
    # `op.*` calls so history stays replayable.
    bind = op.get_bind()
    for schema in SCHEMAS:
        op.execute(f'CREATE SCHEMA IF NOT EXISTS "{schema}"')
    metadata.create_all(bind)


def downgrade() -> None:
    for schema in reversed(SCHEMAS):
        op.execute(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')
