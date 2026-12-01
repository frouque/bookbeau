"""Reservation booking: request hash for idempotent replays.

Revision ID: 0006_reservation_booking
Revises: 0005_multi_salon
Create Date: 2026-11-27
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = '0006_reservation_booking'
down_revision: Union[str, None] = '0005_multi_salon'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # The server default only fills rows that already exist; the app always sets it.
    op.add_column('reservations', sa.Column('request_hash', sa.String(length=64), nullable=False, server_default=''))
    op.alter_column('reservations', 'request_hash', server_default=None)


def downgrade() -> None:
    op.drop_column('reservations', 'request_hash')
