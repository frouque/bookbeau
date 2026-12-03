import uuid

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse


class DomainError(Exception):
    """HTTP-independent application error raised by services."""

    code = "domain_error"

    def __init__(self, message: str, code: str | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.code = code or self.code


class InvalidRequestError(DomainError):
    code = "invalid_request"


class UnauthorizedError(DomainError):
    code = "not_authenticated"


class ForbiddenError(DomainError):
    code = "forbidden"


class NotFoundError(DomainError):
    code = "not_found"


class ConflictError(DomainError):
    code = "conflict"


class PreconditionRequiredError(DomainError):
    code = "precondition_required"


class PreconditionFailedError(DomainError):
    code = "version_mismatch"


class ServiceUnavailableError(DomainError):
    code = "service_unavailable"


def not_found(what: str) -> NotFoundError:
    return NotFoundError(f"{what} not found.")



def register_error_handlers(app: FastAPI) -> None:
    @app.middleware("http")
    async def add_correlation_id(request: Request, call_next):
        supplied = request.headers.get("X-Correlation-ID", "").strip()
        correlation_id = supplied[:128] if supplied else str(uuid.uuid4())
        request.state.correlation_id = correlation_id
        response = await call_next(request)
        response.headers["X-Correlation-ID"] = correlation_id
        return response

    status_by_error = {
        InvalidRequestError: 400,
        UnauthorizedError: 401,
        ForbiddenError: 403,
        NotFoundError: 404,
        ConflictError: 409,
        PreconditionRequiredError: 428,
        PreconditionFailedError: 412,
        ServiceUnavailableError: 503,
    }

    @app.exception_handler(DomainError)
    def handle_domain_error(request: Request, exc: DomainError) -> JSONResponse:
        correlation_id = getattr(request.state, "correlation_id", str(uuid.uuid4()))
        return JSONResponse(
            status_code=status_by_error.get(type(exc), 409),
            content={
                "error": exc.code,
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
