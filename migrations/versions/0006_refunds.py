"""Refund deposits of cancelled reservations.

Revision ID: 0006_refunds
Revises: 0005_payments
Create Date: 2026-11-28
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = '0006_refunds'
down_revision: Union[str, None] = '0005_payments'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

NEW_PAYMENT_STATUSES = ("cancelled", "refunding", "refunded", "refund_failed")


def upgrade() -> None:
    for value in NEW_PAYMENT_STATUSES:
        op.execute(f"ALTER TYPE payment_status ADD VALUE IF NOT EXISTS '{value}'")
    op.execute("ALTER TYPE outbox_kind ADD VALUE IF NOT EXISTS 'refund'")
    op.add_column('payments', sa.Column('payment_intent_id', sa.String(length=255), nullable=True))
    op.add_column('payments', sa.Column('refund_id', sa.String(length=255), nullable=True))


def _rebuild_enum(type_name: str, table: str, column: str, values: tuple[str, ...]) -> None:
    # Postgres can't drop an enum value, so recreate the type without the new ones.
    op.execute(f"ALTER TYPE {type_name} RENAME TO {type_name}_old")
    labels = ", ".join(f"'{v}'" for v in values)
    op.execute(f"CREATE TYPE {type_name} AS ENUM ({labels})")
    op.execute(
        f"ALTER TABLE {table} ALTER COLUMN {column} TYPE {type_name} USING {column}::text::{type_name}"
    )
    op.execute(f"DROP TYPE {type_name}_old")


def downgrade() -> None:
    op.drop_column('payments', 'refund_id')
    op.drop_column('payments', 'payment_intent_id')
    op.execute("DELETE FROM outbox WHERE kind = 'refund'")
    _rebuild_enum("outbox_kind", "outbox", "kind", ("sms", "payment"))
    # Without refunds, a deposit that was paid stays paid; an unpaid one of a
    # cancelled reservation is shown as failed.
    op.execute("UPDATE payments SET status = 'paid' WHERE status IN ('refunding', 'refunded', 'refund_failed')")
    op.execute("UPDATE payments SET status = 'failed' WHERE status = 'cancelled'")
    _rebuild_enum(
        "payment_status", "payments", "status",
        ("pending", "awaiting_payment", "paid", "failed", "waived"),
    )
