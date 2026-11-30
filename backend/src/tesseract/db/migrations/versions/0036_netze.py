"""Netze: eigene Netze pro Host, Sicherheit je nach Netz (Regeln), Netz-Regel im Log

IP-Listen bleiben die zentralen Netze (Tabelle ip_lists, Beschreibung = Notiz).

Revision ID: 0036
Revises: 0035
Create Date: 2026-11-30 21:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0036"
down_revision: str | None = "0035"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("hosts", schema=None) as b:
        b.add_column(sa.Column("networks", sa.JSON(), nullable=False, server_default="[]"))
        b.add_column(
            sa.Column("net_rules_enabled", sa.Boolean(), nullable=False, server_default=sa.false())
        )
    op.create_table(
        "host_net_rules",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "host_id", sa.Integer(), sa.ForeignKey("hosts.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("list_ids", sa.JSON(), nullable=False),
        sa.Column("own_networks", sa.JSON(), nullable=False),
        sa.Column("access", sa.String(16), nullable=True),
        sa.Column("grant_group_ids", sa.JSON(), nullable=False),
        sa.Column("grant_person_ids", sa.JSON(), nullable=False),
        sa.Column("waf_mode", sa.String(16), nullable=True),
        sa.Column("waf_paranoia", sa.Integer(), nullable=True),
        sa.Column("login", sa.Boolean(), nullable=True),
        sa.Column("authelia", sa.Boolean(), nullable=True),
    )
    with op.batch_alter_table("log_entries", schema=None) as b:
        b.add_column(sa.Column("net", sa.String(64), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("log_entries", schema=None) as b:
        b.drop_column("net")
    op.drop_table("host_net_rules")
    with op.batch_alter_table("hosts", schema=None) as b:
        b.drop_column("net_rules_enabled")
        b.drop_column("networks")
