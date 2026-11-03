from fastapi import APIRouter

from bookbeau.api.v1.endpoints.services import router as services_router

api_router = APIRouter()
api_router.include_router(services_router)
