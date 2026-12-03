import os
import re
import uuid
from datetime import datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

# Settings are read at import time, so point the app at the test database first.
TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql+psycopg://bookbeau:bookbeau@localhost:5432/bookbeau_test",
)
os.environ["DATABASE_URL"] = TEST_DATABASE_URL
TEST_JWT_SECRET = "test-secret-at-least-32-bytes-long!"
os.environ["JWT_SECRET"] = TEST_JWT_SECRET
# Never reach the real Twilio or Stripe from tests.
os.environ["SMS_BACKEND"] = "console"
os.environ["PAYMENTS_BACKEND"] = "console"
TEST_WEBHOOK_SECRET = "whsec_test_secret"
os.environ["STRIPE_WEBHOOK_SECRET"] = TEST_WEBHOOK_SECRET

import pytest  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine, select, text  # noqa: E402
from sqlalchemy.engine import make_url  # noqa: E402

from bookbeau.db.base import Base  # noqa: E402
from bookbeau.db.session import SessionLocal, engine  # noqa: E402
from bookbeau.models.outbox import OutboxMessage  # noqa: E402
from main import app  # noqa: E402

ALEMBIC_INI = Path(__file__).resolve().parents[1] / "alembic.ini"


def _create_database_if_missing(url_string: str) -> None:
    url = make_url(url_string)
    if not url.database or not url.database.endswith("_test"):
        # Every test empties all tables; never point this at real data.
        raise RuntimeError("TEST_DATABASE_URL must name a database ending in '_test'")
    admin = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        exists = conn.scalar(
            text("SELECT 1 FROM pg_database WHERE datname = :name"), {"name": url.database}
        )
        if not exists:
            conn.execute(text(f'CREATE DATABASE "{url.database}"'))
    admin.dispose()


@pytest.fixture(scope="session", autouse=True)
def database():
    _create_database_if_missing(TEST_DATABASE_URL)
    command.upgrade(Config(str(ALEMBIC_INI)), "head")
    yield
    engine.dispose()


@pytest.fixture(autouse=True)
def clean_tables():
    yield
    tables = ", ".join(t.name for t in Base.metadata.sorted_tables)
    with engine.begin() as conn:
        conn.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))


@pytest.fixture
def client() -> TestClient:
    return TestClient(app, raise_server_exceptions=False)


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def make_salon(client: TestClient):
    """Factory: make_salon("glow") registers a salon and returns its owner as a dict
    with 'id', 'salonId' and 'headers'. The owner's email is owner@<name>.com."""

    def _make(name: str) -> dict:
        resp = client.post(
            "/salons",
            json={
                "name": name,
                "timezone": "America/Toronto",
                "owner": {
                    "email": f"owner@{name}.com",
                    "password": "owner-password",
                    "displayName": f"{name} owner",
                },
            },
        )
        assert resp.status_code == 201, resp.text
        body = resp.json()
        return {
            "id": body["user"]["id"],
            "salonId": body["salon"]["id"],
            "headers": bearer(body["accessToken"]),
        }

    return _make


@pytest.fixture
def owner(make_salon) -> dict:
    """The owner of the main test salon (owner@salon.com)."""
    return make_salon("salon")


@pytest.fixture
def make_stylist(client: TestClient, owner: dict):
    """Factory: make_stylist("sam") creates a stylist in the owner's salon and returns
    'id', 'salonId' and 'headers'. Pass owner= to add the stylist to another salon."""

    def _make(name: str, owner: dict = owner) -> dict:
        resp = client.post(
            "/users/signup",
            json={"email": f"{name}@salon.com", "password": "stylist-password", "displayName": name},
            headers=owner["headers"],
        )
        assert resp.status_code == 201, resp.text
        body = resp.json()
        return {
            "id": body["user"]["id"],
            "salonId": body["user"]["salonId"],
            "headers": bearer(body["accessToken"]),
        }

    return _make


@pytest.fixture
def stylist(make_stylist) -> dict:
    return make_stylist("sam")


# --- Reservations -------------------------------------------------------------

TORONTO = ZoneInfo("America/Toronto")
PHONE = "+15145550123"
MONDAY_9_TO_5 = [{"weekday": 0, "startTime": "09:00", "endTime": "17:00"}]


def monday_at(hour: int, minute: int = 0, plus_days: int = 0) -> str:
    """A Monday at least two days away (so reminders, sent a day before, are still
    ahead), plus_days later, at a salon-local time, as ISO 8601."""
    today = datetime.now(TORONTO).date()
    days = (7 - today.weekday()) % 7
    day = today + timedelta(days=(days if days >= 2 else days + 7) + plus_days)
    return datetime.combine(day, time(hour, minute), TORONTO).isoformat()


@pytest.fixture
def setup(client, owner, stylist) -> dict:
    """The stylist works Mondays 9-17 and offers a 45-minute, $40 haircut."""
    service = client.post(
        "/services",
        json={"name": "Haircut", "durationMinutes": 45, "price": "40"},
        headers=owner["headers"],
    ).json()
    url = f"/stylists/{stylist['id']}"
    client.put(f"{url}/services", json={"serviceIds": [service["id"]]}, headers=stylist["headers"])
    client.put(f"{url}/working-hours", json=MONDAY_9_TO_5, headers=stylist["headers"])
    return {"owner": owner, "stylist": stylist, "service": service}


def booking(setup: dict, start: str | None = None, **overrides) -> dict:
    return {
        "serviceId": setup["service"]["id"],
        "stylistId": setup["stylist"]["id"],
        "customerName": "Jane Doe",
        "contact": {"type": "phone", "value": PHONE},
        "startTime": start or monday_at(10),
        **overrides,
    }


def book(client, body: dict, key: str | None = None):
    return client.post("/reservations", json=body, headers={"Idempotency-Key": key or str(uuid.uuid4())})


def code_sms(reservation_id: int) -> OutboxMessage:
    """The outbox row of the reservation's verification-code SMS."""
    with SessionLocal() as db:
        return db.scalar(
            select(OutboxMessage).where(
                OutboxMessage.reservation_id == reservation_id,
                OutboxMessage.payload["purpose"].astext == "code",
            )
        )


def sms_code(reservation_id: int) -> str:
    message = code_sms(reservation_id)
    return re.search(r"code is (\d{6})", message.payload["body"]).group(1)


def if_match(version: int, headers: dict) -> dict:
    return {**headers, "If-Match": str(version)}
