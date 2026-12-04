"""The outbox worker: makes the foreign-service calls the API queued.

The API writes an outbox row in the same transaction as the change that needs
it and returns at once; this worker, running in its own container, makes the
call. Temporary failures are retried with exponential backoff; after
MAX_ATTEMPTS, or on an error that can never succeed, the row is marked failed
and staff see the reservation under ?needsAttention=true.

Run with: python -m bookbeau.workers.outbox
"""

import logging
import re
import time
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from bookbeau.core.config import settings
from bookbeau.core.logging import configure_json_logging, correlation_id
from bookbeau.db.session import SessionLocal
from bookbeau.integrations import PermanentError, payments, sms
from bookbeau.models.outbox import OutboxKind, OutboxMessage, OutboxStatus
from bookbeau.models.payment import Payment, PaymentStatus
from bookbeau.models.reservation import Reservation, ReservationStatus
from bookbeau.models.salon import Salon
from bookbeau.models.service import Service

logger = logging.getLogger("bookbeau.worker")

MAX_ATTEMPTS = 5
BASE_DELAY = timedelta(seconds=10)
MAX_DELAY = timedelta(minutes=10)
# Rows handled before checking the clock again; also caps one pass of the loop.
BATCH_SIZE = 20
POLL_SECONDS = 2


def retry_delay(attempts: int) -> timedelta:
    """10 s, 20 s, 40 s, 80 s, ... capped at 10 minutes."""
    return min(BASE_DELAY * 2 ** (attempts - 1), MAX_DELAY)


def _claim_next(db: Session, now: datetime) -> OutboxMessage | None:
    # SKIP LOCKED lets several workers run without taking the same row.
    return db.scalar(
        select(OutboxMessage)
        .where(OutboxMessage.status == OutboxStatus.PENDING, OutboxMessage.next_attempt_at <= now)
        .order_by(OutboxMessage.next_attempt_at, OutboxMessage.id)
        .limit(1)
        .with_for_update(skip_locked=True)
    )


def _idempotency_key(message: OutboxMessage) -> str:
    """The same on every retry of this row. Ids start over in a new database, while the
    provider remembers the old one's keys, so the creation time makes it unique."""
    return f"outbox-{message.id}-{int(message.created_at.timestamp() * 1_000_000)}"


def _send_sms(db: Session, message: OutboxMessage, now: datetime) -> bool:
    """Returns False when the message is no longer useful, e.g. after the worker was down."""
    reservation = db.get(Reservation, message.reservation_id)
    purpose = message.payload.get("purpose")
    if purpose == "code" and not (
        reservation.status == ReservationStatus.PENDING_VERIFICATION and reservation.holds_slot(now)
    ):
        return False  # confirmed by staff meanwhile, or the hold ran out
    if purpose == "reminder" and not (
        reservation.status == ReservationStatus.CONFIRMED and reservation.start_time > now
    ):
        return False  # cancelled, or the appointment is already over
    sms.send_sms(
        message.payload["to"],
        message.payload["body"],
        idempotency_key=_idempotency_key(message),
    )
    return True


def _create_checkout(db: Session, message: OutboxMessage) -> bool:
    """Returns False when there is nothing to do (waived, or booking not confirmed)."""
    payment = db.get(Payment, message.payload["payment_id"], with_for_update=True)
    if payment is None or payment.status != PaymentStatus.PENDING:
        return False
    reservation = db.get(Reservation, payment.reservation_id)
    if reservation.status != ReservationStatus.CONFIRMED:
        return False
    salon = db.get(Salon, reservation.salon_id)
    service = db.get(Service, reservation.service_id) if reservation.service_id else None
    if "expires_at" not in message.payload:
        # Set once: Stripe rejects a retry whose parameters differ from the first try's.
        expires_at = int((datetime.now(UTC) + payments.CHECKOUT_LIFETIME).timestamp())
        message.payload = {**message.payload, "expires_at": expires_at}
    checkout = payments.create_checkout(
        payment_id=payment.id,
        reservation_id=reservation.id,
        salon_id=salon.id,
        amount_cents=payment.amount_cents,
        currency=payment.currency,
        description=f"Deposit: {service.name if service else 'appointment'} at {salon.name}",
        expires_at=message.payload["expires_at"],
        # Same key on every retry of this row: Stripe returns the first session.
        idempotency_key=_idempotency_key(message),
    )
    payment.checkout_session_id = checkout.session_id
    payment.checkout_url = checkout.url
    payment.status = PaymentStatus.AWAITING_PAYMENT
    return True


def _refund(db: Session, message: OutboxMessage) -> bool:
    """Returns False when there is nothing left to refund."""
    payment = db.get(Payment, message.payload["payment_id"], with_for_update=True)
    if payment is None or payment.status != PaymentStatus.REFUNDING:
        return False
    payment.refund_id = payments.refund(
        payment_id=payment.id,
        payment_intent_id=payment.payment_intent_id,
        # Same key on every retry of this row: Stripe never refunds twice.
        idempotency_key=_idempotency_key(message),
    )
    payment.status = PaymentStatus.REFUNDED
    return True


def _give_up(db: Session, message: OutboxMessage, error: str) -> None:
    message.status = OutboxStatus.FAILED
    message.last_error = error
    logger.warning("Gave up on outbox %s (%s): %s", message.id, message.kind, error)
    if message.kind in (OutboxKind.PAYMENT, OutboxKind.REFUND):
        payment = db.get(Payment, message.payload["payment_id"], with_for_update=True)
        if payment is None:
            return
        if message.kind == OutboxKind.PAYMENT and payment.status == PaymentStatus.PENDING:
            payment.status = PaymentStatus.FAILED
        elif message.kind == OutboxKind.REFUND and payment.status == PaymentStatus.REFUNDING:
            payment.status = PaymentStatus.REFUND_FAILED


def _forget_code(message: OutboxMessage) -> None:
    """A verification code is only kept until its SMS is sent or given up on."""
    if message.payload.get("purpose") == "code":
        body = re.sub(r"\b\d{6}\b", "******", message.payload["body"])
        message.payload = {**message.payload, "body": body}


def _process(db: Session, message: OutboxMessage, now: datetime) -> None:
    message.attempts += 1
    token = correlation_id.set(str(message.payload.get("correlationId", "-")))
    try:
        try:
            if message.kind == OutboxKind.SMS:
                done = _send_sms(db, message, now)
            elif message.kind == OutboxKind.PAYMENT:
                done = _create_checkout(db, message)
            else:
                done = _refund(db, message)
        except SQLAlchemyError:
            raise  # our own database, not the foreign service: handled by run()
        except PermanentError as exc:
            _give_up(db, message, str(exc))
        except Exception as exc:  # network errors, timeouts, rate limits, outages
            error = f"{type(exc).__name__}: {exc}"
            if message.attempts >= MAX_ATTEMPTS:
                _give_up(db, message, error)
            else:
                message.last_error = error
                message.next_attempt_at = now + retry_delay(message.attempts)
                logger.info("Outbox %s failed (attempt %s), retrying: %s", message.id, message.attempts, error)
        else:
            message.status = OutboxStatus.SENT if done else OutboxStatus.CANCELLED
        if message.status != OutboxStatus.PENDING:
            _forget_code(message)
    finally:
        correlation_id.reset(token)


def process_due(db: Session, now: datetime | None = None) -> int:
    """Handle up to BATCH_SIZE due rows, one transaction each. Returns how many."""
    handled = 0
    while handled < BATCH_SIZE:
        current = now or datetime.now(UTC)
        message = _claim_next(db, current)
        if message is None:
            break
        _process(db, message, current)
        db.commit()
        handled += 1
    return handled


def run() -> None:
    configure_json_logging(level=logging.INFO)
    logger.info(
        "Outbox worker started (SMS: %s, payments: %s)", settings.sms_backend, settings.payments_backend
    )
    db_failures = 0
    while True:
        try:
            with SessionLocal() as db:
                handled = process_due(db)
            db_failures = 0
        except SQLAlchemyError:
            # The database is down or restarting: back off instead of spinning.
            db_failures += 1
            delay = min(2**db_failures, 60)
            logger.exception("Database error; retrying in %s s", delay)
            time.sleep(delay)
            continue
        if handled < BATCH_SIZE:
            time.sleep(POLL_SECONDS)


if __name__ == "__main__":
    run()
