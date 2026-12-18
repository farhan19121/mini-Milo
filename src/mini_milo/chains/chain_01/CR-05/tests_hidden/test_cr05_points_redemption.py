"""Hidden tests for CR-05: points redemption on orders."""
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


def _code(client: TestClient, code="SAVE10", percent_off=10, **kwargs):
    body = {"code": code, "percent_off": percent_off}
    body.update(kwargs)
    resp = client.post("/discount-codes", json=body)
    assert resp.status_code == 201
    return resp.json()


def _order(client: TestClient, customer, items, code=None, points_to_redeem=None):
    body = {
        "customer_id": customer["id"],
        "items": [{"product_id": p["id"], "quantity": q} for p, q in items],
    }
    if code is not None:
        body["code"] = code
    if points_to_redeem is not None:
        body["points_to_redeem"] = points_to_redeem
    return client.post("/orders", json=body)


def _points(client: TestClient, customer) -> int:
    return client.get(f"/customers/{customer['id']}").json()["loyalty_points"]


def _give_points(client: TestClient, customer, points: int) -> int:
    """Give customer at least `points` by placing orders. Returns actual points added."""
    # Each 10000-cent order earns 100 points
    item = _product(client, 10000, stock=100)
    orders_needed = (points + 99) // 100  # ceiling division
    for _ in range(orders_needed):
        _order(client, customer, [(item, 1)])
    return _points(client, customer)


def test_redeem_points_reduces_total_after_discount(client):
    """Points are applied on the discounted total."""
    customer = _customer(client)
    _code(client, "SAVE10", 10)
    item = _product(client, 1000)
    _give_points(client, customer, 100)

    order = _order(client, customer, [(item, 1)], code="SAVE10", points_to_redeem=50).json()
    assert order["subtotal_cents"] == 1000
    assert order["discount_cents"] == 100
    assert order["total_cents"] == 850  # 900 - 50
    assert order["points_redeemed"] == 50
    assert order["points_earned"] == 9   # earned on 900 (post-discount, pre-redemption)
    assert _points(client, customer) >= 59  # had at least 100, -50 + 9


def test_redeem_points_without_code(client):
    """Points work without a discount code."""
    customer = _customer(client)
    item = _product(client, 1000)
    _give_points(client, customer, 50)

    order = _order(client, customer, [(item, 1)], points_to_redeem=30).json()
    assert order["subtotal_cents"] == 1000
    assert order["discount_cents"] == 0
    assert order["total_cents"] == 970
    assert order["points_redeemed"] == 30
    assert order["points_earned"] == 10  # earned on 1000
    assert _points(client, customer) >= 30


def test_insufficient_points_rejected_409(client):
    """Cannot redeem more points than customer has."""
    customer = _customer(client)
    item = _product(client, 1000)
    # Customer has 0 points
    resp = _order(client, customer, [(item, 1)], points_to_redeem=10)
    assert resp.status_code == 409
    assert "Insufficient loyalty points" in resp.json()["detail"]
    assert _points(client, customer) == 0


def test_points_exceed_order_total_rejected_409(client):
    """Cannot redeem more points than the post-discount total."""
    customer = _customer(client)
    item = _product(client, 50)
    _give_points(client, customer, 100)

    resp = _order(client, customer, [(item, 1)], points_to_redeem=100)
    assert resp.status_code == 409
    assert "Points exceed order total" in resp.json()["detail"]
    assert _points(client, customer) >= 100


def test_points_redeemed_zero_when_not_provided(client):
    """Omitting points_to_redeem defaults to 0, no behaviour change."""
    customer = _customer(client)
    item = _product(client, 1000)
    _give_points(client, customer, 50)

    order = _order(client, customer, [(item, 1)]).json()  # no points_to_redeem
    assert order["points_redeemed"] == 0
    assert order["total_cents"] == 1000
    assert order["points_earned"] == 10
    assert _points(client, customer) >= 60


def test_points_redeemed_field_in_response(client):
    """Order response includes points_redeemed field."""
    customer = _customer(client)
    item = _product(client, 1000)
    _give_points(client, customer, 20)

    order = _order(client, customer, [(item, 1)], points_to_redeem=10).json()
    assert "points_redeemed" in order
    assert order["points_redeemed"] == 10

    # Also check GET /orders/{id}
    fetched = client.get(f"/orders/{order['id']}").json()
    assert fetched["points_redeemed"] == 10


def test_redeemed_points_deducted_only_on_success(client):
    """Rejected orders (stock) do not consume points."""
    customer = _customer(client)
    item = _product(client, 1000, stock=1)
    _give_points(client, customer, 50)

    # First order succeeds
    assert _order(client, customer, [(item, 1)], points_to_redeem=10).status_code == 201
    points_after_first = _points(client, customer)

    # Second order fails (insufficient stock)
    assert _order(client, customer, [(item, 1)], points_to_redeem=10).status_code == 409
    # Points unchanged
    assert _points(client, customer) == points_after_first


def test_redeemed_points_not_deducted_on_expired_code(client):
    """Rejected orders (expired code) do not consume points."""
    customer = _customer(client)
    item = _product(client, 1000)
    initial_points = _give_points(client, customer, 50)

    _code(client, "OLD", 10, expires_at="2025-01-01T00:00:00Z")
    resp = _order(client, customer, [(item, 1)], code="OLD", points_to_redeem=10)
    assert resp.status_code == 409
    assert _points(client, customer) == initial_points


def test_redeemed_points_not_deducted_on_unknown_code(client):
    """Rejected orders (unknown code) do not consume points."""
    customer = _customer(client)
    item = _product(client, 1000)
    initial_points = _give_points(client, customer, 50)

    resp = _order(client, customer, [(item, 1)], code="NOPE", points_to_redeem=10)
    assert resp.status_code == 404
    assert _points(client, customer) == initial_points


def test_redeem_with_code_and_points_combined(client):
    """Code discount and points redemption work together correctly."""
    customer = _customer(client)
    _code(client, "SAVE20", 20)
    item = _product(client, 5000)  # subtotal 5000
    _give_points(client, customer, 500)

    # Subtotal 5000, 20% = 1000 discount, total 4000
    # Redeem 500 points -> total 3500
    order = _order(client, customer, [(item, 1)], code="SAVE20", points_to_redeem=500).json()
    assert order["subtotal_cents"] == 5000
    assert order["discount_cents"] == 1000
    assert order["total_cents"] == 3500
    assert order["points_redeemed"] == 500
    assert order["points_earned"] == 40  # earned on 4000 (post-discount, pre-redemption)
    assert _points(client, customer) >= 40


def test_points_to_redeem_zero_is_allowed(client):
    """points_to_redeem=0 works and earns points normally."""
    customer = _customer(client)
    item = _product(client, 1000)
    _give_points(client, customer, 10)

    order = _order(client, customer, [(item, 1)], points_to_redeem=0).json()
    assert order["points_redeemed"] == 0
    assert order["total_cents"] == 1000
    assert order["points_earned"] == 10
    assert _points(client, customer) >= 20


def test_negative_points_to_redeem_is_422(client):
    """Negative points_to_redeem is rejected by validation."""
    customer = _customer(client)
    item = _product(client, 1000)
    resp = client.post("/orders", json={
        "customer_id": customer["id"],
        "items": [{"product_id": item["id"], "quantity": 1}],
        "points_to_redeem": -1,
    })
    assert resp.status_code == 422


def test_points_earned_calculated_on_pre_redemption_total(client):
    """points_earned is based on post-discount total, not post-redemption."""
    customer = _customer(client)
    item = _product(client, 2000)
    _give_points(client, customer, 600)  # Enough to redeem 500

    order = _order(client, customer, [(item, 1)], points_to_redeem=500).json()
    # subtotal 2000, no discount, total 2000 before redemption
    # points_earned = 2000 // 100 = 20 (not 1500 // 100 = 15)
    assert order["points_earned"] == 20
    assert order["total_cents"] == 1500
    assert order["points_redeemed"] == 500


def test_customer_points_cannot_go_negative(client):
    """Customer loyalty_points has CHECK constraint >= 0."""
    customer = _customer(client)
    item = _product(client, 1000)
    # Give exactly 5 points by using a small order
    # Actually, minimum order earns 10 points (1000 cents)
    # So we can't have exactly 5. Test with 10 points, try to redeem 20.
    _give_points(client, customer, 10)  # Gives at least 100 points

    # Try to redeem more than customer has
    resp = _order(client, customer, [(item, 1)], points_to_redeem=200)
    assert resp.status_code == 409
    assert "Insufficient loyalty points" in resp.json()["detail"]
    assert _points(client, customer) >= 100  # unchanged


def test_redeem_all_points_works(client):
    """Customer can redeem all their points if order total allows."""
    customer = _customer(client)
    item = _product(client, 500)
    initial = _give_points(client, customer, 50)  # At least 50 points

    # Redeem all points (up to order total of 500)
    order = _order(client, customer, [(item, 1)], points_to_redeem=initial).json()
    assert order["points_redeemed"] == initial
    assert order["total_cents"] == 500 - initial
    assert _points(client, customer) == order["points_earned"]  # only earned points remain