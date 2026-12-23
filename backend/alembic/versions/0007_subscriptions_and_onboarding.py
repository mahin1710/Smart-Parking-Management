"""add subscription lifecycle, invoices, business profile and verification

Revision ID: 0007_subscriptions_and_onboarding
Revises: 0006_hardware_commands_and_events
Create Date: 2026-12-23 12:30:00.000000
"""

from alembic import op
import sqlalchemy as sa

revision = "0007_subscriptions_and_onboarding"
down_revision = "0006_hardware_commands_and_events"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("subscription_plans") as batch_op:
        batch_op.add_column(sa.Column("max_staff", sa.Integer(), nullable=False, server_default="5"))
        batch_op.add_column(sa.Column("trial_days", sa.Integer(), nullable=False, server_default="14"))

    with op.batch_alter_table("organizations") as batch_op:
        batch_op.add_column(sa.Column("legal_name", sa.String(length=200), nullable=True))
        batch_op.add_column(sa.Column("registration_number", sa.String(length=100), nullable=True))
        batch_op.add_column(sa.Column("tax_id", sa.String(length=100), nullable=True))
        batch_op.add_column(sa.Column("contact_email", sa.String(length=255), nullable=True))
        batch_op.add_column(sa.Column("contact_phone", sa.String(length=40), nullable=True))
        batch_op.add_column(sa.Column("address", sa.String(length=300), nullable=True))
        batch_op.add_column(sa.Column("city", sa.String(length=100), nullable=True))
        batch_op.add_column(
            sa.Column("country", sa.String(length=100), nullable=False, server_default="Bangladesh")
        )
        batch_op.add_column(
            sa.Column("verification_status", sa.String(length=30), nullable=False, server_default="PENDING")
        )
        batch_op.add_column(sa.Column("verification_notes", sa.String(length=500), nullable=True))
        batch_op.add_column(sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True))

    op.create_table(
        "subscriptions",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("plan_id", sa.Uuid(), sa.ForeignKey("subscription_plans.id"), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False, server_default="TRIAL"),
        sa.Column("trial_ends_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("current_period_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("current_period_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("auto_renew", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("custom_limits_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_subscriptions_organization_id", "subscriptions", ["organization_id"])
    op.create_index("ix_subscriptions_plan_id", "subscriptions", ["plan_id"])
    op.create_index("ix_subscriptions_status", "subscriptions", ["status"])

    op.create_table(
        "subscription_invoices",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("subscription_id", sa.Uuid(), sa.ForeignKey("subscriptions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("plan_id", sa.Uuid(), sa.ForeignKey("subscription_plans.id"), nullable=False),
        sa.Column("invoice_number", sa.String(length=64), nullable=False, unique=True),
        sa.Column("amount", sa.Numeric(10, 2), nullable=False, server_default="0.00"),
        sa.Column("currency", sa.String(length=10), nullable=False, server_default="BDT"),
        sa.Column("status", sa.String(length=30), nullable=False, server_default="ISSUED"),
        sa.Column("billing_period_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("billing_period_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("gateway_ref", sa.String(length=120), nullable=True),
        sa.Column("notes", sa.String(length=500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_subscription_invoices_organization_id", "subscription_invoices", ["organization_id"])
    op.create_index("ix_subscription_invoices_subscription_id", "subscription_invoices", ["subscription_id"])
    op.create_index("ix_subscription_invoices_invoice_number", "subscription_invoices", ["invoice_number"], unique=True)
    op.create_index("ix_subscription_invoices_status", "subscription_invoices", ["status"])


def downgrade() -> None:
    op.drop_table("subscription_invoices")
    op.drop_table("subscriptions")

    with op.batch_alter_table("organizations") as batch_op:
        batch_op.drop_column("verified_at")
        batch_op.drop_column("verification_notes")
        batch_op.drop_column("verification_status")
        batch_op.drop_column("country")
        batch_op.drop_column("city")
        batch_op.drop_column("address")
        batch_op.drop_column("contact_phone")
        batch_op.drop_column("contact_email")
        batch_op.drop_column("tax_id")
        batch_op.drop_column("registration_number")
        batch_op.drop_column("legal_name")

    with op.batch_alter_table("subscription_plans") as batch_op:
        batch_op.drop_column("trial_days")
        batch_op.drop_column("max_staff")
