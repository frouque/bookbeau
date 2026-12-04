import hashlib
import hmac
import json
import time
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import select, update

from bookbeau.db.session import SessionLocal
from bookbeau.integrations import PermanentError
from bookbeau.integrations.payments import Checkout
from bookbeau.models.outbox import OutboxKind, OutboxMessage, OutboxStatus
from bookbeau.models.payment import Payment, PaymentStatus
from bookbeau.models.reservation import Reservation
from bookbeau.services.payments import deposit_cents, release_deposit
from bookbeau.workers import outbox as worker
from conftest import TEST_WEBHOOK_SECRET, book, booking, monday_at, sms_code


@pytest.fixture
def deposit(client, setup) -> dict:
    """setup, with the salon taking a 20% deposit (of the $40 haircut: $8)."""
    owner = setup["owner"]
    client.put(
        f"/salons/{owner['salonId']}",
        json={"name": "salon", "timezone": "America/Toronto", "depositPercent": 20},
        headers=owner["headers"],
    )
    return setup


@pytest.fixture
def checkouts(monkeypatch) -> list[dict]:
    """Every checkout the worker creates, as the arguments it passed."""
    calls = []

    def create(**kwargs):
        calls.append(kwargs)
        return Checkout(f"cs_test_{len(calls)}", f"https://checkout.stripe.test/{len(calls)}")

    monkeypatch.setattr(worker.payments, "create_checkout", create)
    return calls


def confirm(client, reservation_id: int):
    return client.post(f"/reservations/{reservation_id}/confirm", json={"code": sms_code(reservation_id)})


def book_confirmed(client, setup: dict) -> dict:
    r = confirm(client, book(client, booking(setup)).json()["id"])
    assert r.status_code == 200
    return r.json()


def run_worker() -> int:
    with SessionLocal() as db:
        return worker.process_due(db)


def stripe_event(client, event_type: str, session: dict, secret: str = TEST_WEBHOOK_SECRET):
    """POST an event to the webhook, signed the way Stripe signs it."""
    payload = json.dumps(
        {"id": "evt_1", "object": "event", "type": event_type, "data": {"object": session}}
    )
    timestamp = int(time.time())
    signature = hmac.new(
        secret.encode(), f"{timestamp}.{payload}".encode(), hashlib.sha256
    ).hexdigest()
    return client.post(
        "/webhooks/stripe",
        content=payload,
        headers={"Stripe-Signature": f"t={timestamp},v1={signature}", "Content-Type": "application/json"},
    )


def session(payment_id: int, session_id: str = "cs_test_1", **fields) -> dict:
    return {"id": session_id, "object": "checkout.session", "metadata": {"payment_id": str(payment_id)}, **fields}


def payment_id(reservation_id: int) -> int:
    with SessionLocal() as db:
        return db.scalar(select(Payment.id).where(Payment.reservation_id == reservation_id))


def test_deposit_amount():
    assert deposit_cents(Decimal("40.00"), 20) == 800
    assert deposit_cents(Decimal("35.50"), 15) == 533  # 532.5 rounds up
    assert deposit_cents(Decimal("40.00"), 0) == 0


def test_no_deposit_when_the_salon_takes_none(client, setup):
    r = book(client, booking(setup)).json()
    assert r["payment"] is None
    assert client.get(f"/reservations/{r['id']}/payment").status_code == 404


def payment_messages(reservation_id: int) -> int:
    with SessionLocal() as db:
        return db.query(OutboxMessage).filter_by(reservation_id=reservation_id, kind=OutboxKind.PAYMENT).count()


def test_deposit_can_only_be_paid_once_the_reservation_is_confirmed(client, deposit, checkouts):
    r = book(client, booking(deposit)).json()
    pending = {"status": "pending", "amountCents": 800, "currency": "cad", "checkoutUrl": None}
    assert r["payment"] == pending
    code = sms_code(r["id"])
    run_worker()
    assert checkouts == []
    assert client.get(f"/reservations/{r['id']}/payment").json() == pending

    resp = client.post(f"/reservations/{r['id']}/confirm", json={"code": code})
    assert resp.json()["payment"] == pending
    assert payment_messages(r["id"]) == 1
    run_worker()
    [call] = checkouts
    assert call["amount_cents"] == 800
    assert call["currency"] == "cad"
    assert call["reservation_id"] == r["id"]
    assert call["description"] == "Deposit: Haircut at salon"
    assert call["idempotency_key"].startswith("outbox-")

    # The client (no account) polls for the checkout link.
    resp = client.get(f"/reservations/{r['id']}/payment")
    assert resp.json() == {
        "status": "awaiting_payment",
        "amountCents": 800,
        "currency": "cad",
        "checkoutUrl": "https://checkout.stripe.test/1",
    }


def test_double_submit_booking_with_deposit_creates_one_charge(client, deposit, checkouts):
    first = client.post(
        "/reservations",
        json=booking(deposit),
        headers={**deposit["stylist"]["headers"], "Idempotency-Key": "double-deposit"},
    )
    second = client.post(
        "/reservations",
        json=booking(deposit),
        headers={**deposit["stylist"]["headers"], "Idempotency-Key": "double-deposit"},
    )
    assert first.status_code == second.status_code == 201
    assert first.json()["id"] == second.json()["id"]

    confirm(client, first.json()["id"])
    with SessionLocal() as db:
        assert db.query(Payment).count() == 1
        assert db.query(OutboxMessage).filter_by(kind=OutboxKind.PAYMENT).count() == 1
    run_worker()
    assert len(checkouts) == 1


def test_payment_operation_replay_and_key_mismatch(client, deposit, checkouts):
    r = book_confirmed(client, deposit)
    run_worker()
    owner = deposit["owner"]
    key_headers = {**owner["headers"], "Idempotency-Key": "expire-payment-action"}
    stripe_event(client, "checkout.session.expired", session(payment_id(r["id"])))

    first = client.post(f"/reservations/{r['id']}/payment/retry", headers=key_headers)
    replay = client.post(f"/reservations/{r['id']}/payment/retry", headers=key_headers)
    assert first.status_code == replay.status_code == 200
    assert replay.json() == first.json()

    mismatch = client.post(
        f"/reservations/{r['id']}/payment/waive",
        headers=key_headers,
    )
    assert mismatch.status_code == 409
    assert mismatch.json()["error"] == "idempotency_key_reused"


def test_webhook_marks_the_deposit_paid_once(client, deposit, checkouts):
    r = book_confirmed(client, deposit)
    run_worker()
    pid = payment_id(r["id"])
    for _ in range(2):  # Stripe may deliver the same event twice
        resp = stripe_event(client, "checkout.session.completed", session(pid, payment_status="paid"))
        assert resp.status_code == 200
        assert client.get(f"/reservations/{r['id']}/payment").json()["status"] == "paid"


def test_webhook_rejects_unsigned_events_and_ignores_unknown_ones(client, deposit, checkouts):
    r = book_confirmed(client, deposit)
    run_worker()
    pid = payment_id(r["id"])
    resp = stripe_event(client, "checkout.session.completed", session(pid, payment_status="paid"), secret="whsec_wrong")
    assert resp.status_code == 400
    assert resp.json()["error"] == "invalid_signature"
    assert client.post("/webhooks/stripe", content=b"{}").status_code == 400

    assert stripe_event(client, "customer.created", {"id": "cus_1"}).status_code == 200
    assert stripe_event(client, "checkout.session.completed", session(999, payment_status="paid")).status_code == 200
    assert client.get(f"/reservations/{r['id']}/payment").json()["status"] == "awaiting_payment"


def test_expired_checkout_fails_and_staff_retry_or_waive(client, deposit, checkouts):
    owner = deposit["owner"]
    r = book_confirmed(client, deposit)
    run_worker()
    pid = payment_id(r["id"])
    assert stripe_event(client, "checkout.session.expired", session(pid)).status_code == 200
    assert client.get(f"/reservations/{r['id']}/payment").json()["status"] == "failed"

    url = f"/salons/{owner['salonId']}/reservations"
    flagged = client.get(url, params={"needsAttention": "true"}, headers=owner["headers"]).json()
    assert [x["id"] for x in flagged] == [r["id"]]
    assert flagged[0]["payment"]["status"] == "failed"

    # Retry: a new checkout, under a new idempotency key.
    headers = {**deposit["stylist"]["headers"], "Idempotency-Key": "retry-deposit"}
    resp = client.post(f"/reservations/{r['id']}/payment/retry", headers=headers)
    assert resp.status_code == 200
    assert resp.json() == {"status": "pending", "amountCents": 800, "currency": "cad", "checkoutUrl": None}
    run_worker()
    assert len(checkouts) == 2
    assert checkouts[0]["idempotency_key"] != checkouts[1]["idempotency_key"]
    assert client.get(f"/reservations/{r['id']}/payment").json()["checkoutUrl"] == "https://checkout.stripe.test/2"

    # The first checkout's late expiry no longer counts.
    stripe_event(client, "checkout.session.expired", session(pid, "cs_test_1"))
    assert client.get(f"/reservations/{r['id']}/payment").json()["status"] == "awaiting_payment"

    resp = client.post(
        f"/reservations/{r['id']}/payment/retry",
        headers={**owner["headers"], "Idempotency-Key": "retry-failed-deposit"},
    )
    assert resp.status_code == 409
    assert resp.json()["error"] == "payment_not_failed"

    resp = client.post(
        f"/reservations/{r['id']}/payment/waive",
        headers={**owner["headers"], "Idempotency-Key": "waive-deposit"},
    )
    assert resp.json()["status"] == "waived"


def test_checkout_that_cannot_be_created_fails(client, deposit, monkeypatch):
    def reject(**kwargs):
        raise PermanentError("Stripe error: amount too small")

    monkeypatch.setattr(worker.payments, "create_checkout", reject)
    r = book_confirmed(client, deposit)
    run_worker()
    assert client.get(f"/reservations/{r['id']}/payment").json()["status"] == "failed"


def test_checkout_retry_repeats_the_same_request(client, deposit, monkeypatch):
    """Stripe rejects an idempotency key reused with different parameters."""
    calls = []

    def fail(**kwargs):
        calls.append(kwargs)
        raise ConnectionError("network down")

    monkeypatch.setattr(worker.payments, "create_checkout", fail)
    book_confirmed(client, deposit)
    now = datetime.now(UTC)
    for minutes in (0, 1):
        # Retried later: the clock used for the expiry has moved on.
        monkeypatch.setattr(worker.payments, "CHECKOUT_LIFETIME", timedelta(minutes=35 + minutes))
        with SessionLocal() as db:
            worker.process_due(db, now + timedelta(minutes=minutes))
    assert len(calls) == 2
    assert calls[0] == calls[1]


def test_idempotency_keys_differ_between_databases():
    created = datetime(2026, 12, 3, tzinfo=UTC)
    first, reset = (
        OutboxMessage(id=4, created_at=created + timedelta(seconds=s)) for s in (0, 1)
    )
    assert worker._idempotency_key(first) != worker._idempotency_key(reset)


def test_waived_before_the_worker_runs_skips_the_checkout(client, deposit, checkouts):
    r = book_confirmed(client, deposit)
    client.post(
        f"/reservations/{r['id']}/payment/waive",
        headers={**deposit["owner"]["headers"], "Idempotency-Key": "waive-before-worker"},
    )
    run_worker()
    assert checkouts == []
    with SessionLocal() as db:
        message = db.query(OutboxMessage).filter_by(reservation_id=r["id"], kind=OutboxKind.PAYMENT).one()
    assert message.status == OutboxStatus.CANCELLED


def test_waived_before_confirming_is_never_collected(client, deposit, checkouts):
    r = book(client, booking(deposit)).json()
    client.post(
        f"/reservations/{r['id']}/payment/waive",
        headers={**deposit["owner"]["headers"], "Idempotency-Key": "waive-before-confirm"},
    )
    assert confirm(client, r["id"]).json()["payment"]["status"] == "waived"
    assert payment_messages(r["id"]) == 0


def test_paid_deposit_cannot_be_waived_and_staff_only(client, deposit, checkouts, make_stylist):
    r = book_confirmed(client, deposit)
    run_worker()
    stripe_event(client, "checkout.session.completed", session(payment_id(r["id"]), payment_status="paid"))
    resp = client.post(
        f"/reservations/{r['id']}/payment/waive",
        headers={**deposit["owner"]["headers"], "Idempotency-Key": "paid-waive"},
    )
    assert resp.status_code == 409
    assert resp.json()["error"] == "payment_already_paid"

    url = f"/reservations/{r['id']}/payment/waive"
    assert client.post(url, headers={"Idempotency-Key": "missing-auth"}).status_code == 401
    assert client.post(
        url,
        headers={**make_stylist("alex")["headers"], "Idempotency-Key": "wrong-stylist"},
    ).status_code == 403


# --- Refunds -----------------------------------------------------------------


@pytest.fixture
def refunds(monkeypatch) -> list[dict]:
    """Every refund the worker makes, as the arguments it passed."""
    calls = []

    def refund(**kwargs):
        calls.append(kwargs)
        return f"re_test_{len(calls)}"

    monkeypatch.setattr(worker.payments, "refund", refund)
    return calls


def _paid(client, setup) -> dict:
    """A reservation whose $8 deposit was paid through Stripe."""
    r = book_confirmed(client, setup)
    run_worker()
    paid = session(payment_id(r["id"]), payment_status="paid", payment_intent="pi_test_1")
    stripe_event(client, "checkout.session.completed", paid)
    return client.get(f"/reservations/{r['id']}", headers=setup["owner"]["headers"]).json()


def _cancel(client, setup, r: dict) -> None:
    headers = {**setup["owner"]["headers"], "If-Match": str(r["version"])}
    assert client.delete(f"/reservations/{r['id']}", headers=headers).status_code == 204


def test_cancelling_refunds_a_paid_deposit(client, deposit, checkouts, refunds):
    r = _paid(client, deposit)
    assert r["payment"]["status"] == "paid"
    _cancel(client, deposit, r)
    assert client.get(f"/reservations/{r['id']}/payment").json()["status"] == "refunding"

    run_worker()
    [call] = refunds
    assert call["payment_intent_id"] == "pi_test_1"
    assert call["idempotency_key"].startswith("outbox-")
    assert client.get(f"/reservations/{r['id']}/payment").json()["status"] == "refunded"
    with SessionLocal() as db:
        assert db.get(Payment, payment_id(r["id"])).refund_id == "re_test_1"

    # A redelivered "paid" event doesn't trigger a second refund.
    paid = session(payment_id(r["id"]), payment_status="paid", payment_intent="pi_test_1")
    stripe_event(client, "checkout.session.completed", paid)
    run_worker()
    assert len(refunds) == 1
    assert client.get(f"/reservations/{r['id']}/payment").json()["status"] == "refunded"


def test_cancelling_stops_collecting_an_unpaid_deposit(client, deposit, checkouts, refunds):
    r = book_confirmed(client, deposit)
    run_worker()
    _cancel(client, deposit, client.get(f"/reservations/{r['id']}", headers=deposit["owner"]["headers"]).json())
    payment = client.get(f"/reservations/{r['id']}/payment").json()
    assert payment["status"] == "cancelled"
    assert payment["checkoutUrl"] is None
    run_worker()
    assert refunds == []
    resp = client.post(
        f"/reservations/{r['id']}/payment/waive",
        headers={**deposit["owner"]["headers"], "Idempotency-Key": "cancelled-waive"},
    )
    assert resp.status_code == 409


def test_paying_after_cancelling_is_refunded(client, deposit, checkouts, refunds):
    r = book_confirmed(client, deposit)
    run_worker()
    _cancel(client, deposit, client.get(f"/reservations/{r['id']}", headers=deposit["owner"]["headers"]).json())
    # The client still pays at the link they already had.
    paid = session(payment_id(r["id"]), payment_status="paid", payment_intent="pi_late")
    stripe_event(client, "checkout.session.completed", paid)
    assert client.get(f"/reservations/{r['id']}/payment").json()["status"] == "refunding"
    run_worker()
    assert [c["payment_intent_id"] for c in refunds] == ["pi_late"]
    assert client.get(f"/reservations/{r['id']}/payment").json()["status"] == "refunded"


def test_failed_refund_needs_attention_and_can_be_retried(client, deposit, checkouts, refunds, monkeypatch):
    owner = deposit["owner"]
    r = _paid(client, deposit)
    _cancel(client, deposit, r)

    def reject(**kwargs):
        raise PermanentError("Stripe error: charge disputed")

    real_refund = worker.payments.refund
    monkeypatch.setattr(worker.payments, "refund", reject)
    run_worker()
    assert client.get(f"/reservations/{r['id']}/payment").json()["status"] == "refund_failed"

    # Flagged although the reservation is cancelled.
    url = f"/salons/{owner['salonId']}/reservations"
    flagged = client.get(url, params={"needsAttention": "true"}, headers=owner["headers"]).json()
    assert [x["id"] for x in flagged] == [r["id"]]

    monkeypatch.setattr(worker.payments, "refund", real_refund)
    resp = client.post(
        f"/reservations/{r['id']}/payment/retry",
        headers={**owner["headers"], "Idempotency-Key": "retry-refund"},
    )
    assert resp.json()["status"] == "refunding"
    run_worker()
    assert client.get(f"/reservations/{r['id']}/payment").json()["status"] == "refunded"
    assert client.get(url, params={"needsAttention": "true"}, headers=owner["headers"]).json() == []


def _expire_hold(reservation_id: int) -> None:
    with SessionLocal() as db:
        db.execute(
            update(Reservation)
            .where(Reservation.id == reservation_id)
            .values(expires_at=datetime.now(UTC) - timedelta(seconds=1))
        )
        db.commit()


def _mark_paid(reservation_id: int) -> None:
    """As if paid before confirming, which was possible before deposits waited for it."""
    with SessionLocal() as db:
        payment = db.get(Payment, payment_id(reservation_id))
        payment.status = PaymentStatus.PAID
        payment.payment_intent_id = "pi_early"
        db.commit()


def _confirm_late(client, setup, r):
    _expire_hold(r["id"])
    assert confirm(client, r["id"]).status_code == 409


def _guess_codes(client, setup, r):
    wrong = "000000" if sms_code(r["id"]) != "000000" else "111111"
    for _ in range(5):
        assert client.post(f"/reservations/{r['id']}/confirm", json={"code": wrong}).status_code == 400


def _book_after_hold_ran_out(client, setup, r):
    _expire_hold(r["id"])
    assert book(client, booking(setup, monday_at(14))).status_code == 201


@pytest.mark.parametrize("paid", [True, False])
@pytest.mark.parametrize("let_expire", [_confirm_late, _guess_codes, _book_after_hold_ran_out])
def test_expired_reservation_releases_its_deposit(client, deposit, checkouts, refunds, let_expire, paid):
    r = book(client, booking(deposit)).json()
    if paid:
        _mark_paid(r["id"])
    let_expire(client, deposit, r)
    run_worker()
    assert client.get(f"/reservations/{r['id']}/payment").json()["status"] == ("refunded" if paid else "cancelled")
    assert [c["payment_intent_id"] for c in refunds] == (["pi_early"] if paid else [])


def test_deposit_paid_while_cancelling_is_still_refunded(client, deposit, checkouts):
    r = book_confirmed(client, deposit)
    run_worker()
    with SessionLocal() as db:
        reservation = db.get(Reservation, r["id"])
        assert reservation.payment.status == PaymentStatus.AWAITING_PAYMENT
        # The webhook commits between this request's read and its lock.
        paid = session(payment_id(r["id"]), payment_status="paid", payment_intent="pi_race")
        stripe_event(client, "checkout.session.completed", paid)
        release_deposit(db, r["id"])
        assert reservation.payment.status == PaymentStatus.REFUNDING
