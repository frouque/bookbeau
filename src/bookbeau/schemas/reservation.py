from datetime import datetime
from typing import Literal

from pydantic import AwareDatetime, Field

from bookbeau.models.payment import PaymentStatus
from bookbeau.models.reservation import ReservationStatus
from bookbeau.schemas.base import APIModel


class Contact(APIModel):
    """How to reach the client. Only SMS (phone) is supported for now."""

    type: Literal["phone"]
    value: str = Field(
        pattern=r"^\+[1-9]\d{7,14}$", description="E.164 phone number, e.g. +15145550123"
    )


class ReservationUpdate(APIModel):
    """Body of PUT /reservations/{reservationId}: reschedule or reassign."""

    stylist_id: int
    service_id: int
    start_time: AwareDatetime = Field(description="With a UTC offset, e.g. 2026-10-02T14:00:00Z")


class ReservationCreate(ReservationUpdate):
    customer_name: str = Field(min_length=1, max_length=100)
    contact: Contact


class ReservationConfirm(APIModel):
    code: str | None = Field(
        default=None,
        pattern=r"^\d{6}$",
        description="The 6-digit code sent by SMS. Staff of the salon may leave it out.",
    )


class PaymentRead(APIModel):
    """The reservation's deposit. Send the client to checkoutUrl to pay it."""

    status: PaymentStatus
    amount_cents: int
    currency: str
    checkout_url: str | None = Field(
        description="Set once the reservation is confirmed and the checkout is ready."
    )


class ReservationPublic(APIModel):
    """What anyone can see: when a stylist is busy, without who booked."""

    id: int
    stylist_id: int
    service_id: int | None
    start_time: datetime
    end_time: datetime
    status: ReservationStatus


class ReservationRead(ReservationPublic):
    """The full reservation, for the client who booked it and for staff."""

    salon_id: int
    customer_name: str
    contact: Contact
    expires_at: datetime | None = Field(
        description="When an unconfirmed reservation stops holding its slot."
    )
    version: int = Field(description="Send in If-Match when updating or cancelling.")
    created_at: datetime
    sms_failed: bool = Field(
        description="An SMS to the client could not be sent; contact them yourself."
    )
    payment: PaymentRead | None = Field(description="The deposit, if the salon takes one.")
