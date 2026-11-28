from fastapi import APIRouter, status

from bookbeau.api.v1.dependencies import CurrentUser, DbSession
from bookbeau.models.media import Media
from bookbeau.schemas.media import MediaCreate, MediaRead, MediaUpdate
from bookbeau.services import media as media_service
from bookbeau.services.salons import get_salon
from bookbeau.services.users import get_user

router = APIRouter(tags=["Media"])


@router.get(
    "/salons/{salon_id}/media", response_model=list[MediaRead], summary="List a salon's media posts"
)
def list_media(salon_id: int, db: DbSession) -> list[Media]:
    get_salon(db, salon_id)
    return media_service.list_media(db, salon_id)


@router.get(
    "/stylists/{stylist_id}/media",
    response_model=list[MediaRead],
    summary="List one stylist's media posts",
)
def list_stylist_media(stylist_id: int, db: DbSession) -> list[Media]:
    stylist = get_user(db, stylist_id)
    return media_service.list_media(db, stylist.salon_id, stylist_id)


@router.post(
    "/media",
    response_model=MediaRead,
    status_code=status.HTTP_201_CREATED,
    summary="Create a media post in the caller's salon (stylists for themselves; owner for anyone or salon-wide)",
)
def create_media(data: MediaCreate, db: DbSession, user: CurrentUser) -> Media:
    return media_service.create_media(db, user, data)


@router.put(
    "/media/{media_id}",
    response_model=MediaRead,
    summary="Update a media post (its stylist or owner)",
)
def update_media(media_id: int, data: MediaUpdate, db: DbSession, user: CurrentUser) -> Media:
    return media_service.update_media(db, user, media_id, data)


@router.delete(
    "/media/{media_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a media post (its stylist or owner)",
)
def delete_media(media_id: int, db: DbSession, user: CurrentUser) -> None:
    media_service.delete_media(db, user, media_id)
