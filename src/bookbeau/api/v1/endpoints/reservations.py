from typing import Annotated

from fastapi import APIRouter, Header, status

from bookbeau.api.v1.dependencies import DbSession
from bookbeau.models.reservation import Reservation
from bookbeau.schemas.reservation import (
    ReservationCreate,
    ReservationRead,
    ReservationVerify,
)
from bookbeau.services import reservations as reservation_service

router = APIRouter(prefix="/reservations", tags=["Reservations"])


@router.get("", response_model=list[ReservationRead], summary="List all reservations")
def list_reservations(db: DbSession) -> list[Reservation]:
    return reservation_service.list_reservations(db)


@router.get(
    "/{stylist_id}",
    response_model=list[ReservationRead],
    summary="List a stylist's reservations",
    responses={404: {"description": "The stylist does not exist."}},
)
def list_stylist_reservations(stylist_id: int, db: DbSession) -> list[Reservation]:
    return reservation_service.list_stylist_reservations(db, stylist_id)


@router.post(
    "",
    response_model=ReservationRead,
    status_code=status.HTTP_201_CREATED,
    summary="Request a reservation and send a verification code by SMS",
    description=(
        "Send an ISO 8601 startTime with the salon's local UTC offset and an "
        "Idempotency-Key. The selected service must be offered by the stylist "
        "and fit within one of their working-hour blocks. The time remains held "
        "for 10 minutes while the customer verifies the code."
    ),
    responses={
        400: {"description": "Invalid request or booking outside working hours."},
        404: {"description": "The stylist does not exist."},
        409: {"description": "The time is unavailable or the key was reused."},
        503: {"description": "The verification SMS could not be sent."},
    },
)
def create_reservation(
    data: ReservationCreate,
    db: DbSession,
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key", min_length=1, max_length=255)],
) -> Reservation:
    return reservation_service.create_reservation(db, data, idempotency_key)


@router.post(
    "/{reservation_id}/verify",
    response_model=ReservationRead,
    summary="Verify a reservation by SMS code",
    description=(
        "A correct code confirms the pending reservation. Codes expire after "
        "10 minutes and the reservation expires after five incorrect attempts."
    ),
    responses={
        400: {"description": "The verification code is incorrect."},
        404: {"description": "The reservation does not exist."},
        409: {"description": "The reservation cannot be verified."},
        410: {"description": "The verification code has expired."},
        429: {"description": "Too many incorrect codes were submitted."},
    },
)
def verify_reservation(
    reservation_id: int, data: ReservationVerify, db: DbSession
) -> Reservation:
    return reservation_service.verify_reservation(db, reservation_id, data.code)