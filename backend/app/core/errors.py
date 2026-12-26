"""Consistent error envelope for every failure response."""

from __future__ import annotations

import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.text import field_problem, lang_from, localise_error

logger = logging.getLogger("dahema.errors")


def request_id_of(request: Request) -> str:
    return getattr(request.state, "request_id", "") or request.headers.get("x-request-id", "")


def error_body(
    code: str, message: str, request_id: str, details: Any = None
) -> dict[str, Any]:
    error: dict[str, Any] = {"code": code, "message": message, "request_id": request_id}
    if details is not None:
        error["details"] = details
    return {"error": error}


async def http_exception_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    # The message is shown to the reader, so it follows the language of the
    # page. The envelope keeps its shape: code, message, request_id (BUG-QA-004).
    lang = lang_from(request.cookies)
    detail = exc.detail
    # A handler may raise with {"code", "message"} when the reason is more
    # specific than the status. Printing that dict put a Python repr on screen
    # (review item 4), so the message is taken out of it and the code is kept.
    code = f"http_{exc.status_code}"
    details = None
    if isinstance(detail, dict):
        message = str(detail.get("message") or detail.get("detail") or exc.status_code)
        if isinstance(detail.get("code"), str):
            code = detail["code"]
        details = {k: v for k, v in detail.items() if k not in ("code", "message")} or None
    elif isinstance(detail, str):
        message = detail
    else:
        message = str(detail)
    return JSONResponse(
        status_code=exc.status_code,
        content=error_body(code, localise_error(message, lang), request_id_of(request), details),
        headers=getattr(exc, "headers", None),
    )


async def validation_exception_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    lang = lang_from(request.cookies)
    errors = exc.errors()
    details = [
        {
            "loc": list(err.get("loc", ())),
            "msg": localise_error(err.get("msg"), lang),
            "type": err.get("type"),
        }
        for err in errors
    ]
    # Name the field that failed and the rule it broke. The generic sentence
    # told a reader nothing: a negative number of months, an interval of zero
    # hours and a budget of zero all answered "Request validation failed"
    # (sweep items 6 and 10).
    message = localise_error("Request validation failed", lang)
    if errors:
        named = field_problem(errors[0], lang)
        if named and len({str(err.get("loc")) for err in errors}) == 1:
            message = named
    return JSONResponse(
        status_code=422,
        content=error_body("validation_error", message, request_id_of(request), details),
    )


async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    request_id = request_id_of(request)
    logger.exception(
        "unhandled_exception",
        extra={"request_id": request_id, "path": request.url.path, "method": request.method},
    )
    return JSONResponse(
        status_code=500,
        content=error_body("internal_error", "Unexpected server error", request_id),
    )


def register_exception_handlers(app: FastAPI) -> None:
    app.add_exception_handler(StarletteHTTPException, http_exception_handler)
    app.add_exception_handler(RequestValidationError, validation_exception_handler)
    app.add_exception_handler(Exception, unhandled_exception_handler)
