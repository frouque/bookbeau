from sqlalchemy import select
from sqlalchemy.orm import Session

from bookbeau.core.errors import not_found
from bookbeau.models.media import Media
from bookbeau.models.user import User
from bookbeau.schemas.media import MediaCreate, MediaUpdate
from bookbeau.services.users import ensure_can_manage, ensure_stylist_exists


def list_media(db: Session, stylist_id: int | None = None) -> list[Media]:
    query = select(Media).order_by(Media.id)
    if stylist_id is not None:
        query = query.where(Media.stylist_id == stylist_id)
    return list(db.scalars(query))


def create_media(db: Session, user: User, data: MediaCreate) -> Media:
    ensure_can_manage(user, data.stylist_id)
    if data.stylist_id is not None:
        ensure_stylist_exists(db, data.stylist_id)
    media = Media(stylist_id=data.stylist_id, url=str(data.url), caption=data.caption)
    db.add(media)
    db.commit()
    return media


def _get_managed_media(db: Session, user: User, media_id: int) -> Media:
    media = db.get(Media, media_id)
    if media is None:
        raise not_found("Media post")
    ensure_can_manage(user, media.stylist_id)
    return media


def update_media(db: Session, user: User, media_id: int, data: MediaUpdate) -> Media:
    media = _get_managed_media(db, user, media_id)
    media.url = str(data.url)
    media.caption = data.caption
    db.commit()
    return media


def delete_media(db: Session, user: User, media_id: int) -> None:
    db.delete(_get_managed_media(db, user, media_id))
    db.commit()
