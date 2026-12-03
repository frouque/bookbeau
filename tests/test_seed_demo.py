import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from bookbeau.db.session import SessionLocal
from bookbeau.models.feedback import Feedback
from bookbeau.models.media import Media
from bookbeau.models.reservation import Reservation
from bookbeau.models.salon import Salon
from bookbeau.models.service import Service, stylist_services
from bookbeau.models.user import User, UserRole
from bookbeau.models.working_hours import WorkingHours
from bookbeau.demos.seed_demo import seed_demo_data

def _counts(db: Session) -> tuple[int, ...]:
    models = (Salon, User, Service, WorkingHours, Feedback, Media, Reservation)
    return tuple(
        db.scalar(select(func.count()).select_from(model))
        for model in models
    ) + (db.scalar(select(func.count()).select_from(stylist_services)),)

def test_seed_demo_data_is_repeatable():
    with SessionLocal.begin() as db:
        seed_demo_data(db)
        first_counts = _counts(db)

    with SessionLocal.begin() as db:
        seed_demo_data(db)
        assert _counts(db) == first_counts

    assert first_counts == (1, 3, 5, 15, 5, 4, 4, 8)

def test_seed_demo_data_gets_its_own_salon(client, owner):
    with SessionLocal.begin() as db:
        seed_demo_data(db)

    # The existing salon is untouched; the demo salon is separate.
    assert [u["id"] for u in client.get(f"/salons/{owner['salonId']}/users").json()] == [owner["id"]]
    resp = client.post(
        "/users/login", json={"email": "owner@demo.bookbeau.example.com", "password": "DemoPass123!"}
    )
    demo_salon_id = resp.json()["user"]["salonId"]
    assert demo_salon_id != owner["salonId"]
    assert len(client.get(f"/salons/{demo_salon_id}/services").json()) == 5


def test_seed_demo_data_refuses_a_conflicting_account():
    with SessionLocal.begin() as db:
        other = Salon(name="Other", timezone="America/Toronto")
        db.add(other)
        db.flush()
        # A demo email already used by a stylist of another salon.
        db.add(
            User(
                salon_id=other.id,
                email="ava@demo.bookbeau.example.com",
                password_hash="x",
                display_name="Ava Morgan",
                role=UserRole.STYLIST,
            )
        )

    with SessionLocal.begin() as db:
        with pytest.raises(RuntimeError, match="does not match the demo seed"):
            seed_demo_data(db)
