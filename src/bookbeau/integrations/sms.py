"""Sending SMS through Twilio Programmable Messaging. Only the outbox worker calls this."""

import logging
from functools import cache

from twilio.base.exceptions import TwilioRestException
from twilio.http.http_client import TwilioHttpClient
from twilio.rest import Client

from bookbeau.core.config import settings
from bookbeau.integrations import PermanentError

logger = logging.getLogger(__name__)


@cache
def _client() -> Client:
    # A timeout so a hung request can't stall the worker.
    return Client(
        settings.twilio_account_sid,
        settings.twilio_auth_token,
        http_client=TwilioHttpClient(timeout=10),
    )


def send_sms(to: str, body: str, idempotency_key: str) -> None:
    if settings.sms_backend == "console":
        logger.info("SMS to %s: %s", to, body)
        return
    try:
        client = _client()
        uri = f"https://api.twilio.com/2010-04-01/Accounts/{client.account_sid}/Messages.json"
        response = client.request(
            "POST",
            uri,
            data={"To": to, "From": settings.twilio_from_number, "Body": body},
            headers={"Idempotency-Key": idempotency_key},
        )
        # Unlike messages.create(), request() doesn't raise on error responses.
        if not response.ok:
            raise client.api.v2010.exception("POST", uri, response, "Unable to send SMS")
    except TwilioRestException as exc:
        # 4xx (bad number, unverified number on a trial account, bad credentials)
        # won't succeed on retry; 429 and 5xx might.
        if 400 <= exc.status < 500 and exc.status != 429:
            raise PermanentError(f"Twilio error {exc.code}: {exc.msg}") from exc
        raise
