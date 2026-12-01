from fastapi import APIRouter, status

from bookbeau.api.v1.dependencies import DbSession, OwnerUser
from bookbeau.core.security import create_access_token
from bookbeau.models.user import User
from bookbeau.schemas.user import AuthResponse, UserCreate, UserLogin, UserPublic, UserRead
from bookbeau.services import users as user_service
from bookbeau.services.salons import get_salon

router = APIRouter(tags=["Users"])


def _auth_response(user: User) -> AuthResponse:
    return AuthResponse(
        access_token=create_access_token(user.id), user=UserRead.model_validate(user)
    )


@router.post(
    "/users/signup",
    response_model=AuthResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a stylist account (owner)",
    description=(
        "The owner adds a stylist to their own salon. "
        "Owner accounts are created together with their salon by POST /salons."
    ),
)
def signup(data: UserCreate, db: DbSession, owner: OwnerUser) -> AuthResponse:
    return _auth_response(user_service.signup(db, data, owner))


@router.post("/users/login", response_model=AuthResponse, summary="Log in and get a token")
def login(data: UserLogin, db: DbSession) -> AuthResponse:
    return _auth_response(user_service.authenticate(db, data.email, data.password))


@router.get(
    "/salons/{salon_id}/users", response_model=list[UserPublic], summary="List a salon's staff"
)
def list_users(salon_id: int, db: DbSession) -> list[User]:
    get_salon(db, salon_id)
    return user_service.list_users(db, salon_id)


@router.get("/users/{user_id}", response_model=UserPublic, summary="Get a staff account")
def get_user(user_id: int, db: DbSession) -> User:
    return user_service.get_user(db, user_id)
