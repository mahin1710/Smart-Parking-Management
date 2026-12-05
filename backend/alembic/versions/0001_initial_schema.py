"""Initial PARKFLOW schema with PostgreSQL overlap exclusion constraint

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-05
"""
from typing import Sequence, Union
from alembic import op
from app.db.base import Base
import app.models  # noqa: F401

revision: str = "0001_initial_schema"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    Base.metadata.create_all(bind=bind)

    if bind.dialect.name == "postgresql":
        op.execute("CREATE EXTENSION IF NOT EXISTS btree_gist;")
        op.execute(
            """
            ALTER TABLE reservations
            ADD CONSTRAINT excl_no_overlapping_active_reservations
            EXCLUDE USING gist (
                slot_id WITH =,
                tstzrange(start_time, end_time, '[)') WITH &&
            )
            WHERE (status IN ('HELD', 'PAYMENT_PENDING', 'RESERVED', 'OCCUPIED'));
            """
        )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute(
            "ALTER TABLE reservations DROP CONSTRAINT IF EXISTS excl_no_overlapping_active_reservations;"
        )
    Base.metadata.drop_all(bind=bind)
