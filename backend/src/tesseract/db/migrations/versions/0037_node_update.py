"""Nodes aus dem Controller aktualisieren (#30): Updater-Dienst und Stand des Updates

Revision ID: 0037
Revises: 0036
Create Date: 2026-12-09 12:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0037"
down_revision: str | None = "0036"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

COLUMNS = (
    "updater",
    "updater_result",
    "update_target",
    "update_state",
    "update_requested_at",
    "update_message",
)


def upgrade() -> None:
    # einfache Spalten: kein Neuaufbau der Tabelle nötig
    op.add_column(
        "nodes", sa.Column("updater", sa.Boolean(), nullable=False, server_default=sa.false())
    )
    op.add_column("nodes", sa.Column("updater_result", sa.String(255), nullable=True))
    op.add_column("nodes", sa.Column("update_target", sa.String(32), nullable=True))
    op.add_column("nodes", sa.Column("update_state", sa.String(16), nullable=True))
    op.add_column("nodes", sa.Column("update_requested_at", sa.DateTime(), nullable=True))
    op.add_column("nodes", sa.Column("update_message", sa.String(255), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("nodes", schema=None) as b:
        for col in reversed(COLUMNS):
            b.drop_column(col)
