from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from bookbeau.core.errors import InvalidRequestError
from bookbeau.models.user import User
from bookbeau.models.working_hours import WorkingHours
from bookbeau.schemas.working_hours import WorkingHoursBlock
from bookbeau.services.users import ensure_can_manage, get_user


def list_working_hours(db: Session, stylist_id: int) -> list[WorkingHours]:
    return list(
        db.scalars(
            select(WorkingHours)
            .where(WorkingHours.stylist_id == stylist_id)
            .order_by(WorkingHours.weekday, WorkingHours.start_time)
        )
    )


def set_working_hours(
    db: Session, user: User, stylist_id: int, blocks: list[WorkingHoursBlock]
) -> list[WorkingHours]:
    stylist = get_user(db, stylist_id)
    ensure_can_manage(user, stylist.salon_id, stylist_id)
    ordered = sorted(blocks, key=lambda b: (b.weekday, b.start_time))
    for prev, cur in zip(ordered, ordered[1:]):
        if cur.weekday == prev.weekday and cur.start_time < prev.end_time:
            raise InvalidRequestError(
                f"Working hours overlap on weekday {cur.weekday}."
            )

    db.execute(delete(WorkingHours).where(WorkingHours.stylist_id == stylist_id))
    db.add_all(
        WorkingHours(stylist_id=stylist_id, **b.model_dump(by_alias=False)) for b in ordered
    )
    db.commit()
    return list_working_hours(db, stylist_id)
