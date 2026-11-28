import enum
from datetime import datetime

from sqlalchemy import DateTime, Enum, ForeignKey, Index, String, func, text
from sqlalchemy.orm import Mapped, mapped_column

from bookbeau.db.base import Base


class UserRole(enum.StrEnum):
    OWNER = "owner"
    STYLIST = "stylist"


class User(Base):
    """A salon staff account. The owner is also a stylist and can take bookings.

    Each account belongs to exactly one salon; emails are unique across all salons.
    """

    __tablename__ = "users"
    __table_args__ = (
        # Each salon has exactly one owner.
        Index(
            "uq_users_one_owner_per_salon",
            "salon_id",
            unique=True,
            postgresql_where=text("role = 'owner'"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    salon_id: Mapped[int] = mapped_column(
        ForeignKey("salons.id", ondelete="CASCADE"), index=True
    )
    email: Mapped[str] = mapped_column(String(320), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    display_name: Mapped[str] = mapped_column(String(100))
    role: Mapped[UserRole] = mapped_column(
        Enum(UserRole, name="user_role", values_callable=lambda e: [m.value for m in e])
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
