from datetime import datetime

from pydantic import Field

from bookbeau.schemas.base import APIModel


class FeedbackUpdate(APIModel):
    """Body of PUT /feedback/{feedbackId}. Who the feedback is about can't change."""

    author_name: str | None = Field(default=None, max_length=100)
    rating: int = Field(ge=1, le=5)
    comment: str | None = Field(default=None, max_length=2000)


class FeedbackCreate(FeedbackUpdate):
    stylist_id: int | None = Field(
        default=None, description="Omit or null for feedback about the salon."
    )


class FeedbackRead(FeedbackCreate):
    id: int
    created_at: datetime
