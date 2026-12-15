"""add notification delivery fields and preferences table

Revision ID: 0005_notifications_and_preferences
Revises: 0004_reservation_idempotency
Create Date: 2026-12-15 17:18:00.000000
"""

from alembic import op
import sqlalchemy as sa

revision = "0005_notifications_and_preferences"
down_revision = "0004_reservation_idempotency"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "notifications",
        sa.Column("email_status", sa.String(length=20), nullable=False, server_default="PENDING"),
    )
    op.add_column(
        "notifications",
        sa.Column("retry_count", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column(
        "notifications",
        sa.Column("last_error", sa.Text(), nullable=True),
    )

    op.create_table(
        "notification_preferences",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("in_app_enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("email_enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("booking_alerts", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("payment_alerts", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("gate_alerts", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("system_alerts", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("organization_id", "user_id", name="uq_org_user_notif_pref"),
    )
    op.create_index("ix_notification_preferences_org", "notification_preferences", ["organization_id"])
    op.create_index("ix_notification_preferences_user", "notification_preferences", ["user_id"])


def downgrade() -> None:
    op.drop_index("ix_notification_preferences_user", table_name="notification_preferences")
    op.drop_index("ix_notification_preferences_org", table_name="notification_preferences")
    op.drop_table("notification_preferences")
    op.drop_column("notifications", "last_error")
    op.drop_column("notifications", "retry_count")
    op.drop_column("notifications", "email_status")
