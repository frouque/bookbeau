from datetime import datetime

from pydantic import Field, field_validator

from bookbeau.models.reservation import ReservationStatus
from bookbeau.schemas.base import APIModel


class ReservationCreate(APIModel):
    stylist_id: int = Field(gt=0)
    service_id: int = Field(gt=0)
    customer_name: str = Field(min_length=1, max_length=100)
    phone: str = Field(pattern=r"^\+[1-9]\d{1,14}$")
    start_time: datetime

    @field_validator("start_time")
    @classmethod
    def require_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("startTime must include a UTC offset")
        return value


class ReservationVerify(APIModel):
    code: str = Field(pattern=r"^\d{6}$")


class ReservationRead(APIModel):
    id: int
    stylist_id: int
    service_id: int | None
    status: ReservationStatus
    start_time: datetime
    end_time: datetime
    created_at: datetime