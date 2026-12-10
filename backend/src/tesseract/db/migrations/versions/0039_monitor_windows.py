"""Wartungsfenster für den Uptime-Monitor (#54)

Revision ID: 0039
Revises: 0038
Create Date: 2026-12-10 10:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0039"
down_revision: str | None = "0038"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "hosts", sa.Column("monitor_windows", sa.JSON(), nullable=False, server_default="[]")
    )
    op.add_column(
        "hosts", sa.Column("monitor_grace", sa.Integer(), nullable=False, server_default="0")
    )


def downgrade() -> None:
    with op.batch_alter_table("hosts", schema=None) as b:
        b.drop_column("monitor_grace")
        b.drop_column("monitor_windows")
