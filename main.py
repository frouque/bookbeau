from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from bookbeau.api.v1.router import api_router
from bookbeau.core.config import settings
from bookbeau.core.errors import register_error_handlers


app = FastAPI(
    title="Bookbeau API",
    version="0.1.0",
    description="API for beauty salon booking, shared by many salons.",
)

# Each salon's frontend is served from its own origin and calls this one API.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)

register_error_handlers(app, settings.max_request_body_bytes)
app.include_router(api_router)


@app.get("/", tags=["Health"])
def read_root() -> dict[str, str]:
    return {"message": "Bookbeau API is running!"}
