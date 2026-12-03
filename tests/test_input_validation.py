import uuid

from main import app


def test_request_models_reject_unknown_fields(client, owner):
    response = client.post(
        "/services",
        json={
            "name": "Cut",
            "durationMinutes": 30,
            "price": "20",
            "unexpected": {"script": "<malicious>"},
        },
        headers=owner["headers"],
    )
    assert response.status_code == 400
    assert response.json()["error"] == "invalid_request"


def test_missing_and_malformed_json_return_safe_400(client):
    missing = client.post("/users/login", json={})
    assert missing.status_code == 400
    assert missing.json()["error"] == "invalid_request"
    assert "details" in missing.json()

    malformed = client.post(
        "/users/login",
        content=b'{"email":',
        headers={"Content-Type": "application/json"},
    )
    assert malformed.status_code == 400
    assert malformed.json()["error"] == "invalid_request"


def test_request_body_size_limit_returns_413_with_correlation_id(client):
    correlation_id = f"size-test-{uuid.uuid4()}"
    response = client.post(
        "/users/login",
        content=b"x" * (1_048_576 + 1),
        headers={"Content-Type": "application/json", "X-Correlation-ID": correlation_id},
    )
    assert response.status_code == 413
    assert response.headers["X-Correlation-ID"] == correlation_id
    assert response.json()["error"] == "request_too_large"


def test_readiness_reports_database_availability(client):
    response = client.get("/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ready", "database": "available"}


def test_unexpected_exception_returns_generic_500(client):
    routes_before = list(app.router.routes)

    @app.get("/test-input-validation-crash")
    def crash() -> None:
        raise RuntimeError("secret database password and stack details")

    try:
        response = client.get("/test-input-validation-crash")
        assert response.status_code == 500
        body = response.json()
        assert body["error"] == "internal_server_error"
        assert body["message"] == "An unexpected error occurred."
        assert "secret" not in str(body)
    finally:
        app.router.routes[:] = routes_before
