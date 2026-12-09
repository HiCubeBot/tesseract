"""Wartungsmodus pro Host (#48): Wartung am Host, Vorlagen für Wartungsseiten

Revision ID: 0038
Revises: 0037
Create Date: 2026-12-09 20:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0038"
down_revision: str | None = "0037"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("hosts", sa.Column("maintenance", sa.JSON(), nullable=True))
    op.add_column(
        "hosts",
        sa.Column("maintenance_active", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.create_table(
        "maintenance_templates",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(64), nullable=False, unique=True),
        sa.Column("page", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("maintenance_templates")
    with op.batch_alter_table("hosts", schema=None) as b:
        b.drop_column("maintenance_active")
        b.drop_column("maintenance")
