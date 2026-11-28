"""Deposits (payments table) and cancellable outbox messages.

Revision ID: 0007_payments
Revises: 0006_reservation_booking
Create Date: 2026-11-27
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = '0007_payments'
down_revision: Union[str, None] = '0006_reservation_booking'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("ALTER TYPE outbox_status ADD VALUE IF NOT EXISTS 'cancelled'")
    op.create_table('payments',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('reservation_id', sa.Integer(), nullable=False),
    sa.Column('amount_cents', sa.Integer(), nullable=False),
    sa.Column('currency', sa.String(length=3), nullable=False),
    sa.Column('status', sa.Enum('pending', 'awaiting_payment', 'paid', 'failed', 'waived', name='payment_status'), nullable=False),
    sa.Column('checkout_session_id', sa.String(length=255), nullable=True),
    sa.Column('checkout_url', sa.Text(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('amount_cents > 0', name='ck_payments_amount_positive'),
    sa.ForeignKeyConstraint(['reservation_id'], ['reservations.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('reservation_id')
    )


def downgrade() -> None:
    op.drop_table('payments')
    op.execute("DROP TYPE payment_status")
    # Postgres can't drop an enum value, so rebuild the type without 'cancelled'.
    op.execute("UPDATE outbox SET status = 'failed' WHERE status = 'cancelled'")
    op.execute("ALTER TYPE outbox_status RENAME TO outbox_status_old")
    op.execute("CREATE TYPE outbox_status AS ENUM ('pending', 'sent', 'failed')")
    op.execute("ALTER TABLE outbox ALTER COLUMN status TYPE outbox_status USING status::text::outbox_status")
    op.execute("DROP TYPE outbox_status_old")
