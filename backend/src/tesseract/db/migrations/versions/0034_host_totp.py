"""Host-Anmeldung: TOTP pro Person, Einrichtungslinks, Anmeldung der Person, Modus pro Host

Revision ID: 0034
Revises: 0033
Create Date: 2026-11-30 14:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0034"
down_revision: str | None = "0033"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("persons", schema=None) as b:
        b.add_column(sa.Column("totp_secret_enc", sa.Text(), nullable=True))
        b.add_column(sa.Column("totp_pending_enc", sa.Text(), nullable=True))
        b.add_column(sa.Column("totp_enabled_at", sa.DateTime(), nullable=True))
        b.add_column(sa.Column("totp_last_step", sa.Integer(), nullable=True))
        b.add_column(sa.Column("totp_recovery", sa.JSON(), nullable=False, server_default="[]"))
    with op.batch_alter_table("hosts", schema=None) as b:
        b.add_column(
            sa.Column(
                "login_password_required", sa.Boolean(), nullable=False, server_default=sa.true()
            )
        )
        b.add_column(
            sa.Column("login_factor", sa.String(16), nullable=False, server_default="none")
        )
    op.create_table(
        "person_setup_links",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column(
            "person_id",
            sa.Integer(),
            sa.ForeignKey("persons.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.Column("created_by", sa.String(64), nullable=False),
    )
    op.create_table(
        "person_login_sessions",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column(
            "person_id",
            sa.Integer(),
            sa.ForeignKey("persons.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("factors", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.Column("ip", sa.String(64), nullable=True),
        sa.Column("user_agent", sa.String(255), nullable=True),
    )


def downgrade() -> None:
    op.drop_table("person_login_sessions")
    op.drop_table("person_setup_links")
    with op.batch_alter_table("hosts", schema=None) as b:
        b.drop_column("login_factor")
        b.drop_column("login_password_required")
    with op.batch_alter_table("persons", schema=None) as b:
        for c in (
            "totp_recovery",
            "totp_last_step",
            "totp_enabled_at",
            "totp_pending_enc",
            "totp_secret_enc",
        ):
            b.drop_column(c)
