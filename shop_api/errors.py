"""Errors.

FastAPI already answers in JSON: ``{"detail": ...}``. This module adds the
cases FastAPI cannot know about.
"""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from psycopg import errors as pg_errors
from sqlalchemy.exc import IntegrityError

from .schemas import Message

# For the OpenAPI documentation: which errors an endpoint can answer with.
NOT_FOUND: dict[int | str, dict[str, Any]] = {404: {"model": Message}}
CONFLICT: dict[int | str, dict[str, Any]] = {409: {"model": Message}}


def not_found(what: str) -> HTTPException:
    return HTTPException(status_code=404, detail=f"{what} not found.")


def conflict(message: str) -> HTTPException:
    return HTTPException(status_code=409, detail=message)


def unprocessable(field: str, message: str) -> HTTPException:
    """A 422 in the same shape as FastAPI's own validation errors."""
    detail = [{"type": "value_error", "loc": ["body", field], "msg": message}]
    return HTTPException(status_code=422, detail=detail)


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(IntegrityError)
    def handle_integrity_error(request: Request, exc: IntegrityError) -> JSONResponse:
        """A database constraint said no: translate it into 409 Conflict.

        ``exc.orig`` is the original psycopg exception; PostgreSQL tells us
        exactly which kind of constraint was violated. The failed transaction
        is rolled back when the session of this request is closed.
        """
        if isinstance(exc.orig, pg_errors.UniqueViolation):
            message = "A record with this value already exists."
        elif isinstance(exc.orig, pg_errors.ForeignKeyViolation):
            message = "This record is still referenced by other records."
        else:
            message = "The change conflicts with a database constraint."
        # e.g. 'Key (name)=(Widget) already exists.'
        pg_detail = exc.orig.diag.message_detail
        if pg_detail:
            message = f"{message} {pg_detail}"
        return JSONResponse(status_code=409, content={"detail": message})
