import os
from pathlib import Path

# Settings are read at import time, so point the app at the test database first.
TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql+psycopg://bookbeau:bookbeau@localhost:5432/bookbeau_test",
)
os.environ["DATABASE_URL"] = TEST_DATABASE_URL
TEST_JWT_SECRET = "test-secret-at-least-32-bytes-long!"
os.environ["JWT_SECRET"] = TEST_JWT_SECRET

import pytest  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine, text  # noqa: E402
from sqlalchemy.engine import make_url  # noqa: E402

from bookbeau.db.base import Base  # noqa: E402
from bookbeau.db.session import engine  # noqa: E402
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
    return TestClient(app)


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def owner(client: TestClient) -> dict:
    """The salon owner (first account). Has 'id' and 'headers'."""
    resp = client.post(
        "/users/signup",
        json={"email": "owner@salon.com", "password": "owner-password", "displayName": "Olivia"},
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    return {"id": body["user"]["id"], "headers": bearer(body["accessToken"])}


@pytest.fixture
def make_stylist(client: TestClient, owner: dict):
    """Factory: make_stylist("sam") creates a stylist account and returns 'id' and 'headers'."""

    def _make(name: str) -> dict:
        resp = client.post(
            "/users/signup",
            json={"email": f"{name}@salon.com", "password": "stylist-password", "displayName": name},
            headers=owner["headers"],
        )
        assert resp.status_code == 201, resp.text
        body = resp.json()
        return {"id": body["user"]["id"], "headers": bearer(body["accessToken"])}

    return _make


@pytest.fixture
def stylist(make_stylist) -> dict:
    return make_stylist("sam")
