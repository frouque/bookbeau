import hashlib
import hmac
import json
import time
from decimal import Decimal

import pytest
from sqlalchemy import select

from bookbeau.db.session import SessionLocal
from bookbeau.integrations import PermanentError
from bookbeau.integrations.payments import Checkout
from bookbeau.models.outbox import OutboxKind, OutboxMessage, OutboxStatus
from bookbeau.models.payment import Payment
from bookbeau.services.payments import deposit_cents
from bookbeau.workers import outbox as worker
from conftest import TEST_WEBHOOK_SECRET, book, booking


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


def test_booking_queues_the_checkout_in_the_same_transaction(client, deposit, checkouts):
    resp = book(client, booking(deposit))
    r = resp.json()
    assert r["payment"] == {"status": "pending", "amountCents": 800, "currency": "cad", "checkoutUrl": None}
    with SessionLocal() as db:
        kinds = sorted(m.kind for m in db.query(OutboxMessage).filter_by(reservation_id=r["id"]))
    assert kinds == [OutboxKind.PAYMENT, OutboxKind.SMS]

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

    with SessionLocal() as db:
        assert db.query(OutboxMessage).filter_by(kind=OutboxKind.PAYMENT).count() == 1
    run_worker()
    assert len(checkouts) == 1


def test_payment_operation_replay_and_key_mismatch(client, deposit, checkouts):
    r = book(client, booking(deposit)).json()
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
    r = book(client, booking(deposit)).json()
    run_worker()
    pid = payment_id(r["id"])
    for _ in range(2):  # Stripe may deliver the same event twice
        resp = stripe_event(client, "checkout.session.completed", session(pid, payment_status="paid"))
        assert resp.status_code == 200
        assert client.get(f"/reservations/{r['id']}/payment").json()["status"] == "paid"


def test_webhook_rejects_unsigned_events_and_ignores_unknown_ones(client, deposit, checkouts):
    r = book(client, booking(deposit)).json()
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
    r = book(client, booking(deposit)).json()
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
    r = book(client, booking(deposit)).json()
    run_worker()
    assert client.get(f"/reservations/{r['id']}/payment").json()["status"] == "failed"


def test_waived_before_the_worker_runs_skips_the_checkout(client, deposit, checkouts):
    r = book(client, booking(deposit)).json()
    client.post(
        f"/reservations/{r['id']}/payment/waive",
        headers={**deposit["owner"]["headers"], "Idempotency-Key": "waive-before-worker"},
    )
    run_worker()
    assert checkouts == []
    with SessionLocal() as db:
        message = db.query(OutboxMessage).filter_by(reservation_id=r["id"], kind=OutboxKind.PAYMENT).one()
    assert message.status == OutboxStatus.CANCELLED


def test_paid_deposit_cannot_be_waived_and_staff_only(client, deposit, checkouts, make_stylist):
    r = book(client, booking(deposit)).json()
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
    r = book(client, booking(setup)).json()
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
    r = book(client, booking(deposit)).json()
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
    r = book(client, booking(deposit)).json()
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
