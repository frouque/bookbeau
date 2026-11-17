import enum
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    String,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ExcludeConstraint
from sqlalchemy.orm import Mapped, mapped_column

from bookbeau.db.base import Base


class ReservationStatus(enum.StrEnum):
    PENDING_VERIFICATION = "pending_verification"
    CONFIRMED = "confirmed"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    EXPIRED = "expired"


class ContactType(enum.StrEnum):
    EMAIL = "email"
    PHONE = "phone"


def _values(e: type[enum.Enum]) -> list[str]:
    return [m.value for m in e]


class Reservation(Base):
    __tablename__ = "reservations"
    __table_args__ = (
        CheckConstraint("start_time < end_time", name="ck_reservations_order"),
        # No two pending or confirmed reservations of the same stylist may
        # overlap in time. The database enforces this, so two concurrent
        # bookings for the same slot cannot both succeed. A pending reservation
        # holds its slot until it is confirmed or marked expired.
        ExcludeConstraint(
            ("stylist_id", "="),
            (text("tstzrange(start_time, end_time)"), "&&"),
            name="excl_reservations_no_overlap",
            using="gist",
            where=text("status IN ('pending_verification', 'confirmed')"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    stylist_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    # Kept nullable so removing a service from the catalog keeps the booking history.
    service_id: Mapped[int | None] = mapped_column(
        ForeignKey("services.id", ondelete="SET NULL")
    )
    customer_name: Mapped[str] = mapped_column(String(100))
    contact_type: Mapped[ContactType] = mapped_column(
        Enum(ContactType, name="contact_type", values_callable=_values)
    )
    contact_value: Mapped[str] = mapped_column(String(320))
    start_time: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    end_time: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    status: Mapped[ReservationStatus] = mapped_column(
        Enum(ReservationStatus, name="reservation_status", values_callable=_values),
        default=ReservationStatus.PENDING_VERIFICATION,
    )
    # When an unconfirmed reservation stops holding its slot.
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    verification_code_hash: Mapped[str | None] = mapped_column(String(255))
    verification_attempts: Mapped[int] = mapped_column(default=0)
    # Client-generated Idempotency-Key header of the POST that created this row.
    idempotency_key: Mapped[str] = mapped_column(String(255), unique=True)
    # Incremented on every update; SQLAlchemy refuses an update whose row was
    # changed since it was read (prevents lost updates).
    version: Mapped[int] = mapped_column(default=1)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    __mapper_args__ = {"version_id_col": version}
