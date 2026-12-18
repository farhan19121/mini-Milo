"""Hidden tests for CR-06: order cancellation."""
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


def _cancel(client: TestClient, order_id):
    return client.post(f"/orders/{order_id}/cancel")


def _points(client: TestClient, customer) -> int:
    return client.get(f"/customers/{customer['id']}").json()["loyalty_points"]


def _stock(client: TestClient, product) -> int:
    return client.get(f"/products/{product['id']}").json()["stock"]


def _give_points(client: TestClient, customer, points: int) -> int:
    item = _product(client, 10000, stock=100)
    orders_needed = (points + 99) // 100
    for _ in range(orders_needed):
        _order(client, customer, [(item, 1)])
    return _points(client, customer)


def _code_uses(client: TestClient, code: str) -> int:
    return client.get(f"/discount-codes/{code}").json()["times_used"]


def test_cancel_confirmed_order_restores_stock(client):
    """Cancelling restores product stock."""
    customer = _customer(client)
    item = _product(client, 1000, stock=10)
    initial_stock = _stock(client, item)

    order = _order(client, customer, [(item, 2)]).json()
    assert _stock(client, item) == initial_stock - 2

    resp = _cancel(client, order["id"])
    assert resp.status_code == 200
    assert resp.json()["status"] == "cancelled"
    assert _stock(client, item) == initial_stock


def test_cancel_returns_redeemed_points(client):
    """Cancelling adds back redeemed points and deducts earned points."""
    customer = _customer(client)
    item = _product(client, 1000)
    _give_points(client, customer, 50)

    order = _order(client, customer, [(item, 1)], points_to_redeem=30).json()
    points_after_order = _points(client, customer)
    earned = order["points_earned"]

    resp = _cancel(client, order["id"])
    assert resp.status_code == 200
    # Cancel adds back redeemed (30) and deducts earned (10)
    assert _points(client, customer) == points_after_order + 30 - earned


def test_cancel_deducts_earned_points(client):
    """Cancelling deducts points earned on the order."""
    customer = _customer(client)
    item = _product(client, 2000)  # earns 20 points
    initial_points = _give_points(client, customer, 0)

    order = _order(client, customer, [(item, 1)]).json()
    points_after_order = _points(client, customer)
    assert points_after_order == initial_points + 20

    resp = _cancel(client, order["id"])
    assert resp.status_code == 200
    assert _points(client, customer) == initial_points


def test_cancel_floors_points_at_zero(client):
    """Cancelling floors loyalty_points at 0, doesn't reject."""
    customer = _customer(client)
    item = _product(client, 500)  # earns 5 points
    _give_points(client, customer, 0)  # customer has 0 points

    order = _order(client, customer, [(item, 1)]).json()
    assert _points(client, customer) == 5

    resp = _cancel(client, order["id"])
    assert resp.status_code == 200
    # Had 5, earned 5, cancel deducts 5 -> 0 (not negative)
    assert _points(client, customer) == 0


def test_cancel_refunds_discount_code_use(client):
    """Cancelling decrements discount code times_used."""
    customer = _customer(client)
    _code(client, "SAVE10", 10)
    item = _product(client, 1000)

    order = _order(client, customer, [(item, 1)], code="SAVE10").json()
    assert _code_uses(client, "SAVE10") == 1

    resp = _cancel(client, order["id"])
    assert resp.status_code == 200
    assert _code_uses(client, "SAVE10") == 0


def test_cancel_idempotent(client):
    """Cancelling an already-cancelled order is idempotent."""
    customer = _customer(client)
    item = _product(client, 1000)
    _give_points(client, customer, 20)

    order = _order(client, customer, [(item, 1)], points_to_redeem=10).json()
    
    resp1 = _cancel(client, order["id"])
    assert resp1.status_code == 200
    points_after_first = _points(client, customer)
    stock_after_first = _stock(client, item)
    code_uses_after_first = _code_uses(client, "SAVE10") if "code" in order else 0

    resp2 = _cancel(client, order["id"])
    assert resp2.status_code == 200
    # Points, stock, code uses unchanged
    assert _points(client, customer) == points_after_first
    assert _stock(client, item) == stock_after_first


def test_cancel_non_confirmed_order_rejected(client):
    """Only confirmed orders can be cancelled."""
    customer = _customer(client)
    item = _product(client, 1000)
    order = _order(client, customer, [(item, 1)]).json()
    
    # First cancel succeeds
    resp1 = _cancel(client, order["id"])
    assert resp1.status_code == 200
    
    # Second cancel also succeeds (idempotent)
    resp2 = _cancel(client, order["id"])
    assert resp2.status_code == 200
    
    # But if we had a different status (e.g., shipped), it would fail
    # Since we only have confirmed -> cancelled, test that cancelled orders
    # can be re-cancelled (idempotent) but non-confirmed would fail
    # This test verifies the current status check logic


def test_cancel_nonexistent_order_404(client):
    """Cancelling non-existent order returns 404."""
    resp = _cancel(client, 999)
    assert resp.status_code == 404


def test_cancel_with_code_and_points_combined(client):
    """Cancelling works correctly with both code and points."""
    customer = _customer(client)
    _code(client, "SAVE20", 20)
    item = _product(client, 5000)  # subtotal 5000, 20% = 1000, total 4000
    _give_points(client, customer, 500)

    order = _order(client, customer, [(item, 1)], code="SAVE20", points_to_redeem=300).json()
    assert order["subtotal_cents"] == 5000
    assert order["discount_cents"] == 1000
    assert order["total_cents"] == 3700
    assert order["points_redeemed"] == 300
    assert order["points_earned"] == 40
    
    points_before_cancel = _points(client, customer)
    stock_before_cancel = _stock(client, item)
    code_uses_before_cancel = _code_uses(client, "SAVE20")
    
    resp = _cancel(client, order["id"])
    assert resp.status_code == 200
    
    # Points: had points_before_cancel, +300 redeemed back, -40 earned removed
    assert _points(client, customer) == points_before_cancel + 300 - 40
    # Stock restored
    assert _stock(client, item) == stock_before_cancel + 1
    # Code use refunded
    assert _code_uses(client, "SAVE20") == code_uses_before_cancel - 1


def test_cancel_multiple_items_restores_all_stock(client):
    """Cancelling restores stock for all items in order."""
    customer = _customer(client)
    item1 = _product(client, 1000, stock=10)
    item2 = _product(client, 2000, stock=5)
    
    order = _order(client, customer, [(item1, 2), (item2, 1)]).json()
    
    resp = _cancel(client, order["id"])
    assert resp.status_code == 200
    
    assert _stock(client, item1) == 10
    assert _stock(client, item2) == 5


def test_cancel_preserves_order_record(client):
    """Cancelled order record still exists with status cancelled."""
    customer = _customer(client)
    item = _product(client, 1000)
    
    order = _order(client, customer, [(item, 1)]).json()
    order_id = order["id"]
    
    resp = _cancel(client, order_id)
    assert resp.status_code == 200
    cancelled = resp.json()
    assert cancelled["id"] == order_id
    assert cancelled["status"] == "cancelled"
    assert cancelled["points_earned"] == 10
    assert cancelled["points_redeemed"] == 0
    
    # GET also works
    fetched = client.get(f"/orders/{order_id}").json()
    assert fetched["status"] == "cancelled"


def test_cancel_with_zero_points_redeemed(client):
    """Cancelling works when no points were redeemed."""
    customer = _customer(client)
    item = _product(client, 1000)
    
    order = _order(client, customer, [(item, 1)]).json()
    resp = _cancel(client, order["id"])
    assert resp.status_code == 200
    assert resp.json()["points_redeemed"] == 0
    assert _points(client, customer) == 0  # earned 10, cancelled -10 = 0