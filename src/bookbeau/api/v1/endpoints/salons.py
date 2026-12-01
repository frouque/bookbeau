from fastapi import APIRouter, status

from bookbeau.api.v1.dependencies import DbSession, OwnerUser
from bookbeau.core.security import create_access_token
from bookbeau.models.salon import Salon
from bookbeau.schemas.salon import SalonCreate, SalonCreated, SalonIn, SalonRead
from bookbeau.schemas.user import UserRead
from bookbeau.services import salons as salon_service

router = APIRouter(prefix="/salons", tags=["Salons"])


@router.post(
    "",
    response_model=SalonCreated,
    status_code=status.HTTP_201_CREATED,
    summary="Register a salon and its owner account",
    description="Public. Returns a token for the new owner, who can then add stylist accounts.",
)
def create_salon(data: SalonCreate, db: DbSession) -> SalonCreated:
    salon, owner = salon_service.create_salon(db, data)
    return SalonCreated(
        salon=SalonRead.model_validate(salon),
        access_token=create_access_token(owner.id),
        user=UserRead.model_validate(owner),
    )


@router.get("/{salon_id}", response_model=SalonRead, summary="Get a salon")
def get_salon(salon_id: int, db: DbSession) -> Salon:
    return salon_service.get_salon(db, salon_id)


@router.put(
    "/{salon_id}",
    response_model=SalonRead,
    summary="Update a salon (its owner)",
    description="Send all fields; this replaces the salon's name, time zone and deposit.",
)
def update_salon(salon_id: int, data: SalonIn, db: DbSession, owner: OwnerUser) -> Salon:
    return salon_service.update_salon(db, owner, salon_id, data)
