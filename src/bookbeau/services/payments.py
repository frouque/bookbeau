from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from bookbeau.core.errors import APIError, not_found
from bookbeau.models.outbox import OutboxKind, OutboxMessage
from bookbeau.models.payment import Payment, PaymentStatus
from bookbeau.models.reservation import Reservation


def deposit_cents(price: Decimal, deposit_percent: int) -> int:
    # price is in dollars, so deposit_percent % of it in cents is price * deposit_percent.
    return int((price * deposit_percent).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def _queue_checkout(db: Session, payment: Payment) -> None:
    """The outbox worker creates the Stripe Checkout; the API never calls Stripe itself."""
    db.add(
        OutboxMessage(
            reservation_id=payment.reservation_id,
            kind=OutboxKind.PAYMENT,
            payload={"payment_id": payment.id},
        )
    )


def request_deposit(db: Session, reservation: Reservation, price: Decimal, deposit_percent: int) -> None:
    """Add the deposit (if any) to the reservation's transaction, without committing."""
    amount = deposit_cents(price, deposit_percent)
    if amount == 0:
        return
    payment = Payment(reservation_id=reservation.id, amount_cents=amount)
    db.add(payment)
    db.flush()  # assigns payment.id
    _queue_checkout(db, payment)


def get_payment(db: Session, reservation_id: int) -> Payment:
    payment = db.scalar(select(Payment).where(Payment.reservation_id == reservation_id))
    if payment is None:
        raise not_found("Deposit")
    return payment


def _lock_payment(db: Session, reservation_id: int) -> Payment:
    # Row lock: the worker and the Stripe webhook also update payments.
    payment = db.scalar(
        select(Payment).where(Payment.reservation_id == reservation_id).with_for_update()
    )
    if payment is None:
        raise not_found("Deposit")
    return payment


def retry_payment(db: Session, reservation: Reservation) -> Payment:
    """Create a new checkout for a deposit whose checkout failed or expired."""
    payment = _lock_payment(db, reservation.id)
    if payment.status != PaymentStatus.FAILED:
        raise APIError(409, "payment_not_failed", "Only a failed deposit can be retried.")
    if not reservation.holds_slot(datetime.now(UTC)):
        raise APIError(409, "not_active", "The reservation is no longer pending or confirmed.")
    payment.status = PaymentStatus.PENDING
    payment.checkout_session_id = None
    payment.checkout_url = None
    _queue_checkout(db, payment)
    db.commit()
    return payment


def waive_payment(db: Session, reservation: Reservation) -> Payment:
    payment = _lock_payment(db, reservation.id)
    if payment.status == PaymentStatus.PAID:
        raise APIError(409, "payment_already_paid", "The deposit has already been paid.")
    payment.status = PaymentStatus.WAIVED
    db.commit()
    return payment


def handle_stripe_event(db: Session, event: dict[str, Any]) -> None:
    """Apply a verified Stripe event. Stripe may deliver an event more than once,
    so applying it again must change nothing."""
    if event["type"] not in ("checkout.session.completed", "checkout.session.expired"):
        return
    session = event["data"]["object"]
    payment_id = (session.get("metadata") or {}).get("payment_id")
    payment = db.get(Payment, int(payment_id), with_for_update=True) if payment_id else None
    if payment is None:
        return

    if event["type"] == "checkout.session.completed":
        if session.get("payment_status") == "paid":
            # Even if staff waived it meanwhile: the money was received.
            payment.status = PaymentStatus.PAID
    elif (
        payment.status == PaymentStatus.AWAITING_PAYMENT
        and payment.checkout_session_id == session["id"]
    ):
        # Expired unpaid. Ignore expiries of checkouts a retry has replaced.
        payment.status = PaymentStatus.FAILED
    db.commit()
