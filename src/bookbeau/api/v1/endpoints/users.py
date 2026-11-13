from fastapi import APIRouter, status

from bookbeau.api.v1.dependencies import DbSession, OptionalUser
from bookbeau.core.security import create_access_token
from bookbeau.models.user import User
from bookbeau.schemas.user import AuthResponse, UserCreate, UserLogin, UserPublic, UserRead
from bookbeau.services import users as user_service

router = APIRouter(prefix="/users", tags=["Users"])


def _auth_response(user: User) -> AuthResponse:
    return AuthResponse(
        access_token=create_access_token(user.id), user=UserRead.model_validate(user)
    )


@router.post(
    "/signup",
    response_model=AuthResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create an account",
    description=(
        "The first account ever created becomes the salon owner and needs no token. "
        "After that, only the owner (with their token) can create stylist accounts."
    ),
)
def signup(data: UserCreate, db: DbSession, caller: OptionalUser) -> AuthResponse:
    return _auth_response(user_service.signup(db, data, caller))


@router.post("/login", response_model=AuthResponse, summary="Log in and get a token")
def login(data: UserLogin, db: DbSession) -> AuthResponse:
    return _auth_response(user_service.authenticate(db, data.email, data.password))


@router.get("", response_model=list[UserPublic], summary="List staff accounts")
def list_users(db: DbSession) -> list[User]:
    return user_service.list_users(db)


@router.get("/{user_id}", response_model=UserPublic, summary="Get a staff account")
def get_user(user_id: int, db: DbSession) -> User:
    return user_service.get_user(db, user_id)
