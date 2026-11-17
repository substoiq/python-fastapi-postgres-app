"""/, /health and /stats"""

from __future__ import annotations

from fastapi import APIRouter, Query, Response
from sqlalchemy import func, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from ..database import SessionDep
from ..models import ORDER_STATUSES, Category, Customer, Order, OrderItem, Product
from ..schemas import MAX_INT, Health, Stats

router = APIRouter(tags=["system"])


@router.get("/")
def index() -> dict[str, str]:
    """Where to find the documentation."""
    return {"name": "shop-api", "docs": "/docs", "redoc": "/redoc", "openapi": "/openapi.json"}


@router.get("/health", response_model=Health, responses={503: {"model": Health}})
def health(session: SessionDep, response: Response):
    """Answers 200 only when the database can be reached as well."""
    try:
        session.execute(text("SELECT 1"))
    except SQLAlchemyError:
        response.status_code = 503
        return {"status": "error", "database": "unreachable"}
    return {"status": "ok", "database": "ok"}


def _count(session: Session, model) -> int:
    return session.scalar(select(func.count()).select_from(model))


@router.get("/stats", response_model=Stats)
def stats(
    session: SessionDep,
    low_stock_threshold: int = Query(5, ge=0, le=MAX_INT, description="Stock that counts as low"),
):
    """Totals, computed by PostgreSQL with aggregate queries."""
    line_total = OrderItem.quantity * OrderItem.unit_price

    per_status = dict(
        session.execute(select(Order.status, func.count()).group_by(Order.status)).all()
    )
    # Only orders that were actually paid count as revenue.
    revenue = session.scalar(
        select(func.coalesce(func.sum(line_total), 0))
        .join(Order)
        .where(Order.status.in_(("paid", "shipped")))
    )
    stock_value = session.scalar(select(func.coalesce(func.sum(Product.price * Product.qty), 0)))
    best_sellers = session.execute(
        select(Product.id, Product.name, func.sum(OrderItem.quantity).label("sold"))
        .join(OrderItem, OrderItem.product_id == Product.id)
        .join(Order)
        .where(Order.status != "cancelled")
        .group_by(Product.id)
        .order_by(func.sum(OrderItem.quantity).desc(), Product.id)
        .limit(5)
    ).all()
    low_stock = session.scalars(
        select(Product)
        .where(Product.qty <= low_stock_threshold)
        .order_by(Product.qty, Product.id)
        .limit(20)
    ).all()

    return {
        "counts": {
            "categories": _count(session, Category),
            "products": _count(session, Product),
            "customers": _count(session, Customer),
            "orders": _count(session, Order),
        },
        "orders_per_status": {status: per_status.get(status, 0) for status in ORDER_STATUSES},
        "revenue": f"{revenue:.2f}",
        "stock_value": f"{stock_value:.2f}",
        "best_sellers": best_sellers,
        "low_stock": low_stock,
    }
