"""Notizen zu Hosts

Revision ID: 0041
Revises: 0040
Create Date: 2026-12-28 12:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0041"
down_revision: str | None = "0040"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # ohne batch: SQLite kann Spalten direkt anhängen, die Tabelle wird nicht neu angelegt
    op.add_column("hosts", sa.Column("notes", sa.JSON(), nullable=False, server_default="[]"))


def downgrade() -> None:
    op.drop_column("hosts", "notes")
