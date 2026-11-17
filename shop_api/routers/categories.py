"""/categories"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import SessionDep
from ..errors import CONFLICT, NOT_FOUND, not_found
from ..models import Category, Product
from ..pagination import paginate
from ..schemas import (
    CategoryCreate,
    CategoryOut,
    CategoryUpdate,
    Id,
    Page,
    PageParams,
    ProductOut,
    SearchParams,
)

router = APIRouter(prefix="/categories", tags=["categories"])


def _get(session: Session, category_id: int) -> Category:
    category = session.get(Category, category_id)
    if category is None:
        raise not_found("Category")
    return category


@router.get("", response_model=Page[CategoryOut])
def list_categories(session: SessionDep, params: Annotated[SearchParams, Query()]):
    stmt = select(Category).order_by(Category.name)
    if params.q:
        stmt = stmt.where(Category.name.icontains(params.q, autoescape=True))
    return paginate(session, stmt, params)


@router.post("", response_model=CategoryOut, status_code=201, responses=CONFLICT)
def create_category(body: CategoryCreate, session: SessionDep, response: Response):
    category = Category(**body.model_dump())
    session.add(category)
    session.commit()
    response.headers["Location"] = f"/categories/{category.id}"
    return category


@router.get("/{category_id}", response_model=CategoryOut, responses=NOT_FOUND)
def get_category(category_id: Id, session: SessionDep):
    return _get(session, category_id)


@router.put("/{category_id}", response_model=CategoryOut, responses=NOT_FOUND | CONFLICT)
def replace_category(category_id: Id, body: CategoryCreate, session: SessionDep):
    """Replace a category: all required fields must be present."""
    category = _get(session, category_id)
    for key, value in body.model_dump().items():
        setattr(category, key, value)
    session.commit()
    return category


@router.patch("/{category_id}", response_model=CategoryOut, responses=NOT_FOUND | CONFLICT)
def update_category(category_id: Id, body: CategoryUpdate, session: SessionDep):
    """Change only the fields that are sent."""
    category = _get(session, category_id)
    for key, value in body.model_dump(exclude_unset=True).items():
        setattr(category, key, value)
    session.commit()
    return category


@router.delete("/{category_id}", status_code=204, responses=NOT_FOUND | CONFLICT)
def delete_category(category_id: Id, session: SessionDep):
    """Answers 409 while products still belong to this category."""
    session.delete(_get(session, category_id))
    session.commit()


@router.get("/{category_id}/products", response_model=Page[ProductOut], responses=NOT_FOUND)
def list_category_products(
    category_id: Id, session: SessionDep, params: Annotated[PageParams, Query()]
):
    category = _get(session, category_id)
    stmt = select(Product).where(Product.category_id == category.id).order_by(Product.id)
    return paginate(session, stmt, params)
