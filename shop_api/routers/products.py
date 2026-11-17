"""/products"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Query, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import SessionDep
from ..errors import CONFLICT, NOT_FOUND, not_found, unprocessable
from ..models import Category, Product
from ..pagination import paginate
from ..schemas import Id, Page, ProductCreate, ProductOut, ProductParams, ProductUpdate

router = APIRouter(prefix="/products", tags=["products"])


def _get(session: Session, product_id: int) -> Product:
    product = session.get(Product, product_id)
    if product is None:
        raise not_found("Product")
    return product


def _apply(session: Session, product: Product, data: dict[str, Any]) -> None:
    category_id = data.get("category_id")
    if category_id is not None and session.get(Category, category_id) is None:
        raise unprocessable("category_id", "Category not found.")
    for key, value in data.items():
        setattr(product, key, value)


@router.get("", response_model=Page[ProductOut])
def list_products(session: SessionDep, params: Annotated[ProductParams, Query()]):
    """List products, with search, filters and sorting."""
    stmt = select(Product)
    if params.q:
        # ILIKE: PostgreSQL's case-insensitive LIKE.
        stmt = stmt.where(Product.name.icontains(params.q, autoescape=True))
    if params.category_id is not None:
        stmt = stmt.where(Product.category_id == params.category_id)
    if params.min_price is not None:
        stmt = stmt.where(Product.price >= params.min_price)
    if params.max_price is not None:
        stmt = stmt.where(Product.price <= params.max_price)
    if params.in_stock is not None:
        stmt = stmt.where(Product.qty > 0 if params.in_stock else Product.qty == 0)

    column = getattr(Product, params.sort.lstrip("-"))
    # The id as second key keeps the order stable when values are equal.
    stmt = stmt.order_by(column.desc() if params.sort.startswith("-") else column, Product.id)
    return paginate(session, stmt, params)


@router.post("", response_model=ProductOut, status_code=201, responses=CONFLICT)
def create_product(body: ProductCreate, session: SessionDep, response: Response):
    product = Product()
    _apply(session, product, body.model_dump())
    session.add(product)
    session.commit()
    response.headers["Location"] = f"/products/{product.id}"
    return product


@router.get("/{product_id}", response_model=ProductOut, responses=NOT_FOUND)
def get_product(product_id: Id, session: SessionDep):
    return _get(session, product_id)


@router.put("/{product_id}", response_model=ProductOut, responses=NOT_FOUND | CONFLICT)
def replace_product(product_id: Id, body: ProductCreate, session: SessionDep):
    """Replace a product: all required fields must be present."""
    product = _get(session, product_id)
    _apply(session, product, body.model_dump())
    session.commit()
    return product


@router.patch("/{product_id}", response_model=ProductOut, responses=NOT_FOUND | CONFLICT)
def update_product(product_id: Id, body: ProductUpdate, session: SessionDep):
    """Change only the fields that are sent."""
    product = _get(session, product_id)
    _apply(session, product, body.model_dump(exclude_unset=True))
    session.commit()
    return product


@router.delete("/{product_id}", status_code=204, responses=NOT_FOUND | CONFLICT)
def delete_product(product_id: Id, session: SessionDep):
    """Answers 409 when the product appears in an order."""
    session.delete(_get(session, product_id))
    session.commit()
