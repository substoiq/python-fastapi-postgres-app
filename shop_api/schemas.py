"""Pydantic models: validation of input, JSON output and the OpenAPI documentation.

Per resource there are three models:

* ``...Create``  what a client sends with POST and PUT
* ``...Update``  the same fields, all optional, for PATCH
* ``...Out``     what the API returns
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Annotated, Generic, Literal, TypeVar

from pydantic import AfterValidator, BaseModel, ConfigDict, EmailStr, Field

MAX_INT = 2_147_483_647  # upper bound of a PostgreSQL integer column

# --- Reusable field types ------------------------------------------------------

Id = Annotated[int, Field(ge=1, le=MAX_INT)]
Name = Annotated[str, Field(min_length=1, max_length=100)]
Description = Annotated[str, Field(max_length=200)]
# Money: accepted as number or string, at most 2 decimals, returned as a string
# like "9.99". The limits match the NUMERIC(10, 2) column.
Price = Annotated[Decimal, Field(ge=0, max_digits=10, decimal_places=2)]
Quantity = Annotated[int, Field(ge=0, le=MAX_INT)]
# Email addresses are compared case-insensitively, so store them in lower case.
Email = Annotated[EmailStr, Field(max_length=254), AfterValidator(str.lower)]

OrderStatus = Literal["pending", "paid", "shipped", "cancelled"]


class Input(BaseModel):
    """Base for request bodies: unknown fields are rejected instead of ignored."""

    model_config = ConfigDict(extra="forbid")


class Output(BaseModel):
    """Base for responses: can be built straight from a SQLAlchemy object."""

    model_config = ConfigDict(from_attributes=True)


# --- Categories ----------------------------------------------------------------


class CategoryCreate(Input):
    name: Name
    description: Description = ""


class CategoryUpdate(Input):
    # The type has no "| None", so an explicit null is rejected. Leaving a
    # field out is fine: the default None is never written to the database,
    # because the endpoint only uses the fields that were actually sent.
    name: Name = None
    description: Description = None


class CategoryOut(Output):
    id: int
    name: str
    description: str


class CategoryRef(Output):
    id: int
    name: str


# --- Products ------------------------------------------------------------------


class ProductCreate(Input):
    name: Name
    description: Description = ""
    price: Price
    qty: Quantity
    category_id: Id | None = None


class ProductUpdate(Input):
    name: Name = None
    description: Description = None
    price: Price = None
    qty: Quantity = None
    category_id: Id | None = None


class ProductOut(Output):
    id: int
    name: str
    description: str
    price: Decimal
    qty: int
    category_id: int | None
    category: CategoryRef | None
    created_at: datetime
    updated_at: datetime


class ProductStock(Output):
    id: int
    name: str
    qty: int


# --- Customers -----------------------------------------------------------------


class CustomerCreate(Input):
    name: Name
    email: Email


class CustomerUpdate(Input):
    name: Name = None
    email: Email = None


class CustomerOut(Output):
    id: int
    name: str
    email: str
    created_at: datetime


class CustomerRef(Output):
    id: int
    name: str


# --- Orders --------------------------------------------------------------------


class OrderItemCreate(Input):
    product_id: Id
    quantity: int = Field(ge=1, le=10_000)


class OrderCreate(Input):
    customer_id: Id
    items: list[OrderItemCreate] = Field(min_length=1, max_length=100)


class OrderStatusUpdate(Input):
    status: OrderStatus


class OrderItemOut(Output):
    product_id: int
    product_name: str
    quantity: int
    unit_price: Decimal
    line_total: Decimal


class OrderOut(Output):
    id: int
    status: OrderStatus
    customer: CustomerRef
    items: list[OrderItemOut]
    total: Decimal
    created_at: datetime


# --- Lists and query strings (?page=2&sort=-price ...) -------------------------


T = TypeVar("T")


class Page(BaseModel, Generic[T]):
    """The envelope around every list."""

    items: list[T]
    page: int
    per_page: int
    total: int
    pages: int


class PageParams(Input):
    page: int = Field(1, ge=1, le=1_000_000, description="Page number, starting at 1")
    per_page: int = Field(20, ge=1, le=100, description="Items per page")


class SearchParams(PageParams):
    q: str | None = Field(None, min_length=1, max_length=100, description="Case-insensitive search")


ProductSort = Literal[
    "id", "-id", "name", "-name", "price", "-price", "qty", "-qty", "created_at", "-created_at"
]


class ProductParams(SearchParams):
    category_id: Id | None = None
    min_price: Decimal | None = Field(None, ge=0)
    max_price: Decimal | None = Field(None, ge=0)
    in_stock: bool | None = Field(None, description="true: in stock, false: sold out")
    sort: ProductSort = Field("id", description="Prefix with - for descending")


class OrderParams(PageParams):
    status: OrderStatus | None = None
    customer_id: Id | None = None


# --- System --------------------------------------------------------------------


class Health(BaseModel):
    status: Literal["ok", "error"]
    database: Literal["ok", "unreachable"]


class BestSeller(Output):
    id: int
    name: str
    sold: int


class Stats(BaseModel):
    counts: dict[str, int]
    orders_per_status: dict[OrderStatus, int]
    revenue: Decimal
    stock_value: Decimal
    best_sellers: list[BestSeller]
    low_stock: list[ProductStock]


class Message(BaseModel):
    """The shape of 404 and 409 answers."""

    detail: str
