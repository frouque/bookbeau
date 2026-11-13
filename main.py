from fastapi import FastAPI

from bookbeau.api.v1.router import api_router
from bookbeau.core.errors import register_error_handlers


app = FastAPI(
    title="Bookbeau API",
    version="0.1.0",
    description="API for a beauty salon booking application.",
)

register_error_handlers(app)
app.include_router(api_router)


@app.get("/", tags=["Health"])
def read_root() -> dict[str, str]:
    return {"message": "Bookbeau API is running!"}
