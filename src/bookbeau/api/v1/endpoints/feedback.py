from fastapi import APIRouter, status

from bookbeau.api.v1.dependencies import CurrentUser, DbSession
from bookbeau.models.feedback import Feedback
from bookbeau.schemas.feedback import FeedbackCreate, FeedbackRead, FeedbackUpdate
from bookbeau.services import feedback as feedback_service
from bookbeau.services.users import get_user

router = APIRouter(tags=["Feedback"])


@router.get(
    "/feedback",
    response_model=list[FeedbackRead],
    summary="List all feedback (about the salon and every stylist)",
)
def list_feedback(db: DbSession) -> list[Feedback]:
    return feedback_service.list_feedback(db)


@router.get(
    "/stylists/{stylist_id}/feedback",
    response_model=list[FeedbackRead],
    summary="List feedback about one stylist",
)
def list_stylist_feedback(stylist_id: int, db: DbSession) -> list[Feedback]:
    get_user(db, stylist_id)
    return feedback_service.list_feedback(db, stylist_id)


@router.post(
    "/feedback",
    response_model=FeedbackRead,
    status_code=status.HTTP_201_CREATED,
    summary="Leave feedback about the salon or a stylist (no account needed)",
)
def create_feedback(data: FeedbackCreate, db: DbSession) -> Feedback:
    return feedback_service.create_feedback(db, data)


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
