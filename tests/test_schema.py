"""Database-level guarantees the reservation logic (Milestone 2) will rely on."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm.exc import StaleDataError

from bookbeau.db.session import SessionLocal, engine
from bookbeau.models.reservation import ContactType, Reservation, ReservationStatus
from bookbeau.models.user import User, UserRole

START = datetime(2026, 12, 1, 14, 0, tzinfo=UTC)


def _reservation(stylist_id: int, start: datetime, minutes: int, key: str, **extra) -> Reservation:
    return Reservation(
        stylist_id=stylist_id,
        customer_name="Jane",
        contact_type=ContactType.EMAIL,
        contact_value="jane@example.com",
        start_time=start,
        end_time=start + timedelta(minutes=minutes),
        idempotency_key=key,
        **extra,
    )


@pytest.fixture
def stylist_id() -> int:
    with SessionLocal() as db:
        user = User(email="s@salon.com", password_hash="x", display_name="S", role=UserRole.STYLIST)
        db.add(user)
        db.commit()
        return user.id


def test_overlapping_active_reservations_are_rejected(stylist_id):
    with SessionLocal() as db:
        db.add(_reservation(stylist_id, START, 45, "a"))
        db.commit()
        db.add(_reservation(stylist_id, START + timedelta(minutes=30), 45, "b"))
        with pytest.raises(IntegrityError, match="excl_reservations_no_overlap"):
            db.commit()


def test_back_to_back_and_cancelled_reservations_are_allowed(stylist_id):
    with SessionLocal() as db:
        db.add(_reservation(stylist_id, START, 45, "a", status=ReservationStatus.CANCELLED))
        db.add(_reservation(stylist_id, START, 45, "b"))
        db.add(_reservation(stylist_id, START + timedelta(minutes=45), 30, "c"))
        db.commit()


def test_idempotency_key_is_unique(stylist_id):
    with SessionLocal() as db:
        db.add(_reservation(stylist_id, START, 30, "same"))
        db.commit()
        db.add(_reservation(stylist_id, START + timedelta(hours=2), 30, "same"))
        with pytest.raises(IntegrityError):
            db.commit()


def test_concurrent_update_is_detected(stylist_id):
    with SessionLocal() as db:
        reservation = _reservation(stylist_id, START, 30, "a")
        db.add(reservation)
        db.commit()
        reservation_id = reservation.id

    with SessionLocal() as first, SessionLocal() as second:
        a = first.get(Reservation, reservation_id)
        b = second.get(Reservation, reservation_id)
        a.status = ReservationStatus.CONFIRMED
        first.commit()
        b.status = ReservationStatus.CANCELLED
        with pytest.raises(StaleDataError):
            second.commit()


def test_only_one_owner_can_exist():
    with SessionLocal() as db:
        db.add(User(email="a@salon.com", password_hash="x", display_name="A", role=UserRole.OWNER))
        db.commit()
        db.add(User(email="b@salon.com", password_hash="x", display_name="B", role=UserRole.OWNER))
        with pytest.raises(IntegrityError, match="uq_users_single_owner"):
            db.commit()


def test_migrations_downgrade_and_upgrade_cleanly():
    from alembic import command
    from alembic.config import Config

    from conftest import ALEMBIC_INI

    config = Config(str(ALEMBIC_INI))
    engine.dispose()
    command.downgrade(config, "base")
    command.upgrade(config, "head")
