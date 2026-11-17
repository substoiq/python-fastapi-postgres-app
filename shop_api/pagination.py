"""Pagination helper shared by all list endpoints."""

from __future__ import annotations

from math import ceil
from typing import Any

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from .schemas import PageParams


def paginate(session: Session, stmt: Select, params: PageParams) -> dict[str, Any]:
    """Run ``stmt`` for one page and wrap the rows in a pagination envelope."""
    total = session.scalar(select(func.count()).select_from(stmt.order_by(None).subquery()))
    offset = (params.page - 1) * params.per_page
    rows = session.scalars(stmt.limit(params.per_page).offset(offset)).all()
    return {
        "items": rows,
        "page": params.page,
        "per_page": params.per_page,
        "total": total,
        "pages": ceil(total / params.per_page),
    }
