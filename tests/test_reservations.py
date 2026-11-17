from datetime import UTC, datetime, time, timedelta


def _start_time() -> datetime:
    now = datetime.now(UTC)
    days_until_monday = (-now.weekday()) % 7
    day = now.date() + timedelta(days=days_until_monday)
    start = datetime.combine(day, time(11), tzinfo=UTC)
    return start if start > now else start + timedelta(days=7)


def _prepare_booking(client, owner, stylist):
    service_response = client.post(
        "/services",
        json={"name": "Reservation test", "durationMinutes": 45, "price": "35.00"},
        headers=owner["headers"],
    )
    assert service_response.status_code == 201
    service = service_response.json()

    assigned = client.put(
        f"/stylists/{stylist['id']}/services",
        json={"serviceIds": [service["id"]]},
        headers=stylist["headers"],
    )
    assert assigned.status_code == 200

    start = _start_time()
    hours = client.put(
        f"/stylists/{stylist['id']}/working-hours",
        json=[{"weekday": start.weekday(), "startTime": "09:00", "endTime": "17:00"}],
        headers=stylist["headers"],
    )
    assert hours.status_code == 200
    return {
        "stylistId": stylist["id"],
        "serviceId": service["id"],
        "customerName": "Jane Customer",
        "phone": "+14155552671",
        "startTime": start.isoformat(),
    }


def _request_reservation(client, data, key="reservation-1"):
    return client.post(
        "/reservations",
        json=data,
        headers={"Idempotency-Key": key},
    )


def test_list_reservations_includes_status_and_filters_by_stylist(
    client, owner, stylist, make_stylist, monkeypatch
):
    sent = []
    monkeypatch.setattr(
        "bookbeau.services.reservations.send_verification_code",
        lambda phone, code: sent.append((phone, code)),
    )
    data = _prepare_booking(client, owner, stylist)
    first_response = _request_reservation(client, data, "first-reservation")
    assert first_response.status_code == 201, first_response.text
    first = first_response.json()
    verified = client.post(
        f"/reservations/{first['id']}/verify", json={"code": sent[0][1]}
    )
    assert verified.status_code == 200

    second_stylist = make_stylist("alex")
    services = client.put(
        f"/stylists/{second_stylist['id']}/services",
        json={"serviceIds": [data["serviceId"]]},
        headers=second_stylist["headers"],
    )
    assert services.status_code == 200, services.text
    start = datetime.fromisoformat(data["startTime"])
    hours = client.put(
        f"/stylists/{second_stylist['id']}/working-hours",
        json=[{"weekday": start.weekday(), "startTime": "09:00", "endTime": "17:00"}],
        headers=second_stylist["headers"],
    )
    assert hours.status_code == 200, hours.text
    second_data = {**data, "stylistId": second_stylist["id"]}
    second_response = _request_reservation(client, second_data, "second-reservation")
    assert second_response.status_code == 201, second_response.text
    second = second_response.json()

    all_reservations = client.get("/reservations")
    stylist_reservations = client.get(f"/reservations/{second_stylist['id']}")

    assert all_reservations.status_code == 200
    all_results = all_reservations.json()
    assert [
        (reservation["id"], reservation["status"])
        for reservation in all_results
    ] == [(first["id"], "confirmed"), (second["id"], "pending_verification")]
    assert all_results[0]["stylistId"] == stylist["id"]
    assert all_results[0]["serviceId"] == data["serviceId"]
    assert all_results[0]["startTime"] == data["startTime"]
    assert all_results[0]["endTime"]
    assert all_results[0]["createdAt"]
    assert stylist_reservations.status_code == 200
    assert [
        (reservation["id"], reservation["status"])
        for reservation in stylist_reservations.json()
    ] == [(second["id"], "pending_verification")]
    stylist_result = client.get(f"/reservations/{stylist['id']}").json()
    assert len(stylist_result) == 1
    reservation = stylist_result[0]
    assert reservation["id"] == first["id"]
    assert reservation["stylistId"] == stylist["id"]
    assert reservation["serviceId"] == data["serviceId"]
    assert reservation["status"] == "confirmed"
    assert reservation["startTime"] == data["startTime"]
    assert reservation["endTime"]
    assert reservation["createdAt"]
    assert reservation["expiresAt"] is None


def test_list_reservations_for_unknown_stylist_returns_404(client):
    response = client.get("/reservations/999")

    assert response.status_code == 404


def test_confirmed_reservation_becomes_completed_after_end_time(
    client, owner, stylist, monkeypatch
):
    sent = []
    monkeypatch.setattr(
        "bookbeau.services.reservations.send_verification_code",
        lambda phone, code: sent.append((phone, code)),
    )
    data = _prepare_booking(client, owner, stylist)
    response = _request_reservation(client, data)
    assert response.status_code == 201, response.text
    reservation = response.json()
    verified = client.post(
        f"/reservations/{reservation['id']}/verify", json={"code": sent[0][1]}
    )
    assert verified.status_code == 200

    original_datetime = datetime

    class FutureDateTime(original_datetime):
        @classmethod
        def now(cls, tz=None):
            return original_datetime.now(tz) + timedelta(days=30)

    monkeypatch.setattr("bookbeau.services.reservations.datetime", FutureDateTime)

    stylist_list = client.get(f"/reservations/{stylist['id']}")
    listed = client.get("/reservations")

    assert stylist_list.status_code == 200
    assert stylist_list.json()[0]["status"] == "completed"
    assert listed.status_code == 200
    assert listed.json()[0]["status"] == "completed"


def test_request_and_verify_reservation(client, owner, stylist, monkeypatch):
    sent = []
    monkeypatch.setattr(
        "bookbeau.services.reservations.send_verification_code",
        lambda phone, code: sent.append((phone, code)),
    )
    data = _prepare_booking(client, owner, stylist)

    response = _request_reservation(client, data)

    assert response.status_code == 201, response.text
    pending = response.json()
    assert pending["stylistId"] == data["stylistId"]
    assert pending["serviceId"] == data["serviceId"]
    assert pending["status"] == "pending_verification"
    assert pending["startTime"] == data["startTime"]
    assert pending["endTime"]
    assert pending["createdAt"]
    assert pending["expiresAt"] is not None
    assert sent[0][0] == data["phone"]
    assert len(sent[0][1]) == 6

    response = client.post(
        f"/reservations/{pending['id']}/verify",
        json={"code": sent[0][1]},
    )

    assert response.status_code == 200, response.text
    assert response.json()["status"] == "confirmed"
    assert response.json()["expiresAt"] is None


def test_reservation_idempotency_and_overlap_conflict(client, owner, stylist, monkeypatch):
    sent = []
    monkeypatch.setattr(
        "bookbeau.services.reservations.send_verification_code",
        lambda phone, code: sent.append((phone, code)),
    )
    data = _prepare_booking(client, owner, stylist)

    first = _request_reservation(client, data, "same-key")
    retry = _request_reservation(client, data, "same-key")
    conflict = _request_reservation(client, data, "another-key")
    reused_key = _request_reservation(
        client, {**data, "customerName": "Different customer"}, "same-key"
    )

    assert first.status_code == retry.status_code == 201
    assert first.json()["id"] == retry.json()["id"]
    assert len(sent) == 1
    assert conflict.status_code == 409
    assert conflict.json()["error"] == "reservation_unavailable"
    assert reused_key.status_code == 409
    assert reused_key.json()["error"] == "idempotency_key_reused"


def test_verification_attempt_limit_expires_reservation(client, owner, stylist, monkeypatch):
    sent = []
    monkeypatch.setattr(
        "bookbeau.services.reservations.send_verification_code",
        lambda phone, code: sent.append((phone, code)),
    )
    data = _prepare_booking(client, owner, stylist)
    pending = _request_reservation(client, data).json()
    wrong_code = f"{(int(sent[0][1]) + 1) % 1_000_000:06}"

    responses = [
        client.post(f"/reservations/{pending['id']}/verify", json={"code": wrong_code})
        for _ in range(5)
    ]

    assert [response.status_code for response in responses] == [400, 400, 400, 400, 429]
    assert responses[-1].json()["error"] == "verification_attempts_exceeded"


def test_reservation_rejects_missing_timezone_and_unoffered_service(
    client, owner, stylist, monkeypatch
):
    monkeypatch.setattr("bookbeau.services.reservations.send_verification_code", lambda *_: None)
    data = _prepare_booking(client, owner, stylist)

    no_timezone = _request_reservation(
        client, {**data, "startTime": datetime.fromisoformat(data["startTime"]).replace(tzinfo=None).isoformat()}
    )
    unoffered_service = _request_reservation(
        client, {**data, "serviceId": data["serviceId"] + 1}, "unoffered-service"
    )

    assert no_timezone.status_code == 400
    assert unoffered_service.status_code == 400
    assert unoffered_service.json()["error"] == "invalid_request"


def test_sms_failure_logs_only_sanitized_provider_details(
    client, owner, stylist, monkeypatch, caplog
):
    from twilio.base.exceptions import TwilioException

    def fail_sms(*_):
        raise TwilioException("sensitive provider message", code=20003, status=401)

    monkeypatch.setattr("bookbeau.services.reservations.send_verification_code", fail_sms)
    data = _prepare_booking(client, owner, stylist)

    response = _request_reservation(client, data)

    assert response.status_code == 503
    assert "provider_code=20003" in caplog.text
    assert "provider_status=401" in caplog.text
    assert "sensitive provider message" not in caplog.text
    assert data["phone"] not in caplog.text
