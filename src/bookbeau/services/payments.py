import hashlib
import json
from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from bookbeau.core.errors import ConflictError, not_found
from bookbeau.core.logging import get_correlation_id
from bookbeau.models.outbox import OutboxKind, OutboxMessage
from bookbeau.models.idempotency import IdempotencyRecord
from bookbeau.models.payment import Payment, PaymentStatus
from bookbeau.models.reservation import Reservation, ReservationStatus


def deposit_cents(price: Decimal, deposit_percent: int) -> int:
    # price is in dollars, so deposit_percent % of it in cents is price * deposit_percent.
    return int((price * deposit_percent).quantize(Decimal(1), rounding=ROUND_HALF_UP))


# Statuses in which the deposit's money has been received.
_MONEY_RECEIVED = (
    PaymentStatus.PAID,
    PaymentStatus.REFUNDING,
    PaymentStatus.REFUNDED,
    PaymentStatus.REFUND_FAILED,
)


def operation_fingerprint(method: str, path: str, body: dict) -> str:
    payload = json.dumps(
        {"method": method, "path": path, "body": body},
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(payload.encode()).hexdigest()


def get_idempotency_replay(
    db: Session, key: str, fingerprint: str
) -> IdempotencyRecord | None:
    record = db.get(IdempotencyRecord, key)
    if record is None:
        return None
    if record.fingerprint != fingerprint:
        raise ConflictError(
            "This Idempotency-Key was already used for a different operation.",
            "idempotency_key_reused",
        )
    return record


def save_idempotency(db: Session, key: str, fingerprint: str, body: dict) -> None:
    db.add(
        IdempotencyRecord(
            key=key,
            fingerprint=fingerprint,
            response_status=200,
            response_body=body,
        )
    )
    db.commit()


def payment_response(payment: Payment) -> dict:
    return {
        "status": payment.status.value,
        "amountCents": payment.amount_cents,
        "currency": payment.currency,
        "checkoutUrl": payment.checkout_url,
    }


def _queue(db: Session, payment: Payment, kind: OutboxKind) -> None:
    """The outbox worker makes the Stripe call; the API never calls Stripe itself."""
    db.add(
        OutboxMessage(
            reservation_id=payment.reservation_id,
            kind=kind,
            payload={"payment_id": payment.id, "correlationId": get_correlation_id()},
        )
    )


def _queue_checkout(db: Session, payment: Payment) -> None:
    _queue(db, payment, OutboxKind.PAYMENT)


def _queue_refund(db: Session, payment: Payment) -> None:
    payment.status = PaymentStatus.REFUNDING
    _queue(db, payment, OutboxKind.REFUND)


def request_deposit(db: Session, reservation: Reservation, price: Decimal, deposit_percent: int) -> None:
    """Add the deposit (if any) to the reservation's transaction, without committing.
    It can't be paid until the reservation is confirmed; see collect_deposit."""
    amount = deposit_cents(price, deposit_percent)
    if amount == 0:
        return
    db.add(Payment(reservation_id=reservation.id, amount_cents=amount))


def collect_deposit(db: Session, reservation_id: int) -> None:
    """The reservation is being confirmed: queue the checkout of its deposit, unless
    there is none or staff waived it. Joins the caller's transaction without committing."""
    payment = _find_and_lock(db, reservation_id)
    if payment is not None and payment.status == PaymentStatus.PENDING:
        _queue_checkout(db, payment)


def get_payment(db: Session, reservation_id: int) -> Payment:
    payment = db.scalar(select(Payment).where(Payment.reservation_id == reservation_id))
    if payment is None:
        raise not_found("Deposit")
    return payment


def _find_and_lock(db: Session, reservation_id: int) -> Payment | None:
    # Row lock: the worker and the Stripe webhook also update payments. The payment may
    # already be loaded with its reservation, so reread it as it is once locked.
    return db.scalar(
        select(Payment)
        .where(Payment.reservation_id == reservation_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )


def _lock_payment(db: Session, reservation_id: int) -> Payment:
    payment = _find_and_lock(db, reservation_id)
    if payment is None:
        raise not_found("Deposit")
    return payment


def release_deposit(db: Session, reservation_id: int) -> None:
    """The reservation is being cancelled or its hold ran out: refund a paid deposit and
    stop collecting an unpaid one. Joins the caller's transaction without committing."""
    payment = _find_and_lock(db, reservation_id)
    if payment is None:
        return
    if payment.status == PaymentStatus.PAID:
        _queue_refund(db, payment)
    elif payment.status in (
        PaymentStatus.PENDING,
        PaymentStatus.AWAITING_PAYMENT,
        PaymentStatus.FAILED,
    ):
        # If the client still pays at the old link, the webhook refunds it.
        payment.status = PaymentStatus.CANCELLED
        payment.checkout_url = None


def retry_payment(db: Session, reservation: Reservation) -> Payment:
    """Retry what failed: a new checkout for a deposit whose checkout failed or
    expired, or the refund Stripe would not make."""
    payment = _lock_payment(db, reservation.id)
    if payment.status == PaymentStatus.REFUND_FAILED:
        _queue_refund(db, payment)
        db.commit()
        return payment
    if payment.status != PaymentStatus.FAILED:
        raise ConflictError("Only a failed deposit or refund can be retried.", "payment_not_failed")
    if reservation.status != ReservationStatus.CONFIRMED:
        raise ConflictError("The reservation is not confirmed.", "not_active")
    payment.status = PaymentStatus.PENDING
    payment.checkout_session_id = None
    payment.checkout_url = None
    _queue_checkout(db, payment)
    db.commit()
    return payment


def waive_payment(db: Session, reservation: Reservation) -> Payment:
    payment = _lock_payment(db, reservation.id)
    if payment.status in _MONEY_RECEIVED:
        raise ConflictError("The deposit has already been paid.", "payment_already_paid")
    if payment.status == PaymentStatus.CANCELLED:
        raise ConflictError("The reservation was cancelled.", "not_active")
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
        # Skip a redelivered event, so a refund is never queued twice.
        if session.get("payment_status") == "paid" and payment.status not in _MONEY_RECEIVED:
            # Even if staff waived it meanwhile: the money was received.
            payment.status = PaymentStatus.PAID
            payment.payment_intent_id = session.get("payment_intent")
            reservation = db.get(Reservation, payment.reservation_id)
            if not reservation.holds_slot(datetime.now(UTC)):
                # Paid after the booking was cancelled or its hold ran out: give it back.
                _queue_refund(db, payment)
    elif (
        payment.status == PaymentStatus.AWAITING_PAYMENT
        and payment.checkout_session_id == session["id"]
    ):
        # Expired unpaid. Ignore expiries of checkouts a retry has replaced.
        payment.status = PaymentStatus.FAILED
    db.commit()
