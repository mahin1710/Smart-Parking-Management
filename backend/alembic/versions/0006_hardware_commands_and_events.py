"""add hardware_commands and hardware_events tables

Revision ID: 0006_hardware_commands_and_events
Revises: 0005_notifications_and_preferences
Create Date: 2026-12-16 10:48:00.000000
"""

from alembic import op
import sqlalchemy as sa

revision = "0006_hardware_commands_and_events"
down_revision = "0005_notifications_and_preferences"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "hardware_commands",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("location_id", sa.Uuid(), sa.ForeignKey("parking_locations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("device_id", sa.Uuid(), sa.ForeignKey("hardware_devices.id", ondelete="CASCADE"), nullable=False),
        sa.Column("reservation_id", sa.Uuid(), sa.ForeignKey("reservations.id", ondelete="SET NULL"), nullable=True),
        sa.Column("command_type", sa.String(length=40), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False, server_default="PENDING"),
        sa.Column("payload_json", sa.JSON(), nullable=False),
        sa.Column("acknowledged_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_hardware_commands_org", "hardware_commands", ["organization_id"])
    op.create_index("ix_hardware_commands_device", "hardware_commands", ["device_id"])
    op.create_index("ix_hardware_commands_status", "hardware_commands", ["status"])

    op.create_table(
        "hardware_events",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("location_id", sa.Uuid(), sa.ForeignKey("parking_locations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("device_id", sa.Uuid(), sa.ForeignKey("hardware_devices.id", ondelete="CASCADE"), nullable=False),
        sa.Column("slot_id", sa.Uuid(), sa.ForeignKey("parking_slots.id", ondelete="SET NULL"), nullable=True),
        sa.Column("event_type", sa.String(length=40), nullable=False),
        sa.Column("nonce", sa.String(length=80), nullable=True),
        sa.Column("reconciled_status", sa.String(length=40), nullable=True),
        sa.Column("payload_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("device_id", "nonce", name="uq_hardware_device_nonce"),
    )
    op.create_index("ix_hardware_events_org", "hardware_events", ["organization_id"])
    op.create_index("ix_hardware_events_device", "hardware_events", ["device_id"])
    op.create_index("ix_hardware_events_type", "hardware_events", ["event_type"])


def downgrade() -> None:
    op.drop_index("ix_hardware_events_type", table_name="hardware_events")
    op.drop_index("ix_hardware_events_device", table_name="hardware_events")
    op.drop_index("ix_hardware_events_org", table_name="hardware_events")
    op.drop_table("hardware_events")
    op.drop_index("ix_hardware_commands_status", table_name="hardware_commands")
    op.drop_index("ix_hardware_commands_device", table_name="hardware_commands")
    op.drop_index("ix_hardware_commands_org", table_name="hardware_commands")
    op.drop_table("hardware_commands")

