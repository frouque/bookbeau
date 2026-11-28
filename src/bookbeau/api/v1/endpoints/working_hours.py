from fastapi import APIRouter

from bookbeau.api.v1.dependencies import CurrentUser, DbSession
from bookbeau.models.working_hours import WorkingHours
from bookbeau.schemas.working_hours import WorkingHoursBlock
from bookbeau.services import working_hours as hours_service
from bookbeau.services.users import ensure_can_manage, get_user

router = APIRouter(tags=["Working hours"])


@router.get(
    "/stylists/{stylist_id}/working-hours",
    response_model=list[WorkingHoursBlock],
    summary="Get a stylist's weekly working hours",
)
def list_working_hours(stylist_id: int, db: DbSession) -> list[WorkingHours]:
    get_user(db, stylist_id)
    return hours_service.list_working_hours(db, stylist_id)


@router.put(
    "/stylists/{stylist_id}/working-hours",
    response_model=list[WorkingHoursBlock],
    summary="Replace a stylist's weekly working hours (that stylist or owner)",
    description="Send the complete schedule; blocks on the same weekday must not overlap.",
)
def set_working_hours(
    stylist_id: int, blocks: list[WorkingHoursBlock], db: DbSession, user: CurrentUser
) -> list[WorkingHours]:
    stylist = get_user(db, stylist_id)
    ensure_can_manage(user, stylist.salon_id, stylist_id)
    return hours_service.set_working_hours(db, stylist_id, blocks)
