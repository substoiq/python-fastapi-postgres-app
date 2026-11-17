"""/orders

Placing an order changes several rows (the order, its lines, the stock of
every product). That happens in ONE transaction: either everything is
saved or nothing is.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from typing import Annotated

from fastapi import APIRouter, Query, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import SessionDep
from ..errors import CONFLICT, NOT_FOUND, conflict, not_found, unprocessable
from ..models import ORDER_TRANSITIONS, Customer, Order, OrderItem, Product
from ..pagination import paginate
from ..schemas import Id, OrderCreate, OrderOut, OrderParams, OrderStatusUpdate, Page

router = APIRouter(prefix="/orders", tags=["orders"])


def _lock_products(session: Session, product_ids: Iterable[int]) -> dict[int, Product]:
    """Fetch products with SELECT ... FOR UPDATE.

    The row locks make a second request that wants the same products wait
    until this transaction is finished, so two customers can never both buy
    the last item. Locking in id order prevents deadlocks.
    """
    stmt = select(Product).where(Product.id.in_(product_ids)).order_by(Product.id).with_for_update()
    return {product.id: product for product in session.scalars(stmt)}


@router.get("", response_model=Page[OrderOut])
def list_orders(session: SessionDep, params: Annotated[OrderParams, Query()]):
    """List orders, newest first."""
    stmt = select(Order).order_by(Order.id.desc())
    if params.status is not None:
        stmt = stmt.where(Order.status == params.status)
    if params.customer_id is not None:
        stmt = stmt.where(Order.customer_id == params.customer_id)
    return paginate(session, stmt, params)


@router.post("", response_model=OrderOut, status_code=201, responses=CONFLICT)
def create_order(body: OrderCreate, session: SessionDep, response: Response):
    """Place an order and take the items out of stock.

    Answers 409 when there is not enough stock; nothing is changed then.
    """
    customer = session.get(Customer, body.customer_id)
    if customer is None:
        raise unprocessable("customer_id", "Customer not found.")

    # The same product on two lines counts as one line with the summed quantity.
    wanted: Counter[int] = Counter()
    for item in body.items:
        wanted[item.product_id] += item.quantity

    products = _lock_products(session, wanted)
    unknown = sorted(set(wanted) - set(products))
    if unknown:
        raise unprocessable("items", f"Unknown product id(s): {unknown}.")
    short = [p.name for p in products.values() if p.qty < wanted[p.id]]
    if short:
        raise conflict(f"Not enough stock for: {', '.join(short)}.")

    order = Order(customer=customer)
    for product in products.values():
        quantity = wanted[product.id]
        product.qty -= quantity
        order.items.append(OrderItem(product=product, quantity=quantity, unit_price=product.price))
    session.add(order)
    session.commit()

    response.headers["Location"] = f"/orders/{order.id}"
    return order


@router.get("/{order_id}", response_model=OrderOut, responses=NOT_FOUND)
def get_order(order_id: Id, session: SessionDep):
    order = session.get(Order, order_id)
    if order is None:
        raise not_found("Order")
    return order


@router.patch("/{order_id}", response_model=OrderOut, responses=NOT_FOUND | CONFLICT)
def update_order_status(order_id: Id, body: OrderStatusUpdate, session: SessionDep):
    """Move an order to its next status.

    `pending` → `paid` → `shipped`; `pending` and `paid` can also become
    `cancelled`, which puts the items back in stock.
    """
    # Lock the order row, so two status changes cannot run at the same time.
    order = session.get(Order, order_id, with_for_update=True)
    if order is None:
        raise not_found("Order")

    if body.status not in ORDER_TRANSITIONS[order.status]:
        allowed = ", ".join(ORDER_TRANSITIONS[order.status]) or "none (final status)"
        raise conflict(
            f"An order cannot go from '{order.status}' to '{body.status}'. Allowed: {allowed}."
        )

    if body.status == "cancelled":
        products = _lock_products(session, [item.product_id for item in order.items])
        for item in order.items:
            products[item.product_id].qty += item.quantity

    order.status = body.status
    session.commit()
    return order
