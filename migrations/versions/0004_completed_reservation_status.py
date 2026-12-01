"""Add completed reservation status.

Revision ID: 0004_completed_status
Revises: 0003_verify_attempts
Create Date: 2026-11-17
"""

from typing import Sequence, Union

from alembic import op

revision: str = "0004_completed_status"
down_revision: Union[str, None] = "0003_verify_attempts"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("ALTER TYPE reservation_status ADD VALUE 'completed'")


def downgrade() -> None:
    # The overlap constraint's WHERE clause compares status as the enum, so it
    # must be dropped while the column changes type, then recreated.
    op.execute("ALTER TABLE reservations DROP CONSTRAINT excl_reservations_no_overlap")
    op.execute("ALTER TABLE reservations ALTER COLUMN status TYPE text USING status::text")
    op.execute("UPDATE reservations SET status = 'confirmed' WHERE status = 'completed'")
    op.execute(
        "CREATE TYPE reservation_status_old AS ENUM "
        "('pending_verification', 'confirmed', 'cancelled', 'expired')"
    )
    op.execute(
        "ALTER TABLE reservations ALTER COLUMN status TYPE reservation_status_old "
        "USING status::reservation_status_old"
    )
    op.execute("DROP TYPE reservation_status")
    op.execute("ALTER TYPE reservation_status_old RENAME TO reservation_status")
    op.execute(
        "ALTER TABLE reservations ADD CONSTRAINT excl_reservations_no_overlap "
        "EXCLUDE USING gist (stylist_id WITH =, tstzrange(start_time, end_time) WITH &&) "
        "WHERE (status IN ('pending_verification', 'confirmed'))"
    )
