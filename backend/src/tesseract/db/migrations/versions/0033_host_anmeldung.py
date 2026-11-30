"""Host-Anmeldung durch Tesseract: Passwort pro Host, Sitzungen und Einmal-Codes

Revision ID: 0033
Revises: 0032
Create Date: 2026-11-30 10:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0033"
down_revision: str | None = "0032"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("hosts", schema=None) as b:
        b.add_column(sa.Column("login", sa.Boolean(), nullable=False, server_default=sa.false()))
        b.add_column(sa.Column("login_password_hash", sa.String(255), nullable=True))
        b.add_column(sa.Column("login_password_changed_at", sa.DateTime(), nullable=True))
        b.add_column(sa.Column("login_hours", sa.Integer(), nullable=False, server_default="12"))
    with op.batch_alter_table("host_areas", schema=None) as b:
        b.add_column(sa.Column("login", sa.Boolean(), nullable=True))
    op.create_table(
        "host_login_sessions",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column(
            "host_id", sa.Integer(), sa.ForeignKey("hosts.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column(
            "person_id",
            sa.Integer(),
            sa.ForeignKey("persons.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("method", sa.String(32), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.Column("ip", sa.String(64), nullable=True),
        sa.Column("user_agent", sa.String(255), nullable=True),
    )
    op.create_index("ix_host_login_sessions_host_id", "host_login_sessions", ["host_id"])
    op.create_table(
        "host_login_codes",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column(
            "host_id", sa.Integer(), sa.ForeignKey("hosts.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("state_hash", sa.String(64), nullable=False),
        sa.Column("hostname", sa.String(253), nullable=False),
        sa.Column(
            "person_id",
            sa.Integer(),
            sa.ForeignKey("persons.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("method", sa.String(32), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("host_login_codes")
    op.drop_index("ix_host_login_sessions_host_id", "host_login_sessions")
    op.drop_table("host_login_sessions")
    with op.batch_alter_table("host_areas", schema=None) as b:
        b.drop_column("login")
    with op.batch_alter_table("hosts", schema=None) as b:
        for c in ("login_hours", "login_password_changed_at", "login_password_hash", "login"):
            b.drop_column(c)
