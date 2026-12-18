"""Hidden tests for CR-10: partial refunds."""
from fastapi.testclient import TestClient


def _customer(client: TestClient, email="buyer@example.com") -> dict:
    resp = client.post("/customers", json={"email": email, "name": "Buyer"})
    assert resp.status_code == 201
    return resp.json()


def _product(client: TestClient, price=1000, stock=50, category="general") -> dict:
    resp = client.post(
        "/products",
        json={"name": "Item", "price_cents": price, "stock": stock, "category": category},
    )
    assert resp.status_code == 201
    return resp.json()


def _code(client: TestClient, code="SAVE10", percent_off=10, **kwargs):
    body = {"code": code, "percent_off": percent_off}
    body.update(kwargs)
    resp = client.post("/discount-codes", json=body)
    assert resp.status_code == 201
    return resp.json()


def _promotion(client: TestClient, **kwargs):
    body = {"kind": "buy_2_get_1_free"}
    body.update(kwargs)
    return client.post("/promotions", json=body)


def _order(client: TestClient, customer, items, code=None, tax_region=None):
    body = {
        "customer_id": customer["id"],
        "items": [{"product_id": p["id"], "quantity": q} for p, q in items],
    }
    if code is not None:
        body["code"] = code
    if tax_region is not None:
        body["tax_region"] = tax_region
    return client.post("/orders", json=body)


def _refund(client: TestClient, order, product, quantity):
    return client.post(
        f"/orders/{order['id']}/refund",
        json={"product_id": product["id"], "quantity": quantity},
    )


def test_refund_proportional_share(client):
    """Refund = floor(total * line / subtotal) of the charged total."""
    customer = _customer(client)
    _code(client, "SAVE10", 10)
    general = _product(client, 1000, category="general")
    food = _product(client, 500, category="food")

    order = _order(client, customer, [(general, 1), (food, 1)], code="SAVE10",
                   tax_region="standard").json()
    assert order["total_cents"] == 1463
    assert order["refunded_cents"] == 0

    resp = _refund(client, order, food, 1)
    assert resp.status_code == 200
    body = resp.json()
    assert body["refunded_cents"] == 487  # floor(1463 * 500 / 1500)
    assert body["total_cents"] == 1463  # charged total unchanged
    assert body["status"] == "confirmed"


def test_refunds_accumulate(client):
    """Two partial refunds accumulate; floor rounding applies per refund."""
    customer = _customer(client)
    _code(client, "SAVE10", 10)
    general = _product(client, 1000, category="general")
    food = _product(client, 500, category="food")

    order = _order(client, customer, [(general, 1), (food, 1)], code="SAVE10",
                   tax_region="standard").json()
    _refund(client, order, food, 1)
    second = _refund(client, order, general, 1).json()
    assert second["refunded_cents"] == 487 + 975  # floor(1463*1000/1500) = 975


def test_single_line_refunds_exactly(client):
    """When line == subtotal the refund equals the charged total."""
    customer = _customer(client)
    item = _product(client, 1000, category="general")

    order = _order(client, customer, [(item, 1)], tax_region="standard").json()
    assert order["total_cents"] == 1100
    body = _refund(client, order, item, 1).json()
    assert body["refunded_cents"] == 1100


def test_refund_quantity_limit(client):
    """Cannot refund more than ordered, and not after exhaustion."""
    customer = _customer(client)
    item = _product(client, 1000, stock=10)

    order = _order(client, customer, [(item, 2)]).json()
    assert _refund(client, order, item, 3).status_code == 409
    assert _refund(client, order, item, 2).status_code == 200
    resp = _refund(client, order, item, 1)
    assert resp.status_code == 409
    assert "exceeds ordered quantity" in resp.json()["detail"]


def test_refund_partial_then_remaining(client):
    """Refunding part of a line leaves the rest refundable."""
    customer = _customer(client)
    item = _product(client, 1000, stock=10)

    order = _order(client, customer, [(item, 3)]).json()
    first = _refund(client, order, item, 1).json()
    assert first["refunded_cents"] == 1000
    second = _refund(client, order, item, 2).json()
    assert second["refunded_cents"] == 3000


def test_product_not_in_order_409(client):
    customer = _customer(client)
    ordered = _product(client, 1000)
    stranger = _product(client, 500)

    order = _order(client, customer, [(ordered, 1)]).json()
    resp = _refund(client, order, stranger, 1)
    assert resp.status_code == 409
    assert "not part of this order" in resp.json()["detail"]


def test_refund_on_cancelled_order_409(client):
    customer = _customer(client)
    item = _product(client, 1000)

    order = _order(client, customer, [(item, 1)]).json()
    cancelled = client.post(f"/orders/{order['id']}/cancel").json()
    assert cancelled["status"] == "cancelled"

    resp = _refund(client, cancelled, item, 1)
    assert resp.status_code == 409
    assert "Only confirmed orders can be refunded" in resp.json()["detail"]


def test_refund_unknown_order_404(client):
    customer = _customer(client)
    item = _product(client, 1000)
    resp = _refund(client, {"id": 999}, item, 1)
    assert resp.status_code == 404


def test_refund_invalid_quantity_422(client):
    customer = _customer(client)
    item = _product(client, 1000)
    order = _order(client, customer, [(item, 1)]).json()

    assert _refund(client, order, item, 0).status_code == 422
    assert _refund(client, order, item, -1).status_code == 422


def test_refunded_cents_persisted_in_get(client):
    customer = _customer(client)
    item = _product(client, 1000)

    order = _order(client, customer, [(item, 1)]).json()
    assert order["refunded_cents"] == 0  # default on plain orders
    _refund(client, order, item, 1)
    fetched = client.get(f"/orders/{order['id']}").json()
    assert fetched["refunded_cents"] == 1000


def test_zero_subtotal_refund_is_zero(client):
    customer = _customer(client)
    item = _product(client, 0)

    order = _order(client, customer, [(item, 1)]).json()
    assert order["total_cents"] == 0
    body = _refund(client, order, item, 1).json()
    assert body["refunded_cents"] == 0


def test_refund_does_not_restore_stock_or_points(client):
    """Refunds are money-only: stock stays decremented, points untouched."""
    customer = _customer(client)
    item = _product(client, 1000, stock=5)

    order = _order(client, customer, [(item, 1)]).json()
    points_after_order = client.get(f"/customers/{customer['id']}").json()["loyalty_points"]
    _refund(client, order, item, 1)

    assert client.get(f"/products/{item['id']}").json()["stock"] == 4
    points = client.get(f"/customers/{customer['id']}").json()["loyalty_points"]
    assert points == points_after_order


def test_refund_uses_promoted_total(client):
    """The refund base is the charged total including promotion effects."""
    customer = _customer(client)
    item = _product(client, 1000)
    _promotion(client, product_id=item["id"])

    order = _order(client, customer, [(item, 3)]).json()
    assert order["total_cents"] == 2000  # promotion 1000
    body = _refund(client, order, item, 1).json()
    assert body["refunded_cents"] == 666  # floor(2000 * 1000 / 3000)


def test_rejected_refund_writes_nothing(client):
    """A rejected refund leaves refunded_cents and stock alone."""
    customer = _customer(client)
    item = _product(client, 1000, stock=10)

    order = _order(client, customer, [(item, 2)]).json()
    assert _refund(client, order, item, 5).status_code == 409
    fetched = client.get(f"/orders/{order['id']}").json()
    assert fetched["refunded_cents"] == 0