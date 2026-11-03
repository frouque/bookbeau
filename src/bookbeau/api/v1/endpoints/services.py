from fastapi import APIRouter

from bookbeau.schemas.service import Service

router = APIRouter(tags=["Services"])


@router.get("/services", response_model=list[Service], summary="List salon services")
def list_services() -> list[Service]:
    return []
