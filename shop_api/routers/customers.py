"""/customers"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query, Response
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..database import SessionDep
from ..errors import CONFLICT, NOT_FOUND, not_found
from ..models import Customer, Order
from ..pagination import paginate
from ..schemas import (
    CustomerCreate,
    CustomerOut,
    CustomerUpdate,
    Id,
    OrderOut,
    Page,
    PageParams,
    SearchParams,
)

router = APIRouter(prefix="/customers", tags=["customers"])


def _get(session: Session, customer_id: int) -> Customer:
    customer = session.get(Customer, customer_id)
    if customer is None:
        raise not_found("Customer")
    return customer


@router.get("", response_model=Page[CustomerOut])
def list_customers(session: SessionDep, params: Annotated[SearchParams, Query()]):
    """List customers; `q` searches in name and email."""
    stmt = select(Customer).order_by(Customer.id)
    if params.q:
        stmt = stmt.where(
            or_(
                Customer.name.icontains(params.q, autoescape=True),
                Customer.email.icontains(params.q, autoescape=True),
            )
        )
    return paginate(session, stmt, params)


@router.post("", response_model=CustomerOut, status_code=201, responses=CONFLICT)
def create_customer(body: CustomerCreate, session: SessionDep, response: Response):
    customer = Customer(**body.model_dump())
    session.add(customer)
    session.commit()
    response.headers["Location"] = f"/customers/{customer.id}"
    return customer


@router.get("/{customer_id}", response_model=CustomerOut, responses=NOT_FOUND)
def get_customer(customer_id: Id, session: SessionDep):
    return _get(session, customer_id)


@router.put("/{customer_id}", response_model=CustomerOut, responses=NOT_FOUND | CONFLICT)
def replace_customer(customer_id: Id, body: CustomerCreate, session: SessionDep):
    customer = _get(session, customer_id)
    for key, value in body.model_dump().items():
        setattr(customer, key, value)
    session.commit()
    return customer


@router.patch("/{customer_id}", response_model=CustomerOut, responses=NOT_FOUND | CONFLICT)
def update_customer(customer_id: Id, body: CustomerUpdate, session: SessionDep):
    """Change only the fields that are sent."""
    customer = _get(session, customer_id)
    for key, value in body.model_dump(exclude_unset=True).items():
        setattr(customer, key, value)
    session.commit()
    return customer


@router.delete("/{customer_id}", status_code=204, responses=NOT_FOUND | CONFLICT)
def delete_customer(customer_id: Id, session: SessionDep):
    """Answers 409 when the customer has orders."""
    session.delete(_get(session, customer_id))
    session.commit()


@router.get("/{customer_id}/orders", response_model=Page[OrderOut], responses=NOT_FOUND)
def list_customer_orders(
    customer_id: Id, session: SessionDep, params: Annotated[PageParams, Query()]
):
    customer = _get(session, customer_id)
    stmt = select(Order).where(Order.customer_id == customer.id).order_by(Order.id.desc())
    return paginate(session, stmt, params)
