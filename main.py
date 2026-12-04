from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from bookbeau.api.v1.router import api_router
from bookbeau.core.config import settings
from bookbeau.core.errors import register_error_handlers
from bookbeau.core.logging import configure_json_logging
from bookbeau.db.session import engine


configure_json_logging()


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
    # Browsers hide other response headers from the salon website.
    expose_headers=["X-Correlation-ID"],
)

register_error_handlers(app, settings.max_request_body_bytes)
app.include_router(api_router)


@app.get("/", tags=["Health"])
def read_root() -> dict[str, str]:
    return {"message": "Bookbeau API is running!"}


@app.get(
    "/ready",
    tags=["Health"],
    summary="Database Readiness",
    responses={
        503: {
            "description": "Database unavailable",
            "content": {
                "application/json": {
                    "schema": {
                        "type": "object",
                        "properties": {
                            "status": {"type": "string"},
                            "database": {"type": "string"},
                        },
                    }
                }
            },
        }
    },
)
def readiness() -> dict[str, str]:
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except Exception:
        from fastapi.responses import JSONResponse

        return JSONResponse(
            status_code=503,
            content={"status": "not ready", "database": "unavailable"},
        )
    return {"status": "ready", "database": "available"}
