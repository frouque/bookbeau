"""Database-level guarantees the reservation logic (Milestone 2) will rely on."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm.exc import StaleDataError

from bookbeau.db.session import SessionLocal, engine
from bookbeau.models.reservation import ContactType, Reservation, ReservationStatus
from bookbeau.models.salon import Salon
from bookbeau.models.service import Service
from bookbeau.models.user import User, UserRole

START = datetime(2026, 12, 1, 14, 0, tzinfo=UTC)


def _reservation(stylist: User, start: datetime, minutes: int, key: str, **extra) -> Reservation:
    return Reservation(
        salon_id=stylist.salon_id,
        stylist_id=stylist.id,
        customer_name="Jane",
        contact_type=ContactType.EMAIL,
        contact_value="jane@example.com",
        start_time=start,
        end_time=start + timedelta(minutes=minutes),
        idempotency_key=key,
        request_hash="x",
        **extra,
    )


def _salon(db) -> Salon:
    salon = Salon(name="Salon", timezone="America/Toronto")
    db.add(salon)
    db.flush()
    return salon


@pytest.fixture
def stylist() -> User:
    with SessionLocal() as db:
        user = User(
            salon_id=_salon(db).id,
            email="s@salon.com",
            password_hash="x",
            display_name="S",
            role=UserRole.STYLIST,
        )
        db.add(user)
        db.commit()
        return user


def test_overlapping_active_reservations_are_rejected(stylist):
    with SessionLocal() as db:
        db.add(_reservation(stylist, START, 45, "a"))
        db.commit()
        db.add(_reservation(stylist, START + timedelta(minutes=30), 45, "b"))
        with pytest.raises(IntegrityError, match="excl_reservations_no_overlap"):
            db.commit()


def test_back_to_back_and_cancelled_reservations_are_allowed(stylist):
    with SessionLocal() as db:
        db.add(_reservation(stylist, START, 45, "a", status=ReservationStatus.CANCELLED))
        db.add(_reservation(stylist, START, 45, "b"))
        db.add(_reservation(stylist, START + timedelta(minutes=45), 30, "c"))
        db.commit()


def test_idempotency_key_is_unique(stylist):
    with SessionLocal() as db:
        db.add(_reservation(stylist, START, 30, "same"))
        db.commit()
        db.add(_reservation(stylist, START + timedelta(hours=2), 30, "same"))
        with pytest.raises(IntegrityError):
            db.commit()


def test_concurrent_update_is_detected(stylist):
    with SessionLocal() as db:
        reservation = _reservation(stylist, START, 30, "a")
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


def _owner(salon: Salon, email: str) -> User:
    return User(
        salon_id=salon.id, email=email, password_hash="x", display_name="O", role=UserRole.OWNER
    )


def test_each_salon_has_at_most_one_owner():
    with SessionLocal() as db:
        first, second = _salon(db), _salon(db)
        db.add_all([_owner(first, "a@salon.com"), _owner(second, "b@salon.com")])
        db.commit()
        db.add(_owner(first, "c@salon.com"))
        with pytest.raises(IntegrityError, match="uq_users_one_owner_per_salon"):
            db.commit()


def test_service_names_are_unique_per_salon():
    with SessionLocal() as db:
        first, second = _salon(db), _salon(db)
        db.add_all(
            Service(salon_id=salon.id, name="Cut", duration_minutes=30, price=20)
            for salon in (first, second)
        )
        db.commit()
        db.add(Service(salon_id=first.id, name="Cut", duration_minutes=45, price=30))
        with pytest.raises(IntegrityError, match="uq_services_salon_id_name"):
            db.commit()


def test_migrations_downgrade_and_upgrade_cleanly():
    from alembic import command
    from alembic.config import Config

    from conftest import ALEMBIC_INI

    config = Config(str(ALEMBIC_INI))
    engine.dispose()
    command.downgrade(config, "base")
    command.upgrade(config, "head")


def test_multi_salon_migration_moves_existing_rows_into_a_default_salon():
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import text

    from conftest import ALEMBIC_INI

    config = Config(str(ALEMBIC_INI))
    engine.dispose()
    command.downgrade(config, "0002_core_schema")
    with engine.begin() as conn:
        conn.execute(text(
            "INSERT INTO users (email, password_hash, display_name, role) "
            "VALUES ('o@salon.com', 'x', 'O', 'owner')"
        ))
        conn.execute(text(
            "INSERT INTO services (name, duration_minutes, price) VALUES ('Cut', 30, 20)"
        ))
    command.upgrade(config, "head")

    with engine.connect() as conn:
        salons = conn.execute(text("SELECT id, name FROM salons")).all()
        assert [name for _, name in salons] == ["Default salon"]
        salon_id = salons[0].id
        assert conn.scalar(text("SELECT salon_id FROM users")) == salon_id
        assert conn.scalar(text("SELECT salon_id FROM services")) == salon_id
