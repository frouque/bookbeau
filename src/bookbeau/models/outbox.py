import enum
from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, Enum, ForeignKey, Index, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from bookbeau.db.base import Base


class OutboxKind(enum.StrEnum):
    SMS = "sms"
    PAYMENT = "payment"
    REFUND = "refund"


class OutboxStatus(enum.StrEnum):
    PENDING = "pending"
    SENT = "sent"
    # Gave up after too many attempts, or the call can never succeed.
    FAILED = "failed"
    # No longer needed, e.g. the reminder of a cancelled reservation.
    CANCELLED = "cancelled"


def _values(e: type[enum.Enum]) -> list[str]:
    return [m.value for m in e]


class OutboxMessage(Base):
    """A call to a foreign service (Twilio, payments) waiting to be made.

    Written in the same transaction as the reservation; a separate worker
    picks up pending rows, makes the call and retries with backoff.
    """

    __tablename__ = "outbox"
    __table_args__ = (Index("ix_outbox_status_next_attempt", "status", "next_attempt_at"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    reservation_id: Mapped[int] = mapped_column(
        ForeignKey("reservations.id", ondelete="CASCADE")
    )
    kind: Mapped[OutboxKind] = mapped_column(
        Enum(OutboxKind, name="outbox_kind", values_callable=_values)
    )
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    status: Mapped[OutboxStatus] = mapped_column(
        Enum(OutboxStatus, name="outbox_status", values_callable=_values),
        default=OutboxStatus.PENDING,
    )
    attempts: Mapped[int] = mapped_column(default=0)
    next_attempt_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    last_error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
