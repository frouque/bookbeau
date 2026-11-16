from decimal import Decimal

from pydantic import Field

from bookbeau.schemas.base import APIModel


class ServiceIn(APIModel):
    """Body of POST /services and PUT /services/{serviceId} (full replacement)."""

    name: str = Field(min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=1000)
    duration_minutes: int = Field(gt=0, le=24 * 60)
    price: Decimal = Field(ge=0, max_digits=10, decimal_places=2)


class ServiceRead(ServiceIn):
    id: int


class StylistServicesUpdate(APIModel):
    """Body of PUT /stylists/{stylistId}/services: the complete new list."""

    service_ids: list[int]
