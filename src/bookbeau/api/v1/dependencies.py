from typing import Annotated

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from bookbeau.core.errors import ForbiddenError, UnauthorizedError
from bookbeau.core.security import decode_access_token
from bookbeau.db.session import get_db
from bookbeau.models.user import User, UserRole

DbSession = Annotated[Session, Depends(get_db)]

# auto_error=False so a missing token reaches our own error format.
_bearer = HTTPBearer(auto_error=False)
BearerCredentials = Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)]


def _invalid_token() -> UnauthorizedError:
    return UnauthorizedError("The access token is invalid or has expired.", "invalid_token")


def get_optional_user(db: DbSession, credentials: BearerCredentials) -> User | None:
    """The caller if a token was sent, None if not. A bad token is still rejected."""
    if credentials is None:
        return None
    user_id = decode_access_token(credentials.credentials)
    user = db.get(User, user_id) if user_id is not None else None
    if user is None:
        raise _invalid_token()
    return user


def get_current_user(user: Annotated[User | None, Depends(get_optional_user)]) -> User:
    if user is None:
        raise UnauthorizedError("A bearer token is required.")
    return user


def require_owner(user: Annotated[User, Depends(get_current_user)]) -> User:
    if user.role != UserRole.OWNER:
        raise ForbiddenError("Only the salon owner can do this.")
    return user


OptionalUser = Annotated[User | None, Depends(get_optional_user)]
CurrentUser = Annotated[User, Depends(get_current_user)]
OwnerUser = Annotated[User, Depends(require_owner)]
