from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from bookbeau.core.security import hash_password
from bookbeau.db.session import SessionLocal
from bookbeau.models.feedback import Feedback
from bookbeau.models.media import Media
from bookbeau.models.reservation import ContactType, Reservation, ReservationStatus
from bookbeau.models.salon import Salon
from bookbeau.models.service import Service, stylist_services
from bookbeau.models.user import User, UserRole
from bookbeau.models.working_hours import WorkingHours

DEMO_PASSWORD = "DemoPass123!"
SALON_NAME = "BookBeau Demo Salon"
SALON_TIMEZONE = ZoneInfo("America/New_York")

DEMO_USERS = (
    ("owner@demo.bookbeau.example.com", "Olivia Bennett", UserRole.OWNER),
    ("ava@demo.bookbeau.example.com", "Ava Morgan", UserRole.STYLIST),
    ("mia@demo.bookbeau.example.com", "Mia Chen", UserRole.STYLIST),
)

DEMO_SERVICES = (
    ("Signature haircut", "A personalized cut, wash, and finish.", 45, 65),
    ("Balayage color", "Dimensional hand-painted color with a gloss.", 120, 185),
    ("Blowout", "A smooth, salon-finished style.", 45, 50),
    ("Classic manicure", "Nail shaping, cuticle care, and polish.", 60, 45),
    ("Event styling", "An occasion-ready style tailored to your look.", 60, 85),
)

STYLIST_SERVICE_NAMES = {
    "owner@demo.bookbeau.example.com": ("Signature haircut", "Blowout", "Event styling"),
    "ava@demo.bookbeau.example.com": ("Signature haircut", "Balayage color", "Blowout"),
    "mia@demo.bookbeau.example.com": ("Classic manicure", "Event styling"),
}

DEMO_FEEDBACK = (
    (
        None,
        "Jordan Lee",
        5,
        "Beautiful salon and a relaxing experience from start to finish.",
    ),
    (None, "Taylor Reed", 5, "Easy to book, welcoming team, and lovely results."),
    (
        "ava@demo.bookbeau.example.com",
        "Casey Park",
        5,
        "Ava listened carefully and the color looks so natural.",
    ),
    (
        "ava@demo.bookbeau.example.com",
        "Riley James",
        5,
        "Best haircut I've had in ages. I'll be back!",
    ),
    ("mia@demo.bookbeau.example.com", "Sam Rivera", 4, "Thoughtful service and a perfect manicure."),
)

DEMO_MEDIA = (
    (
        None,
        "https://images.unsplash.com/photo-1522335789203-aabd1fc54bc9",
        "A bright, welcoming salon space",
    ),
    (
        "ava@demo.bookbeau.example.com",
        "https://images.unsplash.com/photo-1519699047748-de8e457a634e",
        "Soft, dimensional color by Ava",
    ),
    (
        "ava@demo.bookbeau.example.com",
        "https://images.unsplash.com/photo-1595476108010-b4d1f102b1b1",
        "A fresh cut and polished finish",
    ),
    (
        "mia@demo.bookbeau.example.com",
        "https://images.unsplash.com/photo-1604654894610-df63bc536371",
        "Classic manicure by Mia",
    ),
)

def _ensure_salon(db: Session) -> Salon:
    """The demo salon: the demo owner's, or a new one. Other salons are left alone."""
    owner = db.scalar(select(User).where(User.email == DEMO_USERS[0][0]))
    if owner is not None:
        return db.get(Salon, owner.salon_id)
    salon = Salon(name=SALON_NAME, timezone=SALON_TIMEZONE.key, deposit_percent=0)
    db.add(salon)
    db.flush()
    return salon


def _ensure_users(db: Session, salon: Salon) -> dict[str, User]:
    users = {
        user.email: user
        for user in db.scalars(
            select(User).where(User.email.in_([email for email, _, _ in DEMO_USERS]))
        )
    }

    for email, display_name, role in DEMO_USERS:
        user = users.get(email)
        if user is None:
            user = User(
                salon_id=salon.id,
                email=email,
                password_hash=hash_password(DEMO_PASSWORD),
                display_name=display_name,
                role=role,
            )
            db.add(user)
            users[email] = user
        elif (
            user.display_name != display_name or user.role != role or user.salon_id != salon.id
        ):
            raise RuntimeError(f"Existing account {email} does not match the demo seed.")

    db.flush()
    return users

def _ensure_services(db: Session, salon: Salon) -> dict[str, Service]:
    services = {
        service.name: service
        for service in db.scalars(
            select(Service).where(
                Service.salon_id == salon.id,
                Service.name.in_([name for name, *_ in DEMO_SERVICES]),
            )
        )
    }
    for name, description, duration, price in DEMO_SERVICES:
        if name not in services:
            service = Service(
                salon_id=salon.id,
                name=name,
                description=description,
                duration_minutes=duration,
                price=price,
            )
            db.add(service)
            services[name] = service
    db.flush()
    return services

def _ensure_stylist_services(
    db: Session, users: dict[str, User], services: dict[str, Service]
) -> None:
    for email, service_names in STYLIST_SERVICE_NAMES.items():
        stylist = users[email]
        for name in service_names:
            service = services[name]
            exists = db.execute(
                select(stylist_services.c.stylist_id).where(
                    stylist_services.c.stylist_id == stylist.id,
                    stylist_services.c.service_id == service.id,
                )
            ).first()
            if exists is None:
                db.execute(
                    stylist_services.insert().values(
                        stylist_id=stylist.id, service_id=service.id
                    )
                )

def _ensure_working_hours(db: Session, users: dict[str, User]) -> None:
    for user in users.values():
        existing = {
            (hours.weekday, hours.start_time, hours.end_time)
            for hours in db.scalars(
                select(WorkingHours).where(WorkingHours.stylist_id == user.id)
            )
        }
        for weekday in range(5):
            hours = (weekday, time(9), time(17))
            if hours not in existing:
                db.add(
                    WorkingHours(
                        stylist_id=user.id,
                        weekday=hours[0],
                        start_time=hours[1],
                        end_time=hours[2],
                    )
                )

def _ensure_feedback(db: Session, salon: Salon, users: dict[str, User]) -> None:
    existing = {
        (feedback.stylist_id, feedback.author_name, feedback.rating, feedback.comment)
        for feedback in db.scalars(select(Feedback).where(Feedback.salon_id == salon.id))
    }
    for email, author_name, rating, comment in DEMO_FEEDBACK:
        stylist_id = users[email].id if email is not None else None
        key = (stylist_id, author_name, rating, comment)
        if key not in existing:
            db.add(
                Feedback(
                    salon_id=salon.id,
                    stylist_id=stylist_id,
                    author_name=author_name,
                    rating=rating,
                    comment=comment,
                )
            )

def _ensure_media(db: Session, salon: Salon, users: dict[str, User]) -> None:
    existing = {
        (media.stylist_id, media.url)
        for media in db.scalars(select(Media).where(Media.salon_id == salon.id))
    }
    for email, url, caption in DEMO_MEDIA:
        stylist_id = users[email].id if email is not None else None
        if (stylist_id, url) not in existing:
            db.add(Media(salon_id=salon.id, stylist_id=stylist_id, url=url, caption=caption))

def _next_weekday(days_ahead: int) -> date:
    target = datetime.now(SALON_TIMEZONE).date() + timedelta(days=days_ahead)
    while target.weekday() >= 5:
        target += timedelta(days=1)
    return target

def _ensure_reservations(
    db: Session, salon: Salon, users: dict[str, User], services: dict[str, Service]
) -> None:
    existing_keys = set(
        db.scalars(
            select(Reservation.idempotency_key).where(
                Reservation.idempotency_key.like("demo-seed:%")
            )
        )
    )
    bookings = (
        ("ava", "Signature haircut", "Jamie Parker", 2, time(10)),
        ("mia", "Classic manicure", "Morgan Blake", 3, time(11)),
        ("ava", "Balayage color", "Taylor Kim", 4, time(13)),
        ("owner", "Blowout", "Alex Brooks", 5, time(14)),
    )
    account_emails = {
        "owner": "owner@demo.bookbeau.example.com",
        "ava": "ava@demo.bookbeau.example.com",
        "mia": "mia@demo.bookbeau.example.com",
    }

    for index, (stylist_label, service_name, customer, days_ahead, start) in enumerate(
        bookings, start=1
    ):
        key = f"demo-seed:reservation-{index}"
        if key in existing_keys:
            continue
        start_time = datetime.combine(_next_weekday(days_ahead), start, tzinfo=SALON_TIMEZONE)
        db.add(
            Reservation(
                salon_id=salon.id,
                stylist_id=users[account_emails[stylist_label]].id,
                service_id=services[service_name].id,
                customer_name=customer,
                contact_type=ContactType.PHONE,
                contact_value=f"+155501010{index:02d}",
                start_time=start_time,
                end_time=start_time + timedelta(minutes=services[service_name].duration_minutes),
                status=ReservationStatus.CONFIRMED,
                idempotency_key=key,
                # Seeded rows weren't created through POST /reservations.
                request_hash=key,
                verification_attempts=0,
                version=1,
            )
        )

def seed_demo_data(db: Session) -> None:
    """Insert realistic, repeatable demo records in their own salon, without
    replacing existing data."""
    salon = _ensure_salon(db)
    users = _ensure_users(db, salon)
    services = _ensure_services(db, salon)
    _ensure_stylist_services(db, users, services)
    _ensure_working_hours(db, users)
    _ensure_feedback(db, salon, users)
    _ensure_media(db, salon, users)
    _ensure_reservations(db, salon, users, services)

def main() -> None:
    with SessionLocal.begin() as db:
        seed_demo_data(db)
    print("Demo data is ready. Sign in with an account listed in README.md.")

if __name__ == "__main__":
    main()
