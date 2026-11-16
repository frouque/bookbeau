from datetime import datetime

from pydantic import Field, HttpUrl

from bookbeau.schemas.base import APIModel


class MediaUpdate(APIModel):
    """Body of PUT /media/{mediaId}. Who the post belongs to can't change."""

    url: HttpUrl = Field(max_length=2048)
    caption: str | None = Field(default=None, max_length=2000)


class MediaCreate(MediaUpdate):
    stylist_id: int | None = Field(
        default=None, description="Omit or null for a salon-wide post."
    )


class MediaRead(MediaCreate):
    url: str
    id: int
    created_at: datetime
