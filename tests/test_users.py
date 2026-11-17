from datetime import UTC, datetime, timedelta
from unittest.mock import Mock

import jwt
import pytest
from sqlalchemy.exc import IntegrityError

from bookbeau.core.errors import APIError
from bookbeau.schemas.user import UserCreate
from bookbeau.services.users import signup
from conftest import TEST_JWT_SECRET, bearer

SIGNUP = {"email": "new@salon.com", "password": "a-password", "displayName": "New"}


def test_first_signup_becomes_owner(client):
    resp = client.post("/users/signup", json=SIGNUP)
    assert resp.status_code == 201
    body = resp.json()
    assert body["user"]["role"] == "owner"
    assert body["tokenType"] == "bearer"
    assert body["accessToken"]
    assert "password" not in str(body).lower()


def test_signup_after_owner_requires_token(client, owner):
    resp = client.post("/users/signup", json=SIGNUP)
    assert resp.status_code == 401
    assert resp.json()["error"] == "not_authenticated"


def test_owner_creates_stylist(client, owner):
    resp = client.post("/users/signup", json=SIGNUP, headers=owner["headers"])
    assert resp.status_code == 201
    assert resp.json()["user"]["role"] == "stylist"


def test_stylist_cannot_create_accounts(client, stylist):
    resp = client.post("/users/signup", json=SIGNUP, headers=stylist["headers"])
    assert resp.status_code == 403


def test_duplicate_email_is_rejected_case_insensitively(client, owner):
    resp = client.post(
        "/users/signup",
        json={**SIGNUP, "email": "OWNER@salon.com"},
        headers=owner["headers"],
    )
    assert resp.status_code == 409
    assert resp.json()["error"] == "email_taken"


def test_first_signup_losing_owner_creation_race_is_rejected():
    db = Mock()
    db.scalar.return_value = None
    db.commit.side_effect = IntegrityError(
        "INSERT INTO users", {}, Exception("uq_users_single_owner")
    )
    data = UserCreate(**SIGNUP)

    with pytest.raises(APIError) as exc_info:
        signup(db, data, caller=None)

    assert exc_info.value.status_code == 409
    assert exc_info.value.error == "owner_exists"
    db.rollback.assert_called_once()


def test_signup_validates_input(client):
    resp = client.post("/users/signup", json={**SIGNUP, "password": "short"})
    assert resp.status_code == 400
    assert resp.json()["error"] == "invalid_request"


def test_login(client, owner):
    resp = client.post("/users/login", json={"email": "owner@salon.com", "password": "owner-password"})
    assert resp.status_code == 200
    token = resp.json()["accessToken"]
    # The token works on a protected route.
    resp = client.post(
        "/services",
        json={"name": "Cut", "durationMinutes": 30, "price": "20.00"},
        headers=bearer(token),
    )
    assert resp.status_code == 201


def test_login_wrong_password_or_unknown_email(client, owner):
    for creds in (
        {"email": "owner@salon.com", "password": "wrong-password"},
        {"email": "nobody@salon.com", "password": "owner-password"},
    ):
        resp = client.post("/users/login", json=creds)
        assert resp.status_code == 401
        assert resp.json()["error"] == "invalid_credentials"


def _service_post(client, headers):
    return client.post(
        "/services", json={"name": "Cut", "durationMinutes": 30, "price": "20"}, headers=headers
    )


def test_tampered_token_is_rejected(client, owner):
    token = owner["headers"]["Authorization"].removeprefix("Bearer ")
    header, payload, signature = token.split(".")
    tampered = f"{header}.{payload}.{signature[:-2]}xx"
    resp = _service_post(client, bearer(tampered))
    assert resp.status_code == 401
    assert resp.json()["error"] == "invalid_token"


def test_token_signed_with_other_secret_is_rejected(client, owner):
    forged = jwt.encode(
        {"sub": str(owner["id"]), "exp": datetime.now(UTC) + timedelta(hours=1)},
        "not-the-real-secret-but-long-enough!",
        algorithm="HS256",
    )
    assert _service_post(client, bearer(forged)).status_code == 401


def test_expired_token_is_rejected(client, owner):
    expired = jwt.encode(
        {"sub": str(owner["id"]), "exp": datetime.now(UTC) - timedelta(seconds=1)},
        TEST_JWT_SECRET,
        algorithm="HS256",
    )
    assert _service_post(client, bearer(expired)).status_code == 401


def test_list_and_get_users_are_public_and_hide_email(client, owner, stylist):
    resp = client.get("/users")
    assert resp.status_code == 200
    users = resp.json()
    assert [u["role"] for u in users] == ["owner", "stylist"]
    assert all("email" not in u for u in users)

    resp = client.get(f"/users/{stylist['id']}")
    assert resp.status_code == 200
    assert resp.json()["displayName"] == "sam"

    assert client.get("/users/999").status_code == 404
