from fastapi import APIRouter

from bookbeau.api.v1.endpoints.feedback import router as feedback_router
from bookbeau.api.v1.endpoints.media import router as media_router
from bookbeau.api.v1.endpoints.reservations import router as reservations_router
from bookbeau.api.v1.endpoints.salons import router as salons_router
from bookbeau.api.v1.endpoints.services import router as services_router
from bookbeau.api.v1.endpoints.users import router as users_router
from bookbeau.api.v1.endpoints.webhooks import router as webhooks_router
from bookbeau.api.v1.endpoints.working_hours import router as working_hours_router

api_router = APIRouter()
api_router.include_router(salons_router)
api_router.include_router(users_router)
api_router.include_router(services_router)
api_router.include_router(working_hours_router)
api_router.include_router(feedback_router)
api_router.include_router(media_router)
api_router.include_router(reservations_router)
api_router.include_router(webhooks_router)
