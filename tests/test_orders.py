"""Orders, stock and statistics."""

from concurrent.futures import ThreadPoolExecutor

from fastapi.testclient import TestClient

from .conftest import post


def stock(client, product_id):
    return client.get(f"/products/{product_id}").json()["qty"]


def set_status(client, order_id, status):
    return client.patch(f"/orders/{order_id}", json={"status": status})


def test_create_order(client, order):
    assert order["status"] == "pending"
    assert order["customer"] == {"id": 1, "name": "Ada Lovelace"}
    assert order["items"] == [
        {
            "product_id": 1,
            "product_name": "Widget",
            "quantity": 2,
            "unit_price": "9.99",
            "line_total": "19.98",
        }
    ]
    assert order["total"] == "19.98"
    assert stock(client, 1) == 3


def test_order_with_several_products(client, ada, widget, gadget):
    items = [
        {"product_id": widget["id"], "quantity": 1},
        {"product_id": gadget["id"], "quantity": 2},
        {"product_id": widget["id"], "quantity": 2},  # same product again: summed
    ]
    order = post(client, "/orders", customer_id=ada["id"], items=items)
    assert [(i["product_name"], i["quantity"]) for i in order["items"]] == [
        ("Widget", 3),
        ("Gadget", 2),
    ]
    assert order["total"] == "229.97"
    assert (stock(client, widget["id"]), stock(client, gadget["id"])) == (2, 0)


def test_not_enough_stock_is_409_and_changes_nothing(client, ada, widget, gadget):
    items = [
        {"product_id": widget["id"], "quantity": 1},
        {"product_id": gadget["id"], "quantity": 3},
    ]
    response = client.post("/orders", json={"customer_id": ada["id"], "items": items})
    assert response.status_code == 409
    assert "Gadget" in response.json()["detail"]
    assert (stock(client, widget["id"]), stock(client, gadget["id"])) == (5, 2)
    assert client.get("/orders").json()["total"] == 0


def test_invalid_orders_are_422(client, ada, widget):
    item = {"product_id": widget["id"], "quantity": 1}
    for body in [
        {"customer_id": 99, "items": [item]},
        {"customer_id": ada["id"], "items": []},
        {"customer_id": ada["id"], "items": [{"product_id": 99, "quantity": 1}]},
        {"customer_id": ada["id"], "items": [{"product_id": widget["id"], "quantity": 0}]},
        {"customer_id": ada["id"]},
    ]:
        assert client.post("/orders", json=body).status_code == 422, body
    assert stock(client, widget["id"]) == 5


def test_price_change_does_not_change_existing_order(client, order):
    client.patch("/products/1", json={"price": 50})
    assert client.get(f"/orders/{order['id']}").json()["total"] == "19.98"


def test_status_flow(client, order):
    assert set_status(client, order["id"], "paid").json()["status"] == "paid"
    assert set_status(client, order["id"], "shipped").json()["status"] == "shipped"
    # shipped is final
    response = set_status(client, order["id"], "cancelled")
    assert response.status_code == 409
    assert "final status" in response.json()["detail"]


def test_skipping_a_step_is_409(client, order):
    assert set_status(client, order["id"], "shipped").status_code == 409
    assert set_status(client, order["id"], "pending").status_code == 409
    assert set_status(client, order["id"], "lost").status_code == 422
    assert set_status(client, 99, "paid").status_code == 404
    assert client.patch(f"/orders/{order['id']}", json={"status": None}).status_code == 422


def test_cancelling_restores_stock_once(client, order):
    assert stock(client, 1) == 3
    assert set_status(client, order["id"], "cancelled").status_code == 200
    assert stock(client, 1) == 5
    assert set_status(client, order["id"], "cancelled").status_code == 409
    assert stock(client, 1) == 5


def test_list_and_filter_orders(client, order, ada, gadget):
    grace = post(client, "/customers", name="Grace Hopper", email="grace@example.com")
    second = post(
        client, "/orders", customer_id=grace["id"], items=[{"product_id": 2, "quantity": 1}]
    )
    set_status(client, second["id"], "paid")

    assert [o["id"] for o in client.get("/orders").json()["items"]] == [2, 1]
    assert [o["id"] for o in client.get("/orders?status=paid").json()["items"]] == [2]
    assert [o["id"] for o in client.get("/orders?customer_id=1").json()["items"]] == [1]
    assert [o["id"] for o in client.get("/customers/2/orders").json()["items"]] == [2]
    assert client.get("/customers/99/orders").status_code == 404


def test_two_customers_cannot_both_buy_the_last_items(app, client, ada, gadget):
    """Eight simultaneous orders for 1 gadget while only 2 are in stock."""
    body = {"customer_id": ada["id"], "items": [{"product_id": gadget["id"], "quantity": 1}]}

    def place_order(_):
        return TestClient(app).post("/orders", json=body).status_code

    with ThreadPoolExecutor(max_workers=8) as pool:
        codes = sorted(pool.map(place_order, range(8)))

    assert codes == [201, 201] + [409] * 6
    assert stock(client, gadget["id"]) == 0


def test_stats(client, order, gadget):
    empty_revenue = client.get("/stats").json()
    assert empty_revenue["revenue"] == "0.00"  # a pending order is not revenue yet

    set_status(client, order["id"], "paid")
    stats = client.get("/stats?low_stock_threshold=2").json()
    assert stats["counts"] == {"categories": 1, "products": 2, "customers": 1, "orders": 1}
    assert stats["orders_per_status"] == {"pending": 0, "paid": 1, "shipped": 0, "cancelled": 0}
    assert stats["revenue"] == "19.98"
    assert stats["stock_value"] == "229.97"  # 3 x 9.99 + 2 x 100.00
    assert stats["best_sellers"] == [{"id": 1, "name": "Widget", "sold": 2}]
    assert stats["low_stock"] == [{"id": 2, "name": "Gadget", "qty": 2}]
