from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from bookbeau.db.session import SessionLocal
from bookbeau.integrations import PermanentError
from bookbeau.models.outbox import OutboxMessage, OutboxStatus
from bookbeau.models.reservation import Reservation, ReservationStatus
from bookbeau.services.reservations import _schedule_reminder
from bookbeau.workers import outbox as worker
from conftest import PHONE, book, booking, code_sms, if_match, monday_at, sms_code


@pytest.fixture
def sent(monkeypatch) -> list[tuple[str, str]]:
    """Every SMS the worker sends, as (to, body)."""
    messages = []
    monkeypatch.setattr(
        worker.sms,
        "send_sms",
        lambda to, body, idempotency_key: messages.append((to, body)),
    )
    return messages


def run_worker(now: datetime | None = None) -> int:
    with SessionLocal() as db:
        return worker.process_due(db, now)


def failing(error: Exception):
    def send(*args, **kwargs):
        raise error

    return send


def reminders(reservation_id: int) -> list[OutboxMessage]:
    with SessionLocal() as db:
        return list(
            db.scalars(
                select(OutboxMessage)
                .where(
                    OutboxMessage.reservation_id == reservation_id,
                    OutboxMessage.payload["purpose"].astext == "reminder",
                )
                .order_by(OutboxMessage.id)
            )
        )


def test_backoff_doubles_and_is_capped():
    delays = [worker.retry_delay(n).total_seconds() for n in (1, 2, 3, 4, 10)]
    assert delays == [10, 20, 40, 80, 600]


def test_worker_sends_the_code_and_then_forgets_it(client, setup, sent):
    r = book(client, booking(setup)).json()
    code = sms_code(r["id"])
    assert run_worker() == 1
    assert sent == [(PHONE, sent[0][1])]
    assert f"code is {code}" in sent[0][1]

    message = code_sms(r["id"])
    assert message.status == OutboxStatus.SENT
    assert message.attempts == 1
    assert code not in message.payload["body"]
    assert "code is ******" in message.payload["body"]
    assert run_worker() == 0  # nothing left to do


def test_temporary_failure_is_retried_with_backoff(client, setup, sent, monkeypatch):
    r = book(client, booking(setup)).json()
    now = datetime.now(UTC)
    monkeypatch.setattr(worker.sms, "send_sms", failing(ConnectionError("network down")))
    run_worker(now)
    message = code_sms(r["id"])
    assert message.status == OutboxStatus.PENDING
    assert message.attempts == 1
    assert "network down" in message.last_error
    assert message.next_attempt_at == now + timedelta(seconds=10)

    monkeypatch.setattr(
        worker.sms,
        "send_sms",
        lambda to, body, idempotency_key: sent.append((to, body)),
    )
    assert run_worker(now + timedelta(seconds=9)) == 0  # not due yet
    assert run_worker(now + timedelta(seconds=10)) == 1
    assert code_sms(r["id"]).status == OutboxStatus.SENT
    assert len(sent) == 1


def test_sms_retry_uses_the_same_provider_idempotency_key(client, setup, monkeypatch):
    r = book(client, booking(setup)).json()
    calls = []

    def fail_once(to, body, idempotency_key):
        calls.append(idempotency_key)
        raise ConnectionError("network down")

    monkeypatch.setattr(
        worker.sms,
        "send_sms",
        fail_once,
    )
    now = datetime.now(UTC)
    run_worker(now)

    monkeypatch.setattr(
        worker.sms,
        "send_sms",
        lambda to, body, idempotency_key: calls.append(idempotency_key),
    )
    run_worker(now + timedelta(seconds=10))

    assert len(calls) == 2
    assert calls[0] == calls[1]
    assert calls[0].startswith("outbox-")


def test_worker_gives_up_and_staff_are_told(client, setup, monkeypatch):
    owner, stylist = setup["owner"], setup["stylist"]
    r = book(client, booking(setup)).json()
    monkeypatch.setattr(worker.sms, "send_sms", failing(TimeoutError("twilio timed out")))
    now = datetime.now(UTC)
    for attempt in range(worker.MAX_ATTEMPTS):
        assert run_worker(now) == 1
        now += worker.retry_delay(attempt + 1)
    message = code_sms(r["id"])
    assert message.status == OutboxStatus.FAILED
    assert message.attempts == worker.MAX_ATTEMPTS
    assert "******" in message.payload["body"]

    # The reservation is flagged for its stylist and the owner.
    url = f"/salons/{owner['salonId']}/reservations"
    for headers in (owner["headers"], stylist["headers"]):
        flagged = client.get(url, params={"needsAttention": "true"}, headers=headers).json()
        assert [x["id"] for x in flagged] == [r["id"]]
        assert flagged[0]["smsFailed"] is True

    # The stylist reaches the client by phone and confirms for them, without the code.
    resp = client.post(f"/reservations/{r['id']}/confirm", json={}, headers=stylist["headers"])
    assert resp.status_code == 200
    assert resp.json()["status"] == "confirmed"
    # That settles it: the failed code no longer needs attention.
    assert resp.json()["smsFailed"] is False
    assert client.get(url, params={"needsAttention": "true"}, headers=owner["headers"]).json() == []


def test_code_is_not_sent_once_it_is_no_longer_needed(client, setup, sent):
    confirmed_by_staff = book(client, booking(setup, monday_at(10))).json()
    client.post(f"/reservations/{confirmed_by_staff['id']}/confirm", json={}, headers=setup["owner"]["headers"])
    hold_ran_out = book(client, booking(setup, monday_at(12))).json()

    run_worker(datetime.now(UTC) + timedelta(minutes=16))  # e.g. the worker was down
    assert sent == []
    for r in (confirmed_by_staff, hold_ran_out):
        message = code_sms(r["id"])
        assert message.status == OutboxStatus.CANCELLED
        assert "******" in message.payload["body"]


def test_permanent_failure_gives_up_at_once(client, setup, monkeypatch):
    r = book(client, booking(setup)).json()
    monkeypatch.setattr(worker.sms, "send_sms", failing(PermanentError("Twilio error 21211: invalid number")))
    run_worker()
    message = code_sms(r["id"])
    assert message.status == OutboxStatus.FAILED
    assert message.attempts == 1
    assert "21211" in message.last_error


def test_confirming_without_a_code_needs_staff_of_the_salon(client, setup, make_stylist, make_salon):
    r = book(client, booking(setup)).json()
    url = f"/reservations/{r['id']}/confirm"
    resp = client.post(url, json={})
    assert resp.status_code == 400
    assert resp.json()["error"] == "invalid_request"
    assert client.post(url, json={}, headers=make_stylist("alex")["headers"]).status_code == 403
    assert client.post(url, json={}, headers=make_salon("other")["headers"]).status_code == 404
    assert client.post(url, json={}, headers=setup["owner"]["headers"]).status_code == 200


def test_unaffected_reservations_do_not_need_attention(client, setup):
    book(client, booking(setup))
    url = f"/salons/{setup['owner']['salonId']}/reservations"
    assert client.get(url, params={"needsAttention": "true"}, headers=setup["owner"]["headers"]).json() == []


# --- Reminders ---------------------------------------------------------------


def _confirmed(client, setup, start: str) -> dict:
    r = book(client, booking(setup, start)).json()
    code = sms_code(r["id"])  # read before the worker masks it
    run_worker()  # sends the code, as it would before the client could confirm
    return client.post(f"/reservations/{r['id']}/confirm", json={"code": code}).json()


def test_reminder_is_sent_a_day_before(client, setup, sent):
    r = _confirmed(client, setup, monday_at(10))
    assert len(sent) == 1  # the code
    assert run_worker() == 0  # the reminder isn't due yet

    [reminder] = reminders(r["id"])
    start = datetime.fromisoformat(r["startTime"])
    assert reminder.next_attempt_at == start - timedelta(hours=24)
    assert reminder.payload["to"] == PHONE
    assert reminder.payload["body"] == (
        "Reminder from salon: your Haircut with sam is on "
        f"{datetime.fromisoformat(monday_at(10)):%a %b %d} at 10:00."
    )

    assert run_worker(start - timedelta(hours=24, seconds=1)) == 0
    assert run_worker(start - timedelta(hours=24)) == 1
    assert sent[-1][1] == reminder.payload["body"]
    assert reminders(r["id"])[0].status == OutboxStatus.SENT


def test_late_reminder_is_dropped(client, setup, sent):
    r = _confirmed(client, setup, monday_at(10))
    # The worker was down until after the appointment.
    run_worker(datetime.fromisoformat(r["startTime"]) + timedelta(hours=1))
    assert [body for _, body in sent if body.startswith("Reminder")] == []
    assert len(sent) == 1  # only the code, sent before confirming
    assert reminders(r["id"])[0].status == OutboxStatus.CANCELLED


def test_reschedule_moves_the_reminder_and_cancel_drops_it(client, setup):
    r = _confirmed(client, setup, monday_at(10))
    headers = setup["owner"]["headers"]
    body = {"stylistId": r["stylistId"], "serviceId": r["serviceId"], "startTime": monday_at(14)}
    moved = client.put(f"/reservations/{r['id']}", json=body, headers=if_match(r["version"], headers)).json()

    old, new = reminders(r["id"])
    assert old.status == OutboxStatus.CANCELLED
    assert new.status == OutboxStatus.PENDING
    assert new.next_attempt_at == datetime.fromisoformat(moved["startTime"]) - timedelta(hours=24)
    assert "at 14:00" in new.payload["body"]

    client.delete(f"/reservations/{r['id']}", headers=if_match(moved["version"], headers))
    assert [m.status for m in reminders(r["id"])] == [OutboxStatus.CANCELLED] * 2


def test_no_reminder_when_the_appointment_is_less_than_a_day_away(client, setup):
    r = book(client, booking(setup)).json()
    start = datetime.fromisoformat(r["startTime"])
    with SessionLocal() as db:
        reservation = db.get(Reservation, r["id"])
        reservation.status = ReservationStatus.CONFIRMED
        # Confirmed only 23 hours before the appointment: too late for a reminder.
        _schedule_reminder(db, reservation, now=start - timedelta(hours=23))
        db.commit()
    assert reminders(r["id"]) == []
