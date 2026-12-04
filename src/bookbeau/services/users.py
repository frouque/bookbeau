from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from bookbeau.core.errors import ConflictError, ForbiddenError, InvalidRequestError, UnauthorizedError, not_found
from bookbeau.core.security import hash_password, verify_password
from bookbeau.models.user import User, UserRole
from bookbeau.schemas.user import UserCreate


def list_users(db: Session, salon_id: int) -> list[User]:
    return list(db.scalars(select(User).where(User.salon_id == salon_id).order_by(User.id)))


def get_user(db: Session, user_id: int) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise not_found("User")
    return user


def ensure_stylist_exists(db: Session, salon_id: int, stylist_id: int) -> None:
    """For a stylist id given in a request body: ids unknown to this salon are a bad request."""
    user = db.get(User, stylist_id)
    if user is None or user.salon_id != salon_id:
        raise InvalidRequestError("stylistId does not exist in this salon.")


def ensure_owner(user: User) -> None:
    if user.role != UserRole.OWNER:
        raise ForbiddenError("Only the salon owner can do this.")


def ensure_can_manage(user: User, salon_id: int, stylist_id: int | None) -> None:
    """The owner manages everything in their salon; a stylist manages only their own data.

    stylist_id None means salon-wide data, which only the owner manages.
    """
    if user.salon_id == salon_id and (
        user.role == UserRole.OWNER or (stylist_id is not None and stylist_id == user.id)
    ):
        return
    raise ForbiddenError("You can only manage your own data.")


def add_user(db: Session, salon_id: int, data: UserCreate, role: UserRole) -> User:
    """Add an account to the salon and commit (with anything else pending in the session)."""
    user = User(
        salon_id=salon_id,
        email=data.email.lower(),
        password_hash=hash_password(data.password),
        display_name=data.display_name,
        role=role,
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise ConflictError("An account with this email already exists.", "email_taken") from None
    return user


def signup(db: Session, data: UserCreate, owner: User) -> User:
    """The owner adds a stylist account to their own salon."""
    ensure_owner(owner)
    return add_user(db, owner.salon_id, data, UserRole.STYLIST)


def authenticate(db: Session, email: str, password: str) -> User:
    user = db.scalar(select(User).where(User.email == email.lower()))
    if not verify_password(password, user.password_hash if user else None):
        raise UnauthorizedError("Incorrect email or password.", "invalid_credentials")
    return user
