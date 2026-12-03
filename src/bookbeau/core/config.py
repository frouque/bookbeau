from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Read from environment variables (DATABASE_URL, JWT_SECRET, ...)."""

    database_url: str
    # HS256 needs a key of at least 32 bytes (RFC 7518 section 3.2).
    jwt_secret: str = Field(min_length=32)
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60
    # Browser origins of the salon frontends allowed to call the API, as a JSON
    # list, e.g. CORS_ORIGINS='["http://localhost:4000"]'.
    cors_origins: list[str] = []
    max_request_body_bytes: int = Field(default=1_048_576, ge=1)

    # "console" only logs messages, for development without a Twilio account.
    sms_backend: Literal["console", "twilio"] = "console"
    twilio_account_sid: str | None = None
    twilio_auth_token: str | None = None
    twilio_from_number: str | None = None

    # "console" fakes the checkout, for development without a Stripe account.
    payments_backend: Literal["console", "stripe"] = "console"
    stripe_secret_key: str | None = None
    # Verifies that POST /webhooks/stripe calls really come from Stripe.
    stripe_webhook_secret: str | None = None
    # Where Stripe Checkout sends the client back after paying a deposit.
    frontend_url: str = "http://localhost:4000"

    @model_validator(mode="after")
    def check_integrations(self) -> "Settings":
        twilio = (self.twilio_account_sid, self.twilio_auth_token, self.twilio_from_number)
        if self.sms_backend == "twilio" and not all(twilio):
            raise ValueError(
                "SMS_BACKEND=twilio needs TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN and TWILIO_FROM_NUMBER"
            )
        if self.payments_backend == "stripe" and not self.stripe_secret_key:
            raise ValueError("PAYMENTS_BACKEND=stripe needs STRIPE_SECRET_KEY")
        return self


settings = Settings()
