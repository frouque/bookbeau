from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, SmallInteger, String, func
from sqlalchemy.orm import Mapped, mapped_column

from bookbeau.db.base import Base


class Salon(Base):
    """A salon using the service. Staff, catalog, feedback, media and
    reservations all belong to exactly one salon."""

    __tablename__ = "salons"
    __table_args__ = (
        CheckConstraint(
            "deposit_percent BETWEEN 0 AND 100", name="ck_salons_deposit_percent_range"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    # IANA time zone name (e.g. "America/Toronto"). Working hours are in this zone.
    timezone: Mapped[str] = mapped_column(String(64))
    # Share of a service's price taken as a deposit when booking; 0 means no deposit.
    deposit_percent: Mapped[int] = mapped_column(SmallInteger, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
