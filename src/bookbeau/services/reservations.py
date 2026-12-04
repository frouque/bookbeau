import hashlib
import secrets
import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from psycopg.errors import DeadlockDetected
from sqlalchemy import and_, or_, select, update
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session
from sqlalchemy.orm.exc import StaleDataError

from bookbeau.core.errors import (
    ConflictError,
    ForbiddenError,
    InvalidRequestError,
    PreconditionFailedError,
    PreconditionRequiredError,
    not_found,
)
from bookbeau.core.logging import get_correlation_id
from bookbeau.core.security import hash_password, verify_password
from bookbeau.models.outbox import OutboxKind, OutboxMessage, OutboxStatus
from bookbeau.models.payment import Payment, PaymentStatus
from bookbeau.models.reservation import ContactType, Reservation, ReservationStatus
from bookbeau.models.salon import Salon
from bookbeau.models.service import Service, stylist_services
from bookbeau.models.user import User, UserRole
from bookbeau.models.working_hours import WorkingHours
from bookbeau.schemas.reservation import ReservationCreate, ReservationUpdate
from bookbeau.services.payments import collect_deposit, release_deposit, request_deposit
from bookbeau.services.users import ensure_can_manage, get_user

# How long an unconfirmed reservation holds its slot.
HOLD_MINUTES = 15
# Wrong codes allowed before the slot is released.
MAX_CODE_ATTEMPTS = 5
# When the reminder SMS is sent, before a confirmed appointment.
REMINDER_BEFORE = timedelta(hours=24)

# Tries of a booking or reschedule that Postgres aborted to break a deadlock.
DEADLOCK_TRIES = 3

PENDING = ReservationStatus.PENDING_VERIFICATION
CONFIRMED = ReservationStatus.CONFIRMED


def _retry_on_deadlock[T](db: Session, attempt: Callable[[], T]) -> T:
    """Run attempt(), retrying with backoff if Postgres aborted it to break a deadlock.

    Two requests inserting overlapping slots (or the same Idempotency-Key) can
    each wait on the other's row in the constraint checks. Postgres then aborts
    one; on retry it sees the winner's committed row and answers normally.
    """
    for n in range(DEADLOCK_TRIES):
        try:
            return attempt()
        except OperationalError as exc:
            db.rollback()
            if not isinstance(exc.orig, DeadlockDetected) or n == DEADLOCK_TRIES - 1:
                raise
            time.sleep(0.05 * 2**n)
    raise AssertionError("unreachable")


def _slot_unavailable() -> ConflictError:
    return ConflictError("Stylist is already booked for this time.", "slot_unavailable")


def _invalid(message: str) -> InvalidRequestError:
    return InvalidRequestError(message, "invalid_request")


def _commit(db: Session) -> None:
    try:
        db.commit()
    except StaleDataError:
        # Someone else changed the row between our read and our write.
        db.rollback()
        raise ConflictError(
            "The reservation was changed at the same time; reload it and retry.", "conflict"
        ) from None
    except IntegrityError as exc:
        db.rollback()
        if "excl_reservations_no_overlap" in str(exc.orig):
            raise _slot_unavailable() from None
        raise


def _lock_schedule(db: Session, stylist_id: int) -> None:
    """Make bookings of one stylist take turns until the transaction ends.

    The overlap constraint alone prevents double-booking, but simultaneous inserts
    wait on each other in it and deadlock. The weaker FOR NO KEY UPDATE lets other
    tables keep referencing the stylist's row.
    """
    db.execute(select(User.id).where(User.id == stylist_id).with_for_update(key_share=True))


def _expire_stale_holds(db: Session, stylist_id: int, now: datetime) -> None:
    """Mark the stylist's unconfirmed reservations whose hold ran out as expired.

    The overlap constraint counts every pending reservation, so stale holds must
    be released before booking or they would block their slot forever.
    """
    expired = db.scalars(
        update(Reservation)
        .where(
            Reservation.stylist_id == stylist_id,
            Reservation.status == PENDING,
            Reservation.expires_at <= now,
        )
        .values(status=ReservationStatus.EXPIRED, version=Reservation.version + 1)
        .returning(Reservation.id)
        .execution_options(synchronize_session=False)
    ).all()
    for reservation_id in expired:
        release_deposit(db, reservation_id)


def _check_booking(
    db: Session, stylist_id: int, service_id: int, start: datetime, now: datetime
) -> tuple[User, Service, Salon, datetime]:
    """Check the stylist offers the service at that time; return them, the salon and end time."""
    stylist = db.get(User, stylist_id)
    if stylist is None:
        raise _invalid("stylistId does not exist.")
    service = db.scalar(
        select(Service)
        .join(stylist_services, stylist_services.c.service_id == Service.id)
        .where(stylist_services.c.stylist_id == stylist_id, Service.id == service_id)
    )
    if service is None:
        raise _invalid("stylistId does not offer this service.")
    if start <= now:
        raise _invalid("startTime must be in the future.")

    end = start + timedelta(minutes=service.duration_minutes)
    salon = db.get(Salon, stylist.salon_id)
    # Working hours are in the salon's local time.
    tz = ZoneInfo(salon.timezone)
    local_start, local_end = start.astimezone(tz), end.astimezone(tz)
    within_hours = local_start.date() == local_end.date() and db.scalar(
        select(WorkingHours.id)
        .where(
            WorkingHours.stylist_id == stylist_id,
            WorkingHours.weekday == local_start.weekday(),
            WorkingHours.start_time <= local_start.time(),
            WorkingHours.end_time >= local_end.time(),
        )
        .limit(1)
    ) is not None
    if not within_hours:
        raise InvalidRequestError(
            "The stylist does not work at this time.", "outside_working_hours"
        )
    return stylist, service, salon, end


def _code_message(salon: Salon, service: Service, stylist: User, start: datetime, code: str) -> str:
    local = start.astimezone(ZoneInfo(salon.timezone))
    return (
        f"{salon.name}: your code is {code}. Enter it within {HOLD_MINUTES} minutes to confirm "
        f"your {service.name} with {stylist.display_name} on {local:%a %b %d at %H:%M}."
    )


def _cancel_reminders(db: Session, reservation_id: int) -> None:
    # No autoflush: the caller's changes are flushed by _commit, which maps their errors.
    with db.no_autoflush:
        db.execute(
            update(OutboxMessage)
            .where(
                OutboxMessage.reservation_id == reservation_id,
                OutboxMessage.status == OutboxStatus.PENDING,
                OutboxMessage.payload["purpose"].astext == "reminder",
            )
            .values(status=OutboxStatus.CANCELLED)
            .execution_options(synchronize_session=False)
        )


def _schedule_reminder(db: Session, reservation: Reservation, now: datetime) -> None:
    """Queue the reminder SMS of a confirmed reservation, replacing any earlier one.

    The outbox worker sends it REMINDER_BEFORE the appointment; none is sent if
    that moment has already passed.
    """
    _cancel_reminders(db, reservation.id)
    send_at = reservation.start_time - REMINDER_BEFORE
    if reservation.status != CONFIRMED or send_at <= now:
        return
    with db.no_autoflush:
        salon = db.get(Salon, reservation.salon_id)
        stylist = db.get(User, reservation.stylist_id)
        service = db.get(Service, reservation.service_id) if reservation.service_id else None
    local = reservation.start_time.astimezone(ZoneInfo(salon.timezone))
    body = (
        f"Reminder from {salon.name}: your {service.name if service else 'appointment'} "
        f"with {stylist.display_name} is on {local:%a %b %d at %H:%M}."
    )
    db.add(
        OutboxMessage(
            reservation_id=reservation.id,
            kind=OutboxKind.SMS,
            next_attempt_at=send_at,
            payload={
                "purpose": "reminder",
                "to": reservation.contact_value,
                "body": body,
                "correlationId": get_correlation_id(),
            },
        )
    )


def _replay(db: Session, idempotency_key: str, request_hash: str) -> Reservation | None:
    """The reservation an earlier request with this key created, if any."""
    existing = db.scalar(
        select(Reservation).where(Reservation.idempotency_key == idempotency_key)
    )
    if existing is not None and existing.request_hash != request_hash:
        raise ConflictError(
            "This Idempotency-Key was already used for a different request.",
            "idempotency_key_reused",
        )
    return existing


def create_reservation(db: Session, data: ReservationCreate, idempotency_key: str) -> Reservation:
    """Hold the slot until the client confirms with the code sent by SMS.

    A retry with the same Idempotency-Key and body returns the original
    reservation instead of booking again.
    """
    request_hash = hashlib.sha256(data.model_dump_json().encode()).hexdigest()
    return _retry_on_deadlock(db, lambda: _create(db, data, idempotency_key, request_hash))


def _create(
    db: Session, data: ReservationCreate, idempotency_key: str, request_hash: str
) -> Reservation:
    if (existing := _replay(db, idempotency_key, request_hash)) is not None:
        return existing

    now = datetime.now(UTC)
    start = data.start_time.astimezone(UTC)  # responses always give times in UTC
    stylist, service, salon, end = _check_booking(db, data.stylist_id, data.service_id, start, now)
    _lock_schedule(db, stylist.id)
    _expire_stale_holds(db, stylist.id, now)

    code = f"{secrets.randbelow(10**6):06d}"
    reservation = Reservation(
        salon_id=salon.id,
        stylist_id=stylist.id,
        service_id=service.id,
        customer_name=data.customer_name,
        contact_type=ContactType.PHONE,
        contact_value=data.contact.value,
        start_time=start,
        end_time=end,
        expires_at=now + timedelta(minutes=HOLD_MINUTES),
        verification_code_hash=hash_password(code),
        idempotency_key=idempotency_key,
        request_hash=request_hash,
    )
    db.add(reservation)
    try:
        db.flush()  # assigns reservation.id; the overlap constraint is checked here
        # Same transaction: the SMS is queued if and only if the booking is saved.
        # The outbox worker sends it; the API never calls Twilio itself.
        db.add(
            OutboxMessage(
                reservation_id=reservation.id,
                kind=OutboxKind.SMS,
                payload={
                    "purpose": "code",
                    "to": data.contact.value,
                    "body": _code_message(salon, service, stylist, start, code),
                    "correlationId": get_correlation_id(),
                },
            )
        )
        request_deposit(db, reservation, service.price, salon.deposit_percent)
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        # A concurrent request with the same key got there first: answer as a replay.
        if (existing := _replay(db, idempotency_key, request_hash)) is not None:
            return existing
        if "excl_reservations_no_overlap" in str(exc.orig):
            raise _slot_unavailable() from None
        raise
    return reservation


def confirm_reservation(
    db: Session, reservation_id: int, code: str | None, user: User | None
) -> Reservation:
    """Confirm with the code sent by SMS. Staff who may manage the reservation can
    confirm without a code, e.g. after reaching a client whose SMS failed.

    Only then can the client pay the deposit, if the salon takes one.
    """
    return _retry_on_deadlock(db, lambda: _confirm(db, reservation_id, code, user))


def _confirm(
    db: Session, reservation_id: int, code: str | None, user: User | None
) -> Reservation:
    reservation = db.get(Reservation, reservation_id)
    if reservation is None:
        raise not_found("Reservation")
    if code is None:
        if user is None:
            raise _invalid("code is required.")
        if reservation.salon_id != user.salon_id:
            raise not_found("Reservation")
        ensure_can_manage(user, reservation.salon_id, reservation.stylist_id)
    if reservation.status != PENDING:
        raise ConflictError(
            f"This reservation is {reservation.status.value}, not awaiting a code.",
            "not_pending",
        )
    # The deposit is always updated before changing the reservation: its lookup would
    # otherwise flush that change outside _commit, which maps the errors.
    if reservation.expires_at <= datetime.now(UTC):
        release_deposit(db, reservation.id)
        reservation.status = ReservationStatus.EXPIRED
        _commit(db)
        raise ConflictError(
            "The hold on this slot ran out; please book again.", "reservation_expired"
        )

    if code is not None and not verify_password(code, reservation.verification_code_hash):
        attempts_left = MAX_CODE_ATTEMPTS - reservation.verification_attempts - 1
        if attempts_left <= 0:
            release_deposit(db, reservation.id)
            reservation.status = ReservationStatus.EXPIRED
        reservation.verification_attempts += 1
        _commit(db)
        if attempts_left <= 0:
            raise InvalidRequestError(
                "Wrong code. Too many attempts; the slot was released.", "invalid_code"
            )
        raise InvalidRequestError(
            f"Wrong code. {attempts_left} attempts left.", "invalid_code"
        )

    collect_deposit(db, reservation.id)
    reservation.status = CONFIRMED
    reservation.expires_at = None
    reservation.verification_code_hash = None
    _schedule_reminder(db, reservation, datetime.now(UTC))
    _commit(db)
    return reservation


def get_reservation(db: Session, user: User, reservation_id: int) -> Reservation:
    """A reservation the user may manage: the owner's salon's, or the stylist's own."""
    reservation = db.get(Reservation, reservation_id)
    # Another salon's reservations are reported as not found.
    if reservation is None or reservation.salon_id != user.salon_id:
        raise not_found("Reservation")
    ensure_can_manage(user, reservation.salon_id, reservation.stylist_id)
    return reservation


def _check_version(reservation: Reservation, if_match: str | None) -> None:
    """Reject changes based on an outdated read (e.g. a reschedule racing a cancel)."""
    if if_match is None:
        raise PreconditionRequiredError(
            "Send the reservation's version in an If-Match header."
        )
    if if_match.strip().removeprefix("W/").strip('"') != str(reservation.version):
        raise PreconditionFailedError(
            "The reservation changed since you read it; reload it and retry."
        )


def _ensure_active(reservation: Reservation, now: datetime) -> None:
    if reservation.holds_slot(now):
        return
    raise ConflictError(
        "Only pending or confirmed reservations can be changed.", "not_active"
    )


def update_reservation(
    db: Session, user: User, reservation_id: int, data: ReservationUpdate, if_match: str | None
) -> Reservation:
    return _retry_on_deadlock(db, lambda: _update(db, user, reservation_id, data, if_match))


def _update(
    db: Session, user: User, reservation_id: int, data: ReservationUpdate, if_match: str | None
) -> Reservation:
    reservation = get_reservation(db, user, reservation_id)
    _check_version(reservation, if_match)
    now = datetime.now(UTC)
    _ensure_active(reservation, now)

    start = data.start_time.astimezone(UTC)
    stylist, service, _, end = _check_booking(db, data.stylist_id, data.service_id, start, now)
    if stylist.salon_id != reservation.salon_id:
        raise _invalid("stylistId does not exist in this salon.")
    # A stylist can't hand their booking to a colleague; the owner can.
    ensure_can_manage(user, reservation.salon_id, stylist.id)
    _lock_schedule(db, stylist.id)
    _expire_stale_holds(db, stylist.id, now)

    reservation.stylist_id = stylist.id
    reservation.service_id = service.id
    reservation.start_time = start
    reservation.end_time = end
    _schedule_reminder(db, reservation, now)
    _commit(db)
    return reservation


def cancel_reservation(db: Session, user: User, reservation_id: int, if_match: str | None) -> None:
    """Cancelling keeps the row for history, frees the slot and refunds a paid deposit."""
    reservation = get_reservation(db, user, reservation_id)
    _check_version(reservation, if_match)
    _ensure_active(reservation, datetime.now(UTC))
    # Before changing the reservation: its lookup would otherwise flush that change
    # outside _commit, which maps the errors.
    release_deposit(db, reservation.id)
    reservation.status = ReservationStatus.CANCELLED
    _cancel_reminders(db, reservation.id)
    _commit(db)


def _complete_past_reservations(db: Session, salon_id: int) -> None:
    """Mark the salon's confirmed reservations that have ended as completed."""
    db.execute(
        update(Reservation)
        .where(
            Reservation.salon_id == salon_id,
            Reservation.status == CONFIRMED,
            Reservation.end_time <= datetime.now(UTC),
        )
        .values(status=ReservationStatus.COMPLETED, version=Reservation.version + 1)
        .execution_options(synchronize_session=False)
    )
    db.commit()


def list_salon_reservations(
    db: Session,
    user: User,
    salon_id: int,
    status: ReservationStatus | None,
    needs_attention: bool = False,
) -> list[Reservation]:
    """The owner sees the whole salon's reservations; a stylist sees their own.

    needs_attention keeps the active ones where an SMS to the client could not
    be sent or the deposit failed, and any whose refund failed, so staff can step in.
    """
    if user.salon_id != salon_id:
        raise ForbiddenError("You can only view your own salon's reservations.")
    _complete_past_reservations(db, salon_id)
    query = (
        select(Reservation)
        .where(Reservation.salon_id == salon_id)
        .order_by(Reservation.start_time, Reservation.id)
    )
    if user.role != UserRole.OWNER:
        query = query.where(Reservation.stylist_id == user.id)
    if status is not None:
        query = query.where(Reservation.status == status)
    if needs_attention:
        query = query.outerjoin(Payment).where(
            or_(
                and_(
                    Reservation.status.in_((PENDING, CONFIRMED)),
                    or_(Reservation.sms_failed, Payment.status == PaymentStatus.FAILED),
                ),
                Payment.status == PaymentStatus.REFUND_FAILED,
            )
        )
    return list(db.scalars(query))


def list_busy_slots(db: Session, stylist_id: int) -> list[Reservation]:
    """The stylist's upcoming reservations that currently hold their slot."""
    get_user(db, stylist_id)
    now = datetime.now(UTC)
    return list(
        db.scalars(
            select(Reservation)
            .where(
                Reservation.stylist_id == stylist_id,
                Reservation.end_time > now,
                or_(
                    Reservation.status == CONFIRMED,
                    and_(Reservation.status == PENDING, Reservation.expires_at > now),
                ),
            )
            .order_by(Reservation.start_time)
        )
    )
