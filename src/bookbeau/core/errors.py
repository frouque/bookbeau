import logging
import uuid

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from bookbeau.core.logging import correlation_id as correlation_id_context


logger = logging.getLogger(__name__)


class RequestSizeLimitMiddleware:
    def __init__(self, app, max_body_bytes: int) -> None:
        self.app = app
        self.max_body_bytes = max_body_bytes

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http" or scope["method"] not in {"POST", "PUT", "PATCH"}:
            await self.app(scope, receive, send)
            return

        headers = dict(scope.get("headers", []))
        content_length = headers.get(b"content-length")
        if content_length:
            try:
                if int(content_length) > self.max_body_bytes:
                    await self._send_too_large(scope, send)
                    return
            except ValueError:
                await self._send_too_large(scope, send)
                return

        body_size = 0

        async def limited_receive():
            nonlocal body_size
            message = await receive()
            if message["type"] == "http.request":
                body_size += len(message.get("body", b""))
                if body_size > self.max_body_bytes:
                    await self._send_too_large(scope, send)
                    return {"type": "http.disconnect"}
            return message

        await self.app(scope, limited_receive, send)

    async def _send_too_large(self, scope, send) -> None:
        correlation_id = self._correlation_id(scope)
        body = (
            b'{"error":"request_too_large","message":"Request body exceeds the maximum allowed size.",'
            b'"correlationId":"' + correlation_id.encode("ascii", "replace") + b'"}'
        )
        await send(
            {
                "type": "http.response.start",
                "status": 413,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"content-length", str(len(body)).encode()),
                    (b"x-correlation-id", correlation_id.encode("ascii", "replace")),
                ],
            }
        )
        await send({"type": "http.response.body", "body": body})

    @staticmethod
    def _correlation_id(scope) -> str:
        headers = dict(scope.get("headers", []))
        supplied = headers.get(b"x-correlation-id")
        if supplied:
            return supplied.decode("ascii", "replace").strip()[:128] or str(uuid.uuid4())
        return str(uuid.uuid4())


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



def register_error_handlers(app: FastAPI, max_request_body_bytes: int) -> None:
    app.add_middleware(RequestSizeLimitMiddleware, max_body_bytes=max_request_body_bytes)

    @app.middleware("http")
    async def add_correlation_id(request: Request, call_next):
        supplied = request.headers.get("X-Correlation-ID", "").strip()
        correlation_id = supplied[:128] if supplied else str(uuid.uuid4())
        request.state.correlation_id = correlation_id
        token = correlation_id_context.set(correlation_id)
        try:
            response = await call_next(request)
            response.headers["X-Correlation-ID"] = correlation_id
            return response
        finally:
            correlation_id_context.reset(token)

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

    @app.exception_handler(Exception)
    async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        correlation_id = getattr(request.state, "correlation_id", str(uuid.uuid4()))
        logger.exception(
            "Unhandled exception",
            extra={"correlation_id": correlation_id, "path": request.url.path},
        )
        return JSONResponse(
            status_code=500,
            content={
                "error": "internal_server_error",
                "message": "An unexpected error occurred.",
                "correlationId": correlation_id,
            },
        )
