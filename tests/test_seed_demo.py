import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from bookbeau.db.session import SessionLocal
from bookbeau.models.feedback import Feedback
from bookbeau.models.media import Media
from bookbeau.models.reservation import Reservation
from bookbeau.models.service import Service, stylist_services
from bookbeau.models.user import User
from bookbeau.models.working_hours import WorkingHours
from bookbeau.seed_demo import seed_demo_data

def _counts(db: Session) -> tuple[int, ...]:
    models = (User, Service, WorkingHours, Feedback, Media, Reservation)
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

    assert first_counts == (3, 5, 15, 5, 4, 4, 8)

def test_seed_demo_data_refuses_to_mix_with_existing_accounts(client):
    response = client.post(
        "/users/signup",
        json={
            "email": "existing@salon.com",
            "password": "existing-password",
            "displayName": "Existing Owner",
        },
    )
    assert response.status_code == 201

    with SessionLocal.begin() as db:
        with pytest.raises(RuntimeError, match="empty database"):
            seed_demo_data(db)
