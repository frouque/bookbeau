from datetime import time

from pydantic import Field, model_validator

from bookbeau.schemas.base import APIModel


class WorkingHoursBlock(APIModel):
    weekday: int = Field(ge=0, le=6, description="0 = Monday ... 6 = Sunday")
    start_time: time = Field(description="Salon local time, e.g. 09:00")
    end_time: time = Field(description="Salon local time, e.g. 17:00")

    @model_validator(mode="after")
    def check_order(self) -> "WorkingHoursBlock":
        if self.start_time >= self.end_time:
            raise ValueError("startTime must be before endTime")
        return self
