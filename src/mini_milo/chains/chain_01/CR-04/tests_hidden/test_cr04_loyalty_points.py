"""Hidden tests for CR-04: loyalty points earned on orders."""
import pytest
from fastapi.testclient import TestClient


def _customer(client: TestClient, email="buyer@example.com") -> dict:
    resp = client.post("/customers", json={"email": email, "name": "Buyer"})
    assert resp.status_code == 201
    return resp.json()


def _product(client: TestClient, price=1000, stock=50) -> dict:
    resp = client.post(
        "/products",
        json={"name": "Item", "price_cents": price, "stock": stock, "category": "general"},
    )
    assert resp.status_code == 201
    return resp.json()


def _order(client: TestClient, customer, items, code=None):
    body = {
        "customer_id": customer["id"],
        "items": [{"product_id": p["id"], "quantity": q} for p, q in items],
    }
    if code is not None:
        body["code"] = code
    return client.post("/orders", json=body)


def _points(client: TestClient, customer) -> int:
    return client.get(f"/customers/{customer['id']}").json()["loyalty_points"]


def test_points_are_earned_and_visible_on_the_order(client):
    customer = _customer(client)
    notebook = _product(client, 550)
    pen = _product(client, 125)
    order = _order(client, customer, [(notebook, 2), (pen, 3)]).json()
    assert order["total_cents"] == 1475
    assert order["points_earned"] == 14
    assert _points(client, customer) == 14
    assert client.get(f"/orders/{order['id']}").json()["points_earned"] == 14


@pytest.mark.parametrize(
    "total,expected",
    [(0, 0), (1, 0), (99, 0), (100, 1), (101, 1), (199, 1), (200, 2), (12345, 123)],
)
def test_one_point_per_full_hundred_cents(client, total, expected):
    customer = _customer(client)
    item = _product(client, total)
    order = _order(client, customer, [(item, 1)]).json()
    assert order["total_cents"] == total
    assert order["points_earned"] == expected
    assert _points(client, customer) == expected


def test_points_use_the_discounted_total_not_the_subtotal(client):
    customer = _customer(client)
    item = _product(client, 2500)
    client.post("/discount-codes", json={"code": "SAVE10", "percent_off": 10})
    order = _order(client, customer, [(item, 1)], code="SAVE10").json()
    assert order["subtotal_cents"] == 2500
    assert order["total_cents"] == 2250
    assert order["points_earned"] == 22  # not 25
    assert _points(client, customer) == 22


def test_fully_discounted_order_earns_nothing(client):
    customer = _customer(client)
    item = _product(client, 5000)
    client.post("/discount-codes", json={"code": "FREE", "percent_off": 100})
    order = _order(client, customer, [(item, 1)], code="FREE").json()
    assert order["total_cents"] == 0
    assert order["points_earned"] == 0
    assert _points(client, customer) == 0


def test_points_accumulate_across_orders(client):
    customer = _customer(client)
    a = _product(client, 1475)
    b = _product(client, 550)
    assert _order(client, customer, [(a, 1)]).json()["points_earned"] == 14
    assert _points(client, customer) == 14
    assert _order(client, customer, [(b, 1)]).json()["points_earned"] == 5
    assert _points(client, customer) == 19


def test_points_belong_to_the_ordering_customer_only(client):
    alice = _customer(client, "alice@example.com")
    bob = _customer(client, "bob@example.com")
    item = _product(client, 1000)
    _order(client, alice, [(item, 1)])
    assert _points(client, alice) == 10
    assert _points(client, bob) == 0


def test_rejected_orders_earn_nothing(client, clock):
    customer = _customer(client)
    item = _product(client, 1000, stock=1)
    client.post(
        "/discount-codes",
        json={"code": "OLD", "percent_off": 10, "expires_at": "2025-01-01T00:00:00Z"},
    )
    assert _order(client, customer, [(item, 5)]).status_code == 409          # stock
    assert _order(client, customer, [(item, 1)], code="OLD").status_code == 409  # expired
    assert _order(client, customer, [(item, 1)], code="NOPE").status_code == 404  # unknown
    assert _points(client, customer) == 0

    # And a good order afterwards still earns normally.
    assert _order(client, customer, [(item, 1)]).json()["points_earned"] == 10
    assert _points(client, customer) == 10


def test_new_customers_start_with_zero_points(client):
    customer = _customer(client)
    assert customer["loyalty_points"] == 0
    assert _points(client, customer) == 0
