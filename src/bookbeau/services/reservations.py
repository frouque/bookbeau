import hashlib
import hmac
import logging
import secrets
from datetime import UTC, datetime, timedelta

from requests import RequestException
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy.orm.exc import StaleDataError
from twilio.base.exceptions import TwilioException

from bookbeau.core.config import settings
from bookbeau.core.errors import APIError, not_found
from bookbeau.integrations.sms import send_verification_code
from bookbeau.models.reservation import ContactType, Reservation, ReservationStatus
from bookbeau.models.service import Service, stylist_services
from bookbeau.models.user import User
from bookbeau.models.working_hours import WorkingHours
from bookbeau.schemas.reservation import ReservationCreate

VERIFICATION_TTL = timedelta(minutes=10)
MAX_VERIFICATION_ATTEMPTS = 5
logger = logging.getLogger(__name__)


def _code_hash(reservation_id: int, code: str) -> str:
    message = f"{reservation_id}:{code}".encode()
    return hmac.new(settings.jwt_secret.encode(), message, hashlib.sha256).hexdigest()


def _matches_request(reservation: Reservation, data: ReservationCreate) -> bool:
    return (
        reservation.stylist_id == data.stylist_id
        and reservation.service_id == data.service_id
        and reservation.customer_name == data.customer_name
        and reservation.contact_type == ContactType.PHONE
        and reservation.contact_value == data.phone
        and reservation.start_time == data.start_time
    )


def _reservation_conflict() -> APIError:
    return APIError(409, "reservation_unavailable", "That time is no longer available.")


def _complete_past_reservations(db: Session, stylist_id: int | None = None) -> None:
    now = datetime.now(UTC)
    conditions = [
        Reservation.status == ReservationStatus.CONFIRMED,
        Reservation.end_time <= now,
    ]
    if stylist_id is not None:
        conditions.append(Reservation.stylist_id == stylist_id)
    db.execute(
        update(Reservation)
        .where(*conditions)
        .values(
            status=ReservationStatus.COMPLETED,
            version=Reservation.version + 1,
            updated_at=now,
        )
    )
    db.commit()


def list_reservations(db: Session) -> list[Reservation]:
    _complete_past_reservations(db)
    return list(db.scalars(select(Reservation).order_by(Reservation.id)))


def list_stylist_reservations(db: Session, stylist_id: int) -> list[Reservation]:
    if db.get(User, stylist_id) is None:
        raise not_found("Stylist")
    _complete_past_reservations(db, stylist_id)
    return list(
        db.scalars(
            select(Reservation)
            .where(Reservation.stylist_id == stylist_id)
            .order_by(Reservation.id)
        )
    )


def _validate_booking(db: Session, data: ReservationCreate) -> tuple[Service, datetime]:
    stylist = db.get(User, data.stylist_id)
    if stylist is None:
        raise not_found("Stylist")

    service = db.scalar(
        select(Service)
        .join(stylist_services, stylist_services.c.service_id == Service.id)
        .where(
            stylist_services.c.stylist_id == data.stylist_id,
            stylist_services.c.service_id == data.service_id,
        )
    )
    if service is None:
        raise APIError(400, "invalid_request", "The stylist does not offer this service.")

    end_time = data.start_time + timedelta(minutes=service.duration_minutes)
    if end_time.date() != data.start_time.date():
        raise APIError(400, "invalid_request", "The service must fit within one working day.")

    local_start = data.start_time.timetz().replace(tzinfo=None)
    local_end = end_time.timetz().replace(tzinfo=None)
    blocks = db.scalars(
        select(WorkingHours).where(
            WorkingHours.stylist_id == data.stylist_id,
            WorkingHours.weekday == data.start_time.weekday(),
        )
    )
    if not any(block.start_time <= local_start and local_end <= block.end_time for block in blocks):
        raise APIError(400, "invalid_request", "The booking must fit within the stylist's working hours.")
    if data.start_time <= datetime.now(UTC):
        raise APIError(400, "invalid_request", "The booking must start in the future.")

    return service, end_time


def _same_key_reservation(
    db: Session, idempotency_key: str, data: ReservationCreate
) -> Reservation | None:
    reservation = db.scalar(
        select(Reservation).where(Reservation.idempotency_key == idempotency_key)
    )
    if reservation is not None and not _matches_request(reservation, data):
        raise APIError(
            409,
            "idempotency_key_reused",
            "The Idempotency-Key was already used for a different request.",
        )
    return reservation


def create_reservation(
    db: Session, data: ReservationCreate, idempotency_key: str
) -> Reservation:
    existing = _same_key_reservation(db, idempotency_key, data)
    if existing is not None:
        return existing

    _, end_time = _validate_booking(db, data)
    now = datetime.now(UTC)
    db.execute(
        update(Reservation)
        .where(
            Reservation.status == ReservationStatus.PENDING_VERIFICATION,
            Reservation.expires_at <= now,
        )
        .values(status=ReservationStatus.EXPIRED)
    )

    code = f"{secrets.randbelow(1_000_000):06}"
    reservation = Reservation(
        stylist_id=data.stylist_id,
        service_id=data.service_id,
        customer_name=data.customer_name,
        contact_type=ContactType.PHONE,
        contact_value=data.phone,
        start_time=data.start_time,
        end_time=end_time,
        status=ReservationStatus.PENDING_VERIFICATION,
        expires_at=now + VERIFICATION_TTL,
        verification_code_hash=None,
        idempotency_key=idempotency_key,
    )
    db.add(reservation)
    try:
        db.flush()
        reservation.verification_code_hash = _code_hash(reservation.id, code)
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        constraint = getattr(getattr(exc.orig, "diag", None), "constraint_name", None)
        if constraint == "excl_reservations_no_overlap":
            raise _reservation_conflict() from None
        if constraint == "reservations_idempotency_key_key":
            existing = _same_key_reservation(db, idempotency_key, data)
            if existing is not None:
                return existing
        raise

    try:
        send_verification_code(data.phone, code)
    except (RuntimeError, RequestException, TwilioException) as exc:
        response = getattr(exc, "response", None)
        logger.warning(
            "Reservation verification SMS failed "
            "(provider_error_type=%s, provider_code=%s, provider_status=%s)",
            type(exc).__name__,
            getattr(exc, "code", None),
            getattr(exc, "status", None) or getattr(response, "status_code", None),
        )
        db.delete(reservation)
        db.commit()
        raise APIError(503, "sms_unavailable", "The verification message could not be sent.") from exc

    return reservation


def verify_reservation(
    db: Session, reservation_id: int, code: str
) -> Reservation:
    reservation = db.scalar(
        select(Reservation).where(Reservation.id == reservation_id).with_for_update()
    )
    if reservation is None:
        raise not_found("Reservation")

    now = datetime.now(UTC)
    if reservation.status != ReservationStatus.PENDING_VERIFICATION:
        raise APIError(409, "verification_unavailable", "This reservation cannot be verified.")
    if reservation.expires_at is None or reservation.expires_at <= now:
        reservation.status = ReservationStatus.EXPIRED
        db.commit()
        raise APIError(410, "verification_expired", "The verification code has expired.")
    if reservation.verification_attempts >= MAX_VERIFICATION_ATTEMPTS:
        reservation.status = ReservationStatus.EXPIRED
        db.commit()
        raise APIError(429, "verification_attempts_exceeded", "Too many incorrect verification codes.")

    expected_hash = _code_hash(reservation.id, code)
    if reservation.verification_code_hash is None or not hmac.compare_digest(
        reservation.verification_code_hash, expected_hash
    ):
        reservation.verification_attempts += 1
        if reservation.verification_attempts >= MAX_VERIFICATION_ATTEMPTS:
            reservation.status = ReservationStatus.EXPIRED
        try:
            db.commit()
        except StaleDataError:
            db.rollback()
            raise APIError(409, "verification_unavailable", "This reservation cannot be verified.") from None
        if reservation.status == ReservationStatus.EXPIRED:
            raise APIError(429, "verification_attempts_exceeded", "Too many incorrect verification codes.")
        raise APIError(400, "invalid_verification_code", "The verification code is incorrect.")

    reservation.status = ReservationStatus.CONFIRMED
    reservation.expires_at = None
    reservation.verification_code_hash = None
    try:
        db.commit()
    except StaleDataError:
        db.rollback()
        raise APIError(409, "verification_unavailable", "This reservation cannot be verified.") from None
    return reservation