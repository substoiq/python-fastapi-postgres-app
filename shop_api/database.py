"""Database connection and the per-request session."""

from __future__ import annotations

import os
from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session

DEFAULT_DATABASE_URL = "postgresql+psycopg://shop:shop@localhost:5432/shop"


def normalize_database_url(url: str) -> str:
    """Make sure SQLAlchemy uses the psycopg 3 driver.

    Hosting platforms often hand out ``postgres://...`` or ``postgresql://...``.
    SQLAlchemy would pick the older psycopg2 driver for those, which is not installed.
    """
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix) :]
    return url


def make_engine(database_url: str | None = None) -> Engine:
    """Create the engine (connection pool). No connection is opened yet."""
    url = database_url or os.environ.get("DATABASE_URL", DEFAULT_DATABASE_URL)
    # pool_pre_ping: test a pooled connection before using it, so a restarted
    # database does not cause a failed request.
    return create_engine(normalize_database_url(url), pool_pre_ping=True)


def get_session(request: Request) -> Iterator[Session]:
    """One database session per request.

    FastAPI runs the part before ``yield`` before the endpoint and the rest
    afterwards. Leaving the ``with`` block closes the session; anything that
    was not committed is rolled back.
    """
    with request.app.state.session_factory() as session:
        yield session


# Endpoints ask for a session by declaring a parameter ``session: SessionDep``.
SessionDep = Annotated[Session, Depends(get_session)]
