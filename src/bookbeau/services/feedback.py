from sqlalchemy import select
from sqlalchemy.orm import Session

from bookbeau.core.errors import not_found
from bookbeau.models.feedback import Feedback
from bookbeau.models.user import User
from bookbeau.schemas.feedback import FeedbackCreate, FeedbackUpdate
from bookbeau.services.users import ensure_can_manage, ensure_stylist_exists


def list_feedback(db: Session, salon_id: int, stylist_id: int | None = None) -> list[Feedback]:
    query = select(Feedback).where(Feedback.salon_id == salon_id).order_by(Feedback.id)
    if stylist_id is not None:
        query = query.where(Feedback.stylist_id == stylist_id)
    return list(db.scalars(query))


def create_feedback(db: Session, salon_id: int, data: FeedbackCreate) -> Feedback:
    if data.stylist_id is not None:
        ensure_stylist_exists(db, salon_id, data.stylist_id)
    feedback = Feedback(salon_id=salon_id, **data.model_dump(by_alias=False))
    db.add(feedback)
    db.commit()
    return feedback


def _get_managed_feedback(db: Session, user: User, feedback_id: int) -> Feedback:
    feedback = db.get(Feedback, feedback_id)
    # Another salon's feedback is reported as not found.
    if feedback is None or feedback.salon_id != user.salon_id:
        raise not_found("Feedback")
    # Only the owner and the stylist the feedback is about may moderate it.
    ensure_can_manage(user, feedback.salon_id, feedback.stylist_id)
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
