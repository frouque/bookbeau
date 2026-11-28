from decimal import Decimal

from pydantic import Field, field_validator

from bookbeau.schemas.base import APIModel


class ServiceIn(APIModel):
    """Body of POST /services and PUT /services/{serviceId} (full replacement)."""

    name: str = Field(min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=1000)
    duration_minutes: int = Field(gt=0, le=24 * 60)
    # NUMERIC(10, 2) holds at most 8 digits before the decimal point.
    price: Decimal = Field(ge=0, lt=100_000_000, max_digits=10, decimal_places=2)

    @field_validator("price")
    @classmethod
    def two_decimal_places(cls, value: Decimal) -> Decimal:
        # The column is NUMERIC(10, 2): "35" is stored as 35.00, so respond with that too.
        return value.quantize(Decimal("0.01"))


class ServiceRead(ServiceIn):
    id: int


class StylistServicesUpdate(APIModel):
    """Body of PUT /stylists/{stylistId}/services: the complete new list."""

    service_ids: list[int]
