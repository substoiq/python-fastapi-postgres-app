"""Test setup.

The tests run against a real PostgreSQL database, because the API relies on
PostgreSQL behaviour (constraints, row locks, ILIKE). They use their own
database from TEST_DATABASE_URL and never touch DATABASE_URL: every test
starts by emptying all tables.
"""

import os

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from shop_api.main import create_app
from shop_api.models import Base

TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL", "postgresql+psycopg://shop:shop@localhost:5432/shop_test"
)


@pytest.fixture(scope="session")
def _app():
    app = create_app(TEST_DATABASE_URL)
    engine = app.state.engine
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield app
    Base.metadata.drop_all(engine)
    engine.dispose()


@pytest.fixture
def app(_app):
    """The app with empty tables; ids start at 1 again for every test."""
    tables = ", ".join(f'"{table.name}"' for table in Base.metadata.sorted_tables)
    with _app.state.engine.begin() as connection:
        connection.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))
    return _app


@pytest.fixture
def client(app):
    return TestClient(app)


def post(client, url, **body):
    response = client.post(url, json=body)
    assert response.status_code == 201, response.json()
    return response.json()


@pytest.fixture
def category(client):
    return post(client, "/categories", name="Boards", description="Dev boards")


@pytest.fixture
def widget(client, category):
    """A product with 5 items in stock."""
    return post(client, "/products", name="Widget", price=9.99, qty=5, category_id=category["id"])


@pytest.fixture
def gadget(client):
    """A product without a category, 2 in stock."""
    return post(client, "/products", name="Gadget", price="100.00", qty=2)


@pytest.fixture
def ada(client):
    return post(client, "/customers", name="Ada Lovelace", email="ada@example.com")


@pytest.fixture
def order(client, ada, widget):
    """Ada ordered 2 widgets (3 left in stock)."""
    return post(
        client,
        "/orders",
        customer_id=ada["id"],
        items=[{"product_id": widget["id"], "quantity": 2}],
    )
