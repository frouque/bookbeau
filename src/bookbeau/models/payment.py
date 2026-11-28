import enum
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, Enum, ForeignKey, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from bookbeau.db.base import Base


class PaymentStatus(enum.StrEnum):
    # Waiting for the outbox worker to create the checkout.
    PENDING = "pending"
    # The client can pay at checkout_url.
    AWAITING_PAYMENT = "awaiting_payment"
    PAID = "paid"
    # The checkout could not be created, or expired unpaid. Staff retry or waive.
    FAILED = "failed"
    WAIVED = "waived"
    # The reservation was cancelled before the deposit was paid.
    CANCELLED = "cancelled"
    # Paid, but the reservation was cancelled: waiting for the worker to refund it.
    REFUNDING = "refunding"
    REFUNDED = "refunded"
    # Stripe would not refund it. Staff retry.
    REFUND_FAILED = "refund_failed"


class Payment(Base):
    """The deposit for one reservation, collected through Stripe Checkout."""

    __tablename__ = "payments"
    __table_args__ = (CheckConstraint("amount_cents > 0", name="ck_payments_amount_positive"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    reservation_id: Mapped[int] = mapped_column(
        ForeignKey("reservations.id", ondelete="CASCADE"), unique=True
    )
    amount_cents: Mapped[int]
    currency: Mapped[str] = mapped_column(String(3), default="cad")
    status: Mapped[PaymentStatus] = mapped_column(
        Enum(PaymentStatus, name="payment_status", values_callable=lambda e: [m.value for m in e]),
        default=PaymentStatus.PENDING,
    )
    checkout_session_id: Mapped[str | None] = mapped_column(String(255))
    checkout_url: Mapped[str | None] = mapped_column(Text)
    # Stripe's id for the payment, set when the checkout completes; needed to refund it.
    payment_intent_id: Mapped[str | None] = mapped_column(String(255))
    refund_id: Mapped[str | None] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
