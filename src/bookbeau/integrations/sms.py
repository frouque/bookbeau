from twilio.base.exceptions import TwilioException
from twilio.rest import Client

from bookbeau.core.config import settings


def send_verification_code(phone_number: str, code: str) -> None:
    if not all(
        (settings.twilio_account_sid, settings.twilio_auth_token, settings.twilio_from_number)
    ):
        raise RuntimeError("Twilio SMS is not configured.")

    client = Client(settings.twilio_account_sid, settings.twilio_auth_token)
    client.messages.create(
        to=phone_number,
        from_=settings.twilio_from_number,
        body=f"Your Bookbeau verification code is {code}. It expires in 10 minutes.",
    )