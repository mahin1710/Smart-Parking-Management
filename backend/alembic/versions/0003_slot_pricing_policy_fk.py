"""add pricing_policy_id to parking_slots

Revision ID: 0003_slot_pricing_policy_fk
Revises: 0002_auth_tokens_and_verification
Create Date: 2026-12-09 10:55:00.000000
"""

from alembic import op
import sqlalchemy as sa

revision = "0003_slot_pricing_policy_fk"
down_revision = "0002_auth_tokens_and_verification"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("parking_slots") as batch_op:
        batch_op.add_column(sa.Column("pricing_policy_id", sa.Uuid(), nullable=True))
        batch_op.create_index("ix_parking_slots_pricing_policy_id", ["pricing_policy_id"])
        batch_op.create_foreign_key(
            "fk_parking_slots_pricing_policy_id",
            "pricing_policies",
            ["pricing_policy_id"],
            ["id"],
            ondelete="SET NULL",
        )


def downgrade() -> None:
    with op.batch_alter_table("parking_slots") as batch_op:
        batch_op.drop_constraint("fk_parking_slots_pricing_policy_id", type_="foreignkey")
        batch_op.drop_index("ix_parking_slots_pricing_policy_id")
        batch_op.drop_column("pricing_policy_id")

