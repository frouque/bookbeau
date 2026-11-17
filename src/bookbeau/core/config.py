from pydantic import Field
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Read from environment variables (DATABASE_URL, JWT_SECRET, ...)."""

    database_url: str
    # HS256 needs a key of at least 32 bytes (RFC 7518 section 3.2).
    jwt_secret: str = Field(min_length=32)
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60
    twilio_account_sid: str | None = None
    twilio_auth_token: str | None = None
    twilio_from_number: str | None = None


settings = Settings()
