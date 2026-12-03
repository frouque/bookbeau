from typing import Annotated

import stripe
from fastapi import APIRouter, Depends, Header, Request

from bookbeau.api.v1.dependencies import DbSession
from bookbeau.core.config import settings
from bookbeau.core.errors import InvalidRequestError, ServiceUnavailableError
from bookbeau.integrations.payments import parse_webhook
from bookbeau.services.payments import handle_stripe_event

router = APIRouter(prefix="/webhooks", tags=["Webhooks"])


async def _raw_body(request: Request) -> bytes:
    # The signature covers the exact bytes Stripe sent, so read them unparsed.
    return await request.body()


@router.post(
    "/stripe",
    summary="Receive Stripe events (called by Stripe)",
    description="Marks deposits paid when a checkout completes, or failed when it expires unpaid.",
)
def stripe_webhook(
    body: Annotated[bytes, Depends(_raw_body)],
    db: DbSession,
    stripe_signature: Annotated[str | None, Header(alias="Stripe-Signature")] = None,
) -> dict[str, bool]:
    if not settings.stripe_webhook_secret:
        raise ServiceUnavailableError(
            "STRIPE_WEBHOOK_SECRET is not set.", "payments_not_configured"
        )
    try:
        event = parse_webhook(body, stripe_signature)
    except (ValueError, stripe.SignatureVerificationError):
        raise InvalidRequestError(
            "The event is not signed by Stripe.", "invalid_signature"
        ) from None
    handle_stripe_event(db, event)
    return {"received": True}
