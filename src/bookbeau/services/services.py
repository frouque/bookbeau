from sqlalchemy import delete, insert, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from bookbeau.core.errors import ConflictError, InvalidRequestError, not_found
from bookbeau.models.service import Service, stylist_services
from bookbeau.schemas.service import ServiceIn


def _name_taken() -> ConflictError:
    return ConflictError("A service with this name already exists.", "service_exists")


def list_services(db: Session, salon_id: int) -> list[Service]:
    return list(
        db.scalars(select(Service).where(Service.salon_id == salon_id).order_by(Service.id))
    )


def get_service(db: Session, salon_id: int, service_id: int) -> Service:
    """A service of this salon; another salon's services are reported as not found."""
    service = db.get(Service, service_id)
    if service is None or service.salon_id != salon_id:
        raise not_found("Service")
    return service


def create_service(db: Session, salon_id: int, data: ServiceIn) -> Service:
    service = Service(salon_id=salon_id, **data.model_dump(by_alias=False))
    db.add(service)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise _name_taken() from None
    return service


def update_service(db: Session, salon_id: int, service_id: int, data: ServiceIn) -> Service:
    service = get_service(db, salon_id, service_id)
    for field, value in data.model_dump(by_alias=False).items():
        setattr(service, field, value)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise _name_taken() from None
    return service


def delete_service(db: Session, salon_id: int, service_id: int) -> None:
    # The database cascade also removes it from every stylist's list.
    db.delete(get_service(db, salon_id, service_id))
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


def set_stylist_services(
    db: Session, salon_id: int, stylist_id: int, service_ids: list[int]
) -> list[Service]:
    """Replace the stylist's list; only services from their own salon's catalog are allowed."""
    wanted = set(service_ids)
    found = set(
        db.scalars(
            select(Service.id).where(Service.id.in_(wanted), Service.salon_id == salon_id)
        )
    )
    if missing := sorted(wanted - found):
        raise InvalidRequestError(f"Unknown service ids: {missing}.")

    db.execute(delete(stylist_services).where(stylist_services.c.stylist_id == stylist_id))
    if wanted:
        db.execute(
            insert(stylist_services),
            [{"stylist_id": stylist_id, "service_id": sid} for sid in wanted],
        )
    db.commit()
    return list_stylist_services(db, stylist_id)
