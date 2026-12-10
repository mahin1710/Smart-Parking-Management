"""add idempotency_key to reservations

Revision ID: 0004_reservation_idempotency
Revises: 0003_slot_pricing_policy_fk
Create Date: 2026-12-10 18:22:00.000000
"""

from alembic import op
import sqlalchemy as sa

revision = "0004_reservation_idempotency"
down_revision = "0003_slot_pricing_policy_fk"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("reservations") as batch_op:
        batch_op.add_column(sa.Column("idempotency_key", sa.String(length=100), nullable=True))
        batch_op.create_index("ix_reservations_idempotency_key", ["idempotency_key"])


def downgrade() -> None:
    with op.batch_alter_table("reservations") as batch_op:
        batch_op.drop_index("ix_reservations_idempotency_key")
        batch_op.drop_column("idempotency_key")
