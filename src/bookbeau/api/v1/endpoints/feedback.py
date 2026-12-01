from fastapi import APIRouter, status

from bookbeau.api.v1.dependencies import CurrentUser, DbSession
from bookbeau.models.feedback import Feedback
from bookbeau.schemas.feedback import FeedbackCreate, FeedbackRead, FeedbackUpdate
from bookbeau.services import feedback as feedback_service
from bookbeau.services.salons import get_salon
from bookbeau.services.users import get_user

router = APIRouter(tags=["Feedback"])


@router.get(
    "/salons/{salon_id}/feedback",
    response_model=list[FeedbackRead],
    summary="List a salon's feedback (about the salon and every stylist)",
)
def list_feedback(salon_id: int, db: DbSession) -> list[Feedback]:
    get_salon(db, salon_id)
    return feedback_service.list_feedback(db, salon_id)


@router.get(
    "/stylists/{stylist_id}/feedback",
    response_model=list[FeedbackRead],
    summary="List feedback about one stylist",
)
def list_stylist_feedback(stylist_id: int, db: DbSession) -> list[Feedback]:
    stylist = get_user(db, stylist_id)
    return feedback_service.list_feedback(db, stylist.salon_id, stylist_id)


@router.post(
    "/salons/{salon_id}/feedback",
    response_model=FeedbackRead,
    status_code=status.HTTP_201_CREATED,
    summary="Leave feedback about the salon or one of its stylists (no account needed)",
)
def create_feedback(salon_id: int, data: FeedbackCreate, db: DbSession) -> Feedback:
    get_salon(db, salon_id)
    return feedback_service.create_feedback(db, salon_id, data)


@router.put(
    "/feedback/{feedback_id}",
    response_model=FeedbackRead,
    summary="Edit feedback (owner, or the stylist it is about)",
)
def update_feedback(
    feedback_id: int, data: FeedbackUpdate, db: DbSession, user: CurrentUser
) -> Feedback:
    return feedback_service.update_feedback(db, user, feedback_id, data)


@router.delete(
    "/feedback/{feedback_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete feedback (owner, or the stylist it is about)",
)
def delete_feedback(feedback_id: int, db: DbSession, user: CurrentUser) -> None:
    feedback_service.delete_feedback(db, user, feedback_id)
