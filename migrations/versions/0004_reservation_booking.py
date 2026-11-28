"""Reservation booking: request hash for idempotent replays, wrong-code counter.

Revision ID: 0004_reservation_booking
Revises: 0003_multi_salon
Create Date: 2026-11-27
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = '0004_reservation_booking'
down_revision: Union[str, None] = '0003_multi_salon'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # The server defaults only fill rows that already exist; the app always sets both.
    op.add_column('reservations', sa.Column('verification_attempts', sa.SmallInteger(), nullable=False, server_default='0'))
    op.alter_column('reservations', 'verification_attempts', server_default=None)
    op.add_column('reservations', sa.Column('request_hash', sa.String(length=64), nullable=False, server_default=''))
    op.alter_column('reservations', 'request_hash', server_default=None)


def downgrade() -> None:
    op.drop_column('reservations', 'request_hash')
    op.drop_column('reservations', 'verification_attempts')
