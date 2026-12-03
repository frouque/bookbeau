from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Barrier

from fastapi.testclient import TestClient
from psycopg.errors import DeadlockDetected
from sqlalchemy import select, update
from sqlalchemy.exc import OperationalError

from bookbeau.db.session import SessionLocal
from bookbeau.models.outbox import OutboxMessage
from bookbeau.models.reservation import Reservation
from bookbeau.services import reservations as reservation_service
from conftest import MONDAY_9_TO_5, PHONE, book, booking, if_match, monday_at, sms_code
from main import app

# --- Booking -----------------------------------------------------------------


def test_booking_holds_the_slot_and_queues_the_sms(client, setup):
    resp = book(client, booking(setup))
    assert resp.status_code == 201, resp.text
    r = resp.json()
    assert r["status"] == "pending_verification"
    assert r["salonId"] == setup["owner"]["salonId"]
    assert r["contact"] == {"type": "phone", "value": PHONE}
    start = datetime.fromisoformat(monday_at(10))
    assert datetime.fromisoformat(r["startTime"]) == start
    assert datetime.fromisoformat(r["endTime"]) == start + timedelta(minutes=45)
    expires = datetime.fromisoformat(r["expiresAt"])
    assert timedelta(minutes=14) < expires - datetime.now(UTC) <= timedelta(minutes=15)

    with SessionLocal() as db:
        message = db.scalar(select(OutboxMessage).where(OutboxMessage.reservation_id == r["id"]))
    assert message.payload["to"] == PHONE
    assert message.status == "pending"
    body = message.payload["body"]
    assert body.startswith("salon: your code is ")
    assert "Haircut with sam on Mon" in body and "at 10:00" in body


def test_overlapping_booking_is_rejected(client, setup):
    assert book(client, booking(setup, monday_at(10))).status_code == 201
    resp = book(client, booking(setup, monday_at(10, 30)))
    assert resp.status_code == 409
    assert resp.json()["error"] == "slot_unavailable"
    # Back to back is fine.
    assert book(client, booking(setup, monday_at(10, 45))).status_code == 201


def test_invalid_bookings(client, setup, make_stylist):
    other = make_stylist("alex")  # offers nothing
    cases = [
        (booking(setup, contact={"type": "phone", "value": "514-555-0123"}), "invalid_request"),
        (booking(setup, contact={"type": "email", "value": "jane@example.com"}), "invalid_request"),
        (booking(setup, start=monday_at(10)[:19]), "invalid_request"),  # no UTC offset
        (booking(setup, customerName=""), "invalid_request"),
        (booking(setup, stylistId=999), "invalid_request"),
        (booking(setup, stylistId=other["id"]), "invalid_request"),
        (booking(setup, serviceId=999), "invalid_request"),
        (booking(setup, start="2020-01-06T10:00:00-05:00"), "invalid_request"),
        (booking(setup, start=monday_at(8)), "outside_working_hours"),
        (booking(setup, start=monday_at(16, 30)), "outside_working_hours"),  # ends 17:15
        (booking(setup, start=monday_at(10, plus_days=1)), "outside_working_hours"),  # Tuesday
    ]
    for body, error in cases:
        resp = book(client, body)
        assert resp.status_code == 400, body
        assert resp.json()["error"] == error, body


def test_idempotency_key_is_required(client, setup):
    resp = client.post("/reservations", json=booking(setup))
    assert resp.status_code == 400
    assert "Idempotency-Key" in resp.json()["message"]


def test_retry_with_same_key_returns_the_original(client, setup):
    first = book(client, booking(setup), key="retry-key")
    again = book(client, booking(setup), key="retry-key")
    assert first.status_code == again.status_code == 201
    assert again.json()["id"] == first.json()["id"]
    with SessionLocal() as db:
        assert len(db.scalars(select(Reservation)).all()) == 1
        assert len(db.scalars(select(OutboxMessage)).all()) == 1


def test_same_key_with_different_body_is_rejected(client, setup):
    book(client, booking(setup), key="k")
    resp = book(client, booking(setup, monday_at(14)), key="k")
    assert resp.status_code == 409
    assert resp.json()["error"] == "idempotency_key_reused"


def _concurrently(n: int, request):
    barrier = Barrier(n)

    def run(i):
        with TestClient(app) as c:
            barrier.wait()
            return request(c, i)

    with ThreadPoolExecutor(n) as pool:
        return list(pool.map(run, range(n)))


def test_concurrent_bookings_for_one_slot_only_one_wins(setup):
    responses = _concurrently(6, lambda c, i: book(c, booking(setup)))
    codes = sorted(r.status_code for r in responses)
    assert codes == [201] + [409] * 5, [r.text for r in responses]


def test_concurrent_retries_with_one_key_book_once(setup):
    responses = _concurrently(6, lambda c, i: book(c, booking(setup), key="double-tap"))
    assert {r.status_code for r in responses} == {201}
    assert len({r.json()["id"] for r in responses}) == 1


def test_standalone_race_demo_shows_before_and_after():
    from bookbeau.demos.concurrency_demo import run_demo

    results = run_demo()
    assert results["without_protection"].count(201) == 6
    assert results["with_protection"].count(201) == 1
    assert results["with_protection"].count(409) == 5


# --- Confirmation ------------------------------------------------------------


def test_confirm_with_code(client, setup):
    r = book(client, booking(setup)).json()
    resp = client.post(f"/reservations/{r['id']}/confirm", json={"code": sms_code(r["id"])})
    assert resp.status_code == 200
    assert resp.json()["status"] == "confirmed"
    assert resp.json()["expiresAt"] is None

    # A code can't be used twice.
    resp = client.post(f"/reservations/{r['id']}/confirm", json={"code": "000000"})
    assert resp.status_code == 409
    assert resp.json()["error"] == "not_pending"


def test_wrong_codes_release_the_slot(client, setup):
    r = book(client, booking(setup)).json()
    wrong = "000000" if sms_code(r["id"]) != "000000" else "111111"
    for attempts_left in (4, 3, 2, 1):
        resp = client.post(f"/reservations/{r['id']}/confirm", json={"code": wrong})
        assert resp.status_code == 400
        assert resp.json()["error"] == "invalid_code"
        assert f"{attempts_left} attempts left" in resp.json()["message"]
    resp = client.post(f"/reservations/{r['id']}/confirm", json={"code": wrong})
    assert "slot was released" in resp.json()["message"]

    # Even the right code is now refused, and someone else can book the slot.
    resp = client.post(f"/reservations/{r['id']}/confirm", json={"code": sms_code(r["id"])})
    assert resp.json()["error"] == "not_pending"
    assert book(client, booking(setup)).status_code == 201


def _expire(reservation_id: int) -> None:
    with SessionLocal() as db:
        db.execute(
            update(Reservation)
            .where(Reservation.id == reservation_id)
            .values(expires_at=datetime.now(UTC) - timedelta(seconds=1))
        )
        db.commit()


def test_expired_hold_cannot_be_confirmed_and_frees_the_slot(client, setup):
    r = book(client, booking(setup)).json()
    _expire(r["id"])
    resp = client.post(f"/reservations/{r['id']}/confirm", json={"code": sms_code(r["id"])})
    assert resp.status_code == 409
    assert resp.json()["error"] == "reservation_expired"
    assert book(client, booking(setup)).status_code == 201


def test_stale_hold_does_not_block_a_new_booking(client, setup):
    r = book(client, booking(setup)).json()
    _expire(r["id"])
    assert book(client, booking(setup)).status_code == 201


def test_confirm_validation(client, setup):
    r = book(client, booking(setup)).json()
    assert client.post(f"/reservations/{r['id']}/confirm", json={"code": "12ab56"}).status_code == 400
    assert client.post("/reservations/999/confirm", json={"code": "123456"}).status_code == 404


# --- Viewing -----------------------------------------------------------------


def test_public_busy_slots_hide_the_client(client, setup):
    held = book(client, booking(setup, monday_at(10))).json()
    stale = book(client, booking(setup, monday_at(12))).json()
    _expire(stale["id"])
    slots = client.get(f"/stylists/{setup['stylist']['id']}/reservations").json()
    assert [s["id"] for s in slots] == [held["id"]]
    assert set(slots[0]) == {"id", "stylistId", "serviceId", "startTime", "endTime", "status"}
    assert client.get("/stylists/999/reservations").status_code == 404


def test_staff_lists(client, setup, make_stylist, make_salon):
    owner, stylist = setup["owner"], setup["stylist"]
    r = book(client, booking(setup)).json()
    url = f"/salons/{owner['salonId']}/reservations"

    assert [x["id"] for x in client.get(url, headers=owner["headers"]).json()] == [r["id"]]
    assert [x["id"] for x in client.get(url, headers=stylist["headers"]).json()] == [r["id"]]
    assert client.get(url, headers=make_stylist("alex")["headers"]).json() == []

    resp = client.get(url, params={"status": "pending_verification"}, headers=owner["headers"])
    assert len(resp.json()) == 1
    assert client.get(url, params={"status": "confirmed"}, headers=owner["headers"]).json() == []
    assert client.get(url, params={"status": "bogus"}, headers=owner["headers"]).status_code == 400

    assert client.get(url).status_code == 401
    assert client.get(url, headers=make_salon("other")["headers"]).status_code == 403


def test_get_one(client, setup, make_stylist, make_salon):
    r = book(client, booking(setup)).json()
    url = f"/reservations/{r['id']}"
    assert client.get(url, headers=setup["owner"]["headers"]).json() == r
    assert client.get(url, headers=setup["stylist"]["headers"]).status_code == 200
    assert client.get(url, headers=make_stylist("alex")["headers"]).status_code == 403
    assert client.get(url, headers=make_salon("other")["headers"]).status_code == 404
    assert client.get(url).status_code == 401


# --- Rescheduling and cancelling ---------------------------------------------


def test_reschedule(client, setup):
    r = book(client, booking(setup)).json()
    headers = if_match(r["version"], setup["stylist"]["headers"])
    body = {"stylistId": r["stylistId"], "serviceId": r["serviceId"], "startTime": monday_at(14)}
    resp = client.put(f"/reservations/{r['id']}", json=body, headers=headers)
    assert resp.status_code == 200, resp.text
    moved = resp.json()
    assert datetime.fromisoformat(moved["startTime"]) == datetime.fromisoformat(monday_at(14))
    assert moved["version"] == r["version"] + 1
    # The old slot is free again.
    assert book(client, booking(setup, monday_at(10))).status_code == 201


def test_reschedule_rules(client, setup, make_stylist):
    first = book(client, booking(setup, monday_at(10))).json()
    book(client, booking(setup, monday_at(14)))
    url = f"/reservations/{first['id']}"
    body = {"stylistId": first["stylistId"], "serviceId": first["serviceId"], "startTime": monday_at(14)}
    headers = setup["stylist"]["headers"]

    assert client.put(url, json=body, headers=headers).status_code == 428
    assert client.put(url, json=body, headers=if_match(99, headers)).status_code == 412
    resp = client.put(url, json=body, headers=if_match(first["version"], headers))
    assert resp.status_code == 409
    assert resp.json()["error"] == "slot_unavailable"
    resp = client.put(url, json={**body, "startTime": monday_at(7)}, headers=if_match(first["version"], headers))
    assert resp.json()["error"] == "outside_working_hours"

    # A stylist can't hand the booking to a colleague, and colleagues can't touch it.
    alex = make_stylist("alex")
    client.put(f"/stylists/{alex['id']}/services", json={"serviceIds": [first["serviceId"]]}, headers=alex["headers"])
    client.put(f"/stylists/{alex['id']}/working-hours", json=MONDAY_9_TO_5, headers=alex["headers"])
    to_alex = {**body, "stylistId": alex["id"], "startTime": monday_at(10)}
    assert client.put(url, json=to_alex, headers=if_match(first["version"], headers)).status_code == 403
    assert client.put(url, json=body, headers=if_match(first["version"], alex["headers"])).status_code == 403
    # The owner can reassign it.
    resp = client.put(url, json=to_alex, headers=if_match(first["version"], setup["owner"]["headers"]))
    assert resp.status_code == 200
    assert resp.json()["stylistId"] == alex["id"]


def test_cancel(client, setup):
    r = book(client, booking(setup)).json()
    url = f"/reservations/{r['id']}"
    owner = setup["owner"]["headers"]
    assert client.delete(url, headers=owner).status_code == 428
    assert client.delete(url, headers=if_match(r["version"], owner)).status_code == 204
    assert client.get(url, headers=owner).json()["status"] == "cancelled"
    # The slot is free, and a cancelled reservation can't be changed again.
    assert book(client, booking(setup)).status_code == 201
    resp = client.delete(url, headers=if_match(r["version"] + 1, owner))
    assert resp.status_code == 409
    assert resp.json()["error"] == "not_active"


def test_reschedule_racing_a_cancel_loses(client, setup):
    """The lost-update case from the proposal: both read version 1, only one change wins."""
    r = book(client, booking(setup)).json()
    stale = if_match(r["version"], setup["owner"]["headers"])
    assert client.delete(f"/reservations/{r['id']}", headers=stale).status_code == 204
    body = {"stylistId": r["stylistId"], "serviceId": r["serviceId"], "startTime": monday_at(14)}
    resp = client.put(f"/reservations/{r['id']}", json=body, headers=stale)
    assert resp.status_code == 412


def test_booking_aborted_by_a_deadlock_is_retried(client, setup, monkeypatch):
    """Postgres can abort one of two racing inserts to break a deadlock; the retry
    then answers normally instead of failing with a 500."""
    real_create = reservation_service._create
    calls = []

    def deadlocks_once(*args):
        calls.append(args)
        if len(calls) == 1:
            raise OperationalError("INSERT ...", {}, DeadlockDetected("deadlock detected"))
        return real_create(*args)

    monkeypatch.setattr(reservation_service, "_create", deadlocks_once)
    resp = book(client, booking(setup))
    assert resp.status_code == 201
    assert len(calls) == 2


def test_past_confirmed_reservations_are_listed_as_completed(client, setup):
    owner = setup["owner"]
    r = book(client, booking(setup)).json()
    client.post(f"/reservations/{r['id']}/confirm", json={"code": sms_code(r["id"])})
    # Move it into the past (the API only books future times).
    now = datetime.now(UTC)
    with SessionLocal() as db:
        db.execute(
            update(Reservation)
            .where(Reservation.id == r["id"])
            .values(start_time=now - timedelta(hours=2), end_time=now - timedelta(hours=1))
        )
        db.commit()

    [listed] = client.get(f"/salons/{owner['salonId']}/reservations", headers=owner["headers"]).json()
    assert listed["status"] == "completed"
    resp = client.delete(f"/reservations/{r['id']}", headers=if_match(listed["version"], owner["headers"]))
    assert resp.status_code == 409
    assert resp.json()["error"] == "not_active"
