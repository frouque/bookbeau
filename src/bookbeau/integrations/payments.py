"""Deposits through Stripe Checkout. Only the outbox worker and the webhook call this."""

import logging
from dataclasses import dataclass
from datetime import timedelta
from functools import cache
from typing import Any

import stripe

from bookbeau.core.config import settings
from bookbeau.integrations import PermanentError

logger = logging.getLogger(__name__)

# How long the client has to pay, from the first try to create the checkout. Stripe
# requires at least 30 minutes when it creates it; the rest leaves time for retries.
CHECKOUT_LIFETIME = timedelta(minutes=35)


@dataclass
class Checkout:
    session_id: str
    url: str


@cache
def _client() -> stripe.StripeClient:
    return stripe.StripeClient(settings.stripe_secret_key)


def create_checkout(
    *,
    payment_id: int,
    reservation_id: int,
    salon_id: int,
    amount_cents: int,
    currency: str,
    description: str,
    expires_at: int,
    idempotency_key: str,
) -> Checkout:
    """Create a hosted payment page for a deposit.

    Retrying with the same idempotency_key returns the same session instead of
    creating a second one, so a retry after a lost response is safe.
    """
    return_url = f"{settings.frontend_url}/reservations/{reservation_id}"
    if settings.payments_backend == "console":
        logger.info("Checkout for payment %s: %s %s", payment_id, amount_cents, currency)
        return Checkout(f"cs_console_{payment_id}", f"{return_url}?deposit=console")
    params: dict[str, Any] = {
        "mode": "payment",
        "line_items": [
            {
                "quantity": 1,
                "price_data": {
                    "currency": currency,
                    "unit_amount": amount_cents,
                    "product_data": {"name": description},
                },
            }
        ],
        "success_url": f"{return_url}?deposit=paid",
        "cancel_url": f"{return_url}?deposit=cancelled",
        "expires_at": expires_at,
        "client_reference_id": str(payment_id),
        "metadata": {
            "payment_id": str(payment_id),
            "reservation_id": str(reservation_id),
            "salon_id": str(salon_id),
        },
    }
    try:
        session = _client().v1.checkout.sessions.create(
            params, {"idempotency_key": idempotency_key}
        )
    except (stripe.InvalidRequestError, stripe.AuthenticationError, stripe.PermissionError) as exc:
        # Bad parameters or credentials won't succeed on retry; network errors,
        # rate limits and Stripe outages might.
        raise PermanentError(f"Stripe error: {exc.user_message or exc}") from exc
    return Checkout(session.id, session.url)


def refund(*, payment_id: int, payment_intent_id: str | None, idempotency_key: str) -> str:
    """Refund a paid deposit in full; returns Stripe's refund id.

    Retrying with the same idempotency_key returns the same refund instead of
    refunding twice.
    """
    if settings.payments_backend == "console":
        logger.info("Refund for payment %s", payment_id)
        return f"re_console_{payment_id}"
    if not payment_intent_id:
        raise PermanentError("Stripe error: no payment to refund")
    try:
        result = _client().v1.refunds.create(
            {"payment_intent": payment_intent_id}, {"idempotency_key": idempotency_key}
        )
    except (stripe.InvalidRequestError, stripe.AuthenticationError, stripe.PermissionError) as exc:
        # E.g. already refunded or disputed: retrying won't help.
        raise PermanentError(f"Stripe error: {exc.user_message or exc}") from exc
    return result.id


def parse_webhook(payload: bytes, signature: str | None) -> dict[str, Any]:
    """Check the Stripe-Signature header and return the event.

    Raises ValueError if the payload is not valid JSON and
    stripe.SignatureVerificationError if it was not signed with our secret.
    """
    event = stripe.Webhook.construct_event(payload, signature, settings.stripe_webhook_secret)
    return event.to_dict()
