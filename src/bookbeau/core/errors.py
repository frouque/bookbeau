import uuid

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse


class APIError(Exception):
    """An error returned to the caller as {"error": ..., "message": ...}."""

    def __init__(self, status_code: int, error: str, message: str) -> None:
        self.status_code = status_code
        self.error = error
        self.message = message


def not_found(what: str) -> APIError:
    return APIError(404, "not_found", f"{what} not found.")


def register_error_handlers(app: FastAPI) -> None:
    @app.middleware("http")
    async def add_correlation_id(request: Request, call_next):
        supplied = request.headers.get("X-Correlation-ID", "").strip()
        correlation_id = supplied[:128] if supplied else str(uuid.uuid4())
        request.state.correlation_id = correlation_id
        response = await call_next(request)
        response.headers["X-Correlation-ID"] = correlation_id
        return response

    @app.exception_handler(APIError)
    def handle_api_error(request: Request, exc: APIError) -> JSONResponse:
        correlation_id = getattr(request.state, "correlation_id", str(uuid.uuid4()))
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "error": exc.error,
                "message": exc.message,
                "correlationId": correlation_id,
            },
        )

    @app.exception_handler(RequestValidationError)
    def handle_validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        errors = exc.errors()
        first = errors[0]
        field = ".".join(str(part) for part in first["loc"] if part != "body")
        correlation_id = getattr(request.state, "correlation_id", str(uuid.uuid4()))
        return JSONResponse(
            status_code=400,
            content={
                "error": "invalid_request",
                "message": f"{field}: {first['msg']}" if field else first["msg"],
                "correlationId": correlation_id,
                "details": [{"loc": e["loc"], "msg": e["msg"]} for e in errors],
            },
        )
