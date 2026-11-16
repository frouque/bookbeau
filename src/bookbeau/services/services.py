from sqlalchemy import delete, insert, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from bookbeau.core.errors import APIError, not_found
from bookbeau.models.service import Service, stylist_services
from bookbeau.schemas.service import ServiceIn


def _name_taken() -> APIError:
    return APIError(409, "service_exists", "A service with this name already exists.")


def list_services(db: Session) -> list[Service]:
    return list(db.scalars(select(Service).order_by(Service.id)))


def get_service(db: Session, service_id: int) -> Service:
    service = db.get(Service, service_id)
    if service is None:
        raise not_found("Service")
    return service


def create_service(db: Session, data: ServiceIn) -> Service:
    service = Service(**data.model_dump(by_alias=False))
    db.add(service)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise _name_taken() from None
    return service


def update_service(db: Session, service_id: int, data: ServiceIn) -> Service:
    service = get_service(db, service_id)
    for field, value in data.model_dump(by_alias=False).items():
        setattr(service, field, value)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise _name_taken() from None
    return service


def delete_service(db: Session, service_id: int) -> None:
    # The database cascade also removes it from every stylist's list.
    db.delete(get_service(db, service_id))
    db.commit()


def list_stylist_services(db: Session, stylist_id: int) -> list[Service]:
    return list(
        db.scalars(
            select(Service)
            .join(stylist_services, stylist_services.c.service_id == Service.id)
            .where(stylist_services.c.stylist_id == stylist_id)
            .order_by(Service.id)
        )
    )


def set_stylist_services(db: Session, stylist_id: int, service_ids: list[int]) -> list[Service]:
    wanted = set(service_ids)
    found = set(db.scalars(select(Service.id).where(Service.id.in_(wanted))))
    if missing := sorted(wanted - found):
        raise APIError(400, "invalid_request", f"Unknown service ids: {missing}.")

    db.execute(delete(stylist_services).where(stylist_services.c.stylist_id == stylist_id))
    if wanted:
        db.execute(
            insert(stylist_services),
            [{"stylist_id": stylist_id, "service_id": sid} for sid in wanted],
        )
    db.commit()
    return list_stylist_services(db, stylist_id)
