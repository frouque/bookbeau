from pydantic import BaseModel, Field


class Service(BaseModel):
    id: int
    name: str = Field(min_length=1, max_length=100)
    price: float = Field(ge=0)
