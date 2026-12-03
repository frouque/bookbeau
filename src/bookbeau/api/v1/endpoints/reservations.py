from typing import Annotated

from fastapi import APIRouter, Header, Query, status
from fastapi.responses import JSONResponse

from bookbeau.api.v1.dependencies import CurrentUser, DbSession, OptionalUser
from bookbeau.models.payment import Payment
from bookbeau.models.reservation import Reservation, ReservationStatus
from bookbeau.schemas.reservation import (
    PaymentRead,
    ReservationConfirm,
    ReservationCreate,
    ReservationPublic,
    ReservationRead,
    ReservationUpdate,
)
from bookbeau.services import payments as payment_service
from bookbeau.services import reservations as reservation_service

router = APIRouter(tags=["Reservations"])

IdempotencyKey = Annotated[
    str,
    Header(
        alias="Idempotency-Key",
        min_length=1,
        max_length=255,
        description="A unique value (e.g. a UUID) per booking; resend the same one when retrying.",
    ),
]
OptionalIdempotencyKey = Annotated[
    str | None,
    Header(
        alias="Idempotency-Key",
        min_length=1,
        max_length=255,
        description="Reuse this key to replay the same payment operation.",
    ),
]
IfMatch = Annotated[
    str | None,
    Header(alias="If-Match", description="The reservation's current version."),
]


@router.post(
    "/reservations",
    response_model=ReservationRead,
    status_code=status.HTTP_201_CREATED,
    summary="Book a stylist for a service (no account needed)",
    description=(
        "Holds the slot for 15 minutes and texts a 6-digit code to the client, who confirms "
        "with POST /reservations/{reservationId}/confirm. Retrying with the same "
        "Idempotency-Key and body returns the original reservation instead of booking twice."
    ),
)
def create_reservation(
    data: ReservationCreate, idempotency_key: IdempotencyKey, db: DbSession
) -> Reservation:
    return reservation_service.create_reservation(db, data, idempotency_key)


@router.post(
    "/reservations/{reservation_id}/confirm",
    response_model=ReservationRead,
    summary="Confirm a reservation with the code sent by SMS",
    description=(
        "Staff who may manage the reservation can confirm it without a code, "
        "e.g. after reaching by phone a client whose SMS could not be sent."
    ),
)
def confirm_reservation(
    reservation_id: int, data: ReservationConfirm, db: DbSession, user: OptionalUser
) -> Reservation:
    return reservation_service.confirm_reservation(db, reservation_id, data.code, user)


@router.get(
    "/salons/{salon_id}/reservations",
    response_model=list[ReservationRead],
    summary="List a salon's reservations (owner: all; stylist: their own)",
)
def list_salon_reservations(
    salon_id: int,
    db: DbSession,
    user: CurrentUser,
    status_filter: Annotated[ReservationStatus | None, Query(alias="status")] = None,
    needs_attention: Annotated[
        bool,
        Query(
            alias="needsAttention",
            description="Only active reservations whose SMS or deposit failed.",
        ),
    ] = False,
) -> list[Reservation]:
    return reservation_service.list_salon_reservations(
        db, user, salon_id, status_filter, needs_attention
    )


@router.get(
    "/stylists/{stylist_id}/reservations",
    response_model=list[ReservationPublic],
    summary="List a stylist's upcoming booked times",
    description="Public, for showing which slots are taken. Leaves out who booked them.",
)
def list_stylist_reservations(stylist_id: int, db: DbSession) -> list[Reservation]:
    return reservation_service.list_busy_slots(db, stylist_id)


@router.get(
    "/reservations/{reservation_id}",
    response_model=ReservationRead,
    summary="Get a reservation (owner, or its stylist)",
)
def get_reservation(reservation_id: int, db: DbSession, user: CurrentUser) -> Reservation:
    return reservation_service.get_reservation(db, user, reservation_id)


@router.put(
    "/reservations/{reservation_id}",
    response_model=ReservationRead,
    summary="Reschedule or reassign a reservation (owner, or its stylist)",
    description="Requires If-Match with the version you read; 412 if it changed since.",
)
def update_reservation(
    reservation_id: int,
    data: ReservationUpdate,
    db: DbSession,
    user: CurrentUser,
    if_match: IfMatch = None,
) -> Reservation:
    return reservation_service.update_reservation(db, user, reservation_id, data, if_match)


@router.delete(
    "/reservations/{reservation_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Cancel a reservation (owner, or its stylist)",
    description=(
        "Marks it cancelled and frees the slot; the record is kept. A paid deposit is "
        "refunded, and an unpaid one is no longer collected. "
        "Requires If-Match with the version you read; 412 if it changed since."
    ),
)
def cancel_reservation(
    reservation_id: int, db: DbSession, user: CurrentUser, if_match: IfMatch = None
) -> None:
    reservation_service.cancel_reservation(db, user, reservation_id, if_match)


@router.get(
    "/reservations/{reservation_id}/payment",
    response_model=PaymentRead,
    summary="Get a reservation's deposit (no account needed)",
    description="For the booking page to send the client to checkoutUrl. 404 if no deposit is taken.",
)
def get_payment(reservation_id: int, db: DbSession) -> Payment:
    return payment_service.get_payment(db, reservation_id)


@router.post(
    "/reservations/{reservation_id}/payment/retry",
    response_model=PaymentRead,
    summary="Retry a failed deposit checkout or refund (owner, or its stylist)",
)
def retry_payment(
    reservation_id: int,
    db: DbSession,
    user: CurrentUser,
    idempotency_key: IdempotencyKey,
) -> JSONResponse:
    fingerprint = payment_service.operation_fingerprint(
        "POST", f"/reservations/{reservation_id}/payment/retry", {}
    )
    replay = payment_service.get_idempotency_replay(db, idempotency_key, fingerprint)
    if replay is not None:
        return JSONResponse(status_code=replay.response_status, content=replay.response_body)
    reservation = reservation_service.get_reservation(db, user, reservation_id)
    payment = payment_service.retry_payment(db, reservation)
    body = payment_service.payment_response(payment)
    payment_service.save_idempotency(db, idempotency_key, fingerprint, body)
    return JSONResponse(status_code=200, content=body)

@router.post(
    "/reservations/{reservation_id}/payment/waive",
    response_model=PaymentRead,
    summary="Waive the deposit (owner, or its stylist)",
)
def waive_payment(
    reservation_id: int,
    db: DbSession,
    user: CurrentUser,
    idempotency_key: IdempotencyKey,
) -> JSONResponse:
    fingerprint = payment_service.operation_fingerprint(
        "POST", f"/reservations/{reservation_id}/payment/waive", {}
    )
    replay = payment_service.get_idempotency_replay(db, idempotency_key, fingerprint)
    if replay is not None:
        return JSONResponse(status_code=replay.response_status, content=replay.response_body)
    reservation = reservation_service.get_reservation(db, user, reservation_id)
    payment = payment_service.waive_payment(db, reservation)
    body = payment_service.payment_response(payment)
    payment_service.save_idempotency(db, idempotency_key, fingerprint, body)
    return JSONResponse(status_code=200, content=body)
