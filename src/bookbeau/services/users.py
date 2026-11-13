from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from bookbeau.core.errors import APIError, not_found
from bookbeau.core.security import hash_password, verify_password
from bookbeau.models.user import User, UserRole
from bookbeau.schemas.user import UserCreate


def list_users(db: Session) -> list[User]:
    return list(db.scalars(select(User).order_by(User.id)))


def get_user(db: Session, user_id: int) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise not_found("User")
    return user


def ensure_stylist_exists(db: Session, stylist_id: int) -> None:
    """For a stylist id given in a request body: unknown ids are a bad request."""
    if db.get(User, stylist_id) is None:
        raise APIError(400, "invalid_request", "stylistId does not exist.")


def ensure_can_manage(user: User, stylist_id: int | None) -> None:
    """The owner manages everything; a stylist manages only their own data.

    stylist_id None means salon-wide data, which only the owner manages.
    """
    if user.role == UserRole.OWNER or (stylist_id is not None and stylist_id == user.id):
        return
    raise APIError(403, "forbidden", "You can only manage your own data.")


def signup(db: Session, data: UserCreate, caller: User | None) -> User:
    """The first account becomes the owner; after that only the owner can add stylists."""
    has_users = db.scalar(select(User.id).limit(1)) is not None
    if not has_users:
        role = UserRole.OWNER
    elif caller is None:
        raise APIError(401, "not_authenticated", "Only the salon owner can create accounts.")
    elif caller.role != UserRole.OWNER:
        raise APIError(403, "forbidden", "Only the salon owner can create accounts.")
    else:
        role = UserRole.STYLIST

    user = User(
        email=data.email.lower(),
        password_hash=hash_password(data.password),
        display_name=data.display_name,
        role=role,
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if "uq_users_single_owner" in str(exc.orig):
            # Lost a race with another "first" signup.
            raise APIError(409, "owner_exists", "The salon already has an owner.") from None
        raise APIError(409, "email_taken", "An account with this email already exists.") from None
    return user


def authenticate(db: Session, email: str, password: str) -> User:
    user = db.scalar(select(User).where(User.email == email.lower()))
    if not verify_password(password, user.password_hash if user else None):
        raise APIError(401, "invalid_credentials", "Incorrect email or password.")
    return user
