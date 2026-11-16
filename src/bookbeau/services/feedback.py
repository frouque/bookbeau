from sqlalchemy import select
from sqlalchemy.orm import Session

from bookbeau.core.errors import not_found
from bookbeau.models.feedback import Feedback
from bookbeau.models.user import User
from bookbeau.schemas.feedback import FeedbackCreate, FeedbackUpdate
from bookbeau.services.users import ensure_can_manage, ensure_stylist_exists


def list_feedback(db: Session, stylist_id: int | None = None) -> list[Feedback]:
    query = select(Feedback).order_by(Feedback.id)
    if stylist_id is not None:
        query = query.where(Feedback.stylist_id == stylist_id)
    return list(db.scalars(query))


def create_feedback(db: Session, data: FeedbackCreate) -> Feedback:
    if data.stylist_id is not None:
        ensure_stylist_exists(db, data.stylist_id)
    feedback = Feedback(**data.model_dump(by_alias=False))
    db.add(feedback)
    db.commit()
    return feedback


def _get_managed_feedback(db: Session, user: User, feedback_id: int) -> Feedback:
    feedback = db.get(Feedback, feedback_id)
    if feedback is None:
        raise not_found("Feedback")
    # Only the owner and the stylist the feedback is about may moderate it.
    ensure_can_manage(user, feedback.stylist_id)
    return feedback


def update_feedback(db: Session, user: User, feedback_id: int, data: FeedbackUpdate) -> Feedback:
    feedback = _get_managed_feedback(db, user, feedback_id)
    for field, value in data.model_dump(by_alias=False).items():
        setattr(feedback, field, value)
    db.commit()
    return feedback


def delete_feedback(db: Session, user: User, feedback_id: int) -> None:
    db.delete(_get_managed_feedback(db, user, feedback_id))
    db.commit()
