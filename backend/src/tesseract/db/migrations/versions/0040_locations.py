"""Standorte der Personen und Warnungen bei auffälligem Standortwechsel (#52)

Revision ID: 0040
Revises: 0039
Create Date: 2026-12-10 16:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0040"
down_revision: str | None = "0039"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("devices", schema=None) as b:
        b.add_column(sa.Column("suspended_at", sa.DateTime(), nullable=True))
        b.add_column(sa.Column("suspend_reason", sa.String(255), nullable=False, server_default=""))
    op.create_table(
        "locations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "person_id",
            sa.Integer(),
            sa.ForeignKey("persons.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("device_id", sa.Integer(), sa.ForeignKey("devices.id", ondelete="CASCADE")),
        sa.Column("source", sa.String(8), nullable=False),
        sa.Column("hour", sa.DateTime(), nullable=False),
        sa.Column("ip", sa.String(64), nullable=False),
        sa.Column("net", sa.String(64)),
        sa.Column("country", sa.String(2)),
        sa.Column("city", sa.String(64)),
        sa.Column("lat", sa.Float()),
        sa.Column("lon", sa.Float()),
        sa.Column("asn", sa.Integer()),
        sa.Column("as_org", sa.String(128)),
        sa.Column("host", sa.String(253), nullable=False),
        sa.Column("first_seen", sa.DateTime(), nullable=False),
        sa.Column("last_seen", sa.DateTime(), nullable=False),
        sa.Column("count", sa.Integer(), nullable=False),
    )
    op.create_index("ix_locations_person_id", "locations", ["person_id"])
    op.create_index("ix_locations_device_id", "locations", ["device_id"])
    op.create_index("ix_locations_hour", "locations", ["hour"])
    op.create_index("ix_locations_last_seen", "locations", ["last_seen"])
    op.create_table(
        "location_alerts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column(
            "person_id",
            sa.Integer(),
            sa.ForeignKey("persons.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("device_id", sa.Integer(), sa.ForeignKey("devices.id", ondelete="SET NULL")),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("action", sa.String(8), nullable=False),
        sa.Column("ip", sa.String(64), nullable=False),
        sa.Column("details", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(8), nullable=False),
        sa.Column("resolved_at", sa.DateTime()),
        sa.Column("resolved_by", sa.String(128)),
    )
    op.create_index("ix_location_alerts_created_at", "location_alerts", ["created_at"])
    op.create_index("ix_location_alerts_person_id", "location_alerts", ["person_id"])
    op.create_index("ix_location_alerts_status", "location_alerts", ["status"])
    op.create_table(
        "location_known",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "person_id",
            sa.Integer(),
            sa.ForeignKey("persons.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("kind", sa.String(8), nullable=False),
        sa.Column("value", sa.String(32), nullable=False),
        sa.Column("until", sa.DateTime(), nullable=False),
        sa.Column("created_by", sa.String(128), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_location_known_person_id", "location_known", ["person_id"])


def downgrade() -> None:
    op.drop_table("location_known")
    op.drop_table("location_alerts")
    op.drop_table("locations")
    with op.batch_alter_table("devices", schema=None) as b:
        b.drop_column("suspend_reason")
        b.drop_column("suspended_at")
