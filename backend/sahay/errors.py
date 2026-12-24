"""Typed application errors and their public HTTP mapping."""

from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from .store.cursor import CursorError

log = logging.getLogger("sahay.api")


class SahayError(Exception):
    status_code = 500
    public_message = "Service error."

    def __init__(self, message: str | None = None) -> None:
        super().__init__(message or self.public_message)
        self.public_message = message or type(self).public_message


class AuthError(SahayError):
    status_code, public_message = 401, "Authentication required."


class ConsentError(SahayError):
    status_code, public_message = 403, "Consent is required."


class BusyError(SahayError):
    status_code, public_message = 409, "The service is busy."


class BudgetError(SahayError):
    status_code, public_message = 429, "Request budget exceeded."


class UpstreamError(SahayError):
    status_code, public_message = 502, "An upstream service is unavailable."


class ValidationError(SahayError):
    status_code, public_message = 422, "Request is invalid."


async def _sahay_error(_request: Request, exc: SahayError) -> JSONResponse:
    return JSONResponse({"detail": exc.public_message}, status_code=exc.status_code)


async def _unknown_error(_request: Request, exc: Exception) -> JSONResponse:
    log.error("unhandled request error: %s", type(exc).__name__)
    return JSONResponse({"detail": "Internal server error."}, status_code=500)


async def _cursor_error(_request: Request, _exc: Exception) -> JSONResponse:
    return JSONResponse({"detail": "Invalid pagination cursor."}, status_code=422)


async def _invalid_request(_request: Request, exc: RequestValidationError) -> JSONResponse:
    """Say which field is wrong. Never send back what was typed: it can be a key or a health detail."""
    detail = [{k: v for k, v in error.items() if k in ("type", "loc", "msg")} for error in exc.errors()]
    return JSONResponse({"detail": jsonable_encoder(detail)}, status_code=422)


def install_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(CursorError, _cursor_error)
    app.add_exception_handler(SahayError, _sahay_error)  # type: ignore[arg-type]  # narrower exception type
    app.add_exception_handler(RequestValidationError, _invalid_request)  # type: ignore[arg-type]
    app.add_exception_handler(Exception, _unknown_error)
