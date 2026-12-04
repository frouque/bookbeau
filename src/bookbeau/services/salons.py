from sqlalchemy.orm import Session

from bookbeau.core.errors import ForbiddenError, not_found
from bookbeau.models.salon import Salon
from bookbeau.models.user import User, UserRole
from bookbeau.schemas.salon import SalonCreate, SalonIn
from bookbeau.services.users import add_user, ensure_owner


def get_salon(db: Session, salon_id: int) -> Salon:
    salon = db.get(Salon, salon_id)
    if salon is None:
        raise not_found("Salon")
    return salon


def create_salon(db: Session, data: SalonCreate) -> tuple[Salon, User]:
    """Create the salon and its owner in one transaction."""
    salon = Salon(**data.model_dump(by_alias=False, exclude={"owner"}))
    db.add(salon)
    db.flush()  # assigns salon.id
    owner = add_user(db, salon.id, data.owner, UserRole.OWNER)
    return salon, owner


def update_salon(db: Session, owner: User, salon_id: int, data: SalonIn) -> Salon:
    ensure_owner(owner)
    salon = get_salon(db, salon_id)
    # Salons are public, so another salon's is forbidden rather than hidden.
    if salon.id != owner.salon_id:
        raise ForbiddenError("You can only manage your own salon.")
    for field, value in data.model_dump(by_alias=False).items():
        setattr(salon, field, value)
    db.commit()
    return salon
