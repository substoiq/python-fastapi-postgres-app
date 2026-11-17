"""Categories, products and customers."""

import pytest

from .conftest import post


def detail(response):
    return response.json()["detail"]


def invalid_fields(response):
    """The field names FastAPI complains about in a 422 answer."""
    return {error["loc"][-1] for error in detail(response)}


# --- system --------------------------------------------------------------------


def test_health_checks_the_database(client):
    assert client.get("/health").json() == {"status": "ok", "database": "ok"}


def test_index_points_to_the_docs(client):
    assert client.get("/").json()["docs"] == "/docs"
    assert client.get("/docs").status_code == 200


def test_openapi_describes_every_endpoint(client):
    paths = client.get("/openapi.json").json()["paths"]
    assert sorted(paths["/products"]) == ["get", "post"]
    assert sorted(paths["/orders/{order_id}"]) == ["get", "patch"]
    assert len(paths) == 13


def test_unknown_url_is_json_404(client):
    response = client.get("/nope")
    assert response.status_code == 404
    assert detail(response) == "Not Found"


# --- categories ----------------------------------------------------------------


def test_category_crud(client, category):
    url = f"/categories/{category['id']}"
    assert client.get(url).json() == {"id": 1, "name": "Boards", "description": "Dev boards"}

    assert client.patch(url, json={"name": "SBCs"}).json()["name"] == "SBCs"
    assert client.get(url).json()["description"] == "Dev boards"

    # PUT replaces everything: an omitted description falls back to its default.
    assert client.put(url, json={"name": "Boards"}).json()["description"] == ""

    assert client.delete(url).status_code == 204
    assert client.get(url).status_code == 404


def test_duplicate_category_name_is_409(client, category):
    response = client.post("/categories", json={"name": "Boards"})
    assert response.status_code == 409
    assert "Key (name)=(Boards) already exists." in detail(response)


def test_category_with_products_cannot_be_deleted(client, category, widget):
    response = client.delete(f"/categories/{category['id']}")
    assert response.status_code == 409
    assert "still referenced" in detail(response)
    # Nothing changed: the product still has its category.
    assert client.get(f"/products/{widget['id']}").json()["category"]["name"] == "Boards"


def test_category_products(client, category, widget, gadget):
    body = client.get(f"/categories/{category['id']}/products").json()
    assert [p["name"] for p in body["items"]] == ["Widget"]
    assert client.get("/categories/99/products").status_code == 404


# --- products ------------------------------------------------------------------


def test_create_product(client, category):
    response = client.post(
        "/products", json={"name": "Widget", "price": 9.99, "qty": 5, "category_id": category["id"]}
    )
    assert response.status_code == 201
    assert response.headers["Location"] == "/products/1"
    body = response.json()
    assert body["price"] == "9.99"  # money is returned as an exact string
    assert body["description"] == ""
    assert body["category"] == {"id": 1, "name": "Boards"}
    assert body["created_at"] and body["updated_at"]


def test_product_without_category(client, gadget):
    assert gadget["category_id"] is None
    assert gadget["category"] is None
    assert gadget["price"] == "100.00"


@pytest.mark.parametrize(
    ("body", "field"),
    [
        ({"price": 1, "qty": 1}, "name"),
        ({"name": "", "price": 1, "qty": 1}, "name"),
        ({"name": "X", "price": -1, "qty": 1}, "price"),
        ({"name": "X", "price": "abc", "qty": 1}, "price"),
        ({"name": "X", "price": 1, "qty": -1}, "qty"),
        ({"name": "X", "price": 1, "qty": 1.5}, "qty"),
        ({"name": "X", "price": 1, "qty": 10**12}, "qty"),
        ({"name": "X", "price": 1.999, "qty": 1}, "price"),
        ({"name": None, "price": 1, "qty": 1}, "name"),
        ({"name": "X", "price": 1, "qty": 1, "category_id": 99}, "category_id"),
        ({"name": "X", "price": 1, "qty": 1, "colour": "red"}, "colour"),
        ({"name": "X", "price": 1, "qty": 1, "id": 7}, "id"),
    ],
)
def test_invalid_product_is_422(client, body, field):
    response = client.post("/products", json=body)
    assert response.status_code == 422
    assert field in invalid_fields(response)


def test_bad_bodies(client):
    json_header = {"Content-Type": "application/json"}
    assert client.post("/products", content="{", headers=json_header).status_code == 422
    assert (
        client.post("/products", content="x", headers={"Content-Type": "text/plain"}).status_code
        == 422
    )
    assert client.post("/products", json=[1, 2]).status_code == 422


def test_duplicate_product_name_is_409(client, widget):
    response = client.post("/products", json={"name": "Widget", "price": 1, "qty": 1})
    assert response.status_code == 409


def test_put_requires_all_fields_patch_does_not(client, widget):
    url = f"/products/{widget['id']}"
    assert client.put(url, json={"qty": 1}).status_code == 422
    body = client.patch(url, json={"qty": 1}).json()
    assert (body["qty"], body["price"], body["category_id"]) == (1, "9.99", 1)
    # PATCH may clear the category, but a required field cannot be set to null.
    assert client.patch(url, json={"name": None}).status_code == 422
    assert client.patch(url, json={"category_id": None}).json()["category"] is None
    assert client.patch(url, json={"category_id": 1}).json()["category"]["name"] == "Boards"

    body = client.put(url, json={"name": "Widget v2", "price": "12.5", "qty": 3}).json()
    assert (body["name"], body["price"], body["category_id"]) == ("Widget v2", "12.50", None)


def test_rename_to_existing_name_is_409(client, widget, gadget):
    response = client.patch(f"/products/{gadget['id']}", json={"name": "Widget"})
    assert response.status_code == 409


def test_delete_product(client, widget):
    assert client.delete("/products/1").status_code == 204
    assert client.delete("/products/1").status_code == 404


def test_ids_outside_the_integer_range_are_422(client):
    assert client.get("/products/0").status_code == 422
    assert client.get("/products/99999999999999").status_code == 422
    assert client.get("/products/abc").status_code == 422


def test_product_in_an_order_cannot_be_deleted(client, order):
    assert client.delete("/products/1").status_code == 409
    assert client.get("/products/1").status_code == 200


@pytest.fixture
def catalog(client, category):
    for name, price, qty, cat in [
        ("Raspberry Pi 5", "89.95", 12, category["id"]),
        ("Raspberry Pi Pico", "5.95", 0, category["id"]),
        ("Sensor 100%", "7.95", 80, None),
        ("Jumper wires", "3.50", 200, None),
    ]:
        post(client, "/products", name=name, price=price, qty=qty, category_id=cat)


def names(client, query):
    response = client.get(f"/products?{query}")
    assert response.status_code == 200, response.json()
    return [p["name"] for p in response.json()["items"]]


def test_product_filters(client, catalog):
    assert names(client, "q=raspberry") == ["Raspberry Pi 5", "Raspberry Pi Pico"]
    assert names(client, "q=100%25") == ["Sensor 100%"]  # % is taken literally
    assert names(client, "category_id=1&in_stock=true") == ["Raspberry Pi 5"]
    assert names(client, "in_stock=false") == ["Raspberry Pi Pico"]
    assert names(client, "min_price=5&max_price=8") == ["Raspberry Pi Pico", "Sensor 100%"]


def test_product_sorting(client, catalog):
    assert names(client, "sort=price")[0] == "Jumper wires"
    assert names(client, "sort=-price")[0] == "Raspberry Pi 5"
    assert names(client, "sort=name")[-1] == "Sensor 100%"


def test_pagination(client, catalog):
    body = client.get("/products?per_page=3&page=2").json()
    assert [p["name"] for p in body["items"]] == ["Jumper wires"]
    assert {k: body[k] for k in ("page", "per_page", "total", "pages")} == {
        "page": 2,
        "per_page": 3,
        "total": 4,
        "pages": 2,
    }
    assert client.get("/products?page=9").json()["items"] == []


@pytest.mark.parametrize(
    "query", ["page=0", "per_page=101", "sort=colour", "in_stock=maybe", "min_price=x", "foo=1"]
)
def test_invalid_query_is_422(client, query):
    assert client.get(f"/products?{query}").status_code == 422


# --- customers -----------------------------------------------------------------


def test_customer_crud(client, ada):
    assert ada["email"] == "ada@example.com"
    url = f"/customers/{ada['id']}"
    assert client.patch(url, json={"name": "Ada King"}).json()["name"] == "Ada King"
    assert client.get("/customers?q=KING").json()["total"] == 1
    assert client.get("/customers?q=example.com").json()["total"] == 1
    assert client.get("/customers?q=grace").json()["total"] == 0
    assert client.delete(url).status_code == 204


def test_customer_email_is_validated_and_unique(client, ada):
    bad = client.post("/customers", json={"name": "X", "email": "not-an-email"})
    assert bad.status_code == 422
    # Same address in capitals is still the same address.
    dup = client.post("/customers", json={"name": "Ada 2", "email": "ADA@Example.com"})
    assert dup.status_code == 409


def test_customer_with_orders_cannot_be_deleted(client, order, ada):
    assert client.delete(f"/customers/{ada['id']}").status_code == 409
