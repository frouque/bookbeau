from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import Field, field_validator

from bookbeau.schemas.base import APIModel
from bookbeau.schemas.user import AuthResponse, UserCreate


class SalonIn(APIModel):
    name: str = Field(min_length=1, max_length=100)
    timezone: str = Field(
        max_length=64, description="IANA time zone, e.g. America/Toronto"
    )
    deposit_percent: int = Field(
        default=0, ge=0, le=100, description="Deposit taken when booking; 0 for none."
    )

    @field_validator("timezone")
    @classmethod
    def check_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError):
            raise ValueError("unknown time zone") from None
        return value


class SalonCreate(SalonIn):
    """Body of POST /salons: the salon and its owner's account."""

    owner: UserCreate


class SalonRead(SalonIn):
    id: int


class SalonCreated(AuthResponse):
    """The new salon, plus a token for its owner."""

    salon: SalonRead
