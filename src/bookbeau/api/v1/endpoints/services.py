from fastapi import APIRouter, status

from bookbeau.api.v1.dependencies import CurrentUser, DbSession, OwnerUser
from bookbeau.models.service import Service
from bookbeau.schemas.service import ServiceIn, ServiceRead, StylistServicesUpdate
from bookbeau.services import services as service_service
from bookbeau.services.salons import get_salon
from bookbeau.services.users import ensure_can_manage, get_user

router = APIRouter(tags=["Services"])


@router.get(
    "/salons/{salon_id}/services",
    response_model=list[ServiceRead],
    summary="List a salon's service catalog",
)
def list_services(salon_id: int, db: DbSession) -> list[Service]:
    get_salon(db, salon_id)
    return service_service.list_services(db, salon_id)


@router.post(
    "/services",
    response_model=ServiceRead,
    status_code=status.HTTP_201_CREATED,
    summary="Add a service to the owner's salon catalog (owner)",
)
def create_service(data: ServiceIn, db: DbSession, owner: OwnerUser) -> Service:
    return service_service.create_service(db, owner.salon_id, data)


@router.put("/services/{service_id}", response_model=ServiceRead, summary="Update a catalog service (owner)")
def update_service(service_id: int, data: ServiceIn, db: DbSession, owner: OwnerUser) -> Service:
    return service_service.update_service(db, owner.salon_id, service_id, data)


@router.delete(
    "/services/{service_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Remove a service from the catalog (owner)",
    description="Also removes it from every stylist's list of offered services.",
)
def delete_service(service_id: int, db: DbSession, owner: OwnerUser) -> None:
    service_service.delete_service(db, owner.salon_id, service_id)


@router.get(
    "/stylists/{stylist_id}/services",
    response_model=list[ServiceRead],
    summary="List the services a stylist offers",
)
def list_stylist_services(stylist_id: int, db: DbSession) -> list[Service]:
    get_user(db, stylist_id)
    return service_service.list_stylist_services(db, stylist_id)


@router.put(
    "/stylists/{stylist_id}/services",
    response_model=list[ServiceRead],
    summary="Replace the services a stylist offers (that stylist or owner)",
)
def set_stylist_services(
    stylist_id: int, data: StylistServicesUpdate, db: DbSession, user: CurrentUser
) -> list[Service]:
    stylist = get_user(db, stylist_id)
    ensure_can_manage(user, stylist.salon_id, stylist_id)
    return service_service.set_stylist_services(
        db, stylist.salon_id, stylist_id, data.service_ids
    )
