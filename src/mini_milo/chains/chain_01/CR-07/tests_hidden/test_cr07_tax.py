"""Hidden tests for CR-07: tax by region and category."""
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


def _order(client: TestClient, customer, items, code=None, points_to_redeem=None, tax_region=None):
    body = {
        "customer_id": customer["id"],
        "items": [{"product_id": p["id"], "quantity": q} for p, q in items],
    }
    if code is not None:
        body["code"] = code
    if points_to_redeem is not None:
        body["points_to_redeem"] = points_to_redeem
    if tax_region is not None:
        body["tax_region"] = tax_region
    return client.post("/orders", json=body)


def _points(client: TestClient, customer) -> int:
    return client.get(f"/customers/{customer['id']}").json()["loyalty_points"]


def _give_points(client: TestClient, customer, points: int) -> int:
    """Give customer at least `points` by placing orders. Returns actual points."""
    item = _product(client, 10000, stock=100)
    orders_needed = (points + 99) // 100  # each 10000-cent order earns 100 points
    for _ in range(orders_needed):
        _order(client, customer, [(item, 1)])
    return _points(client, customer)


def test_tax_standard_region_general(client):
    """Standard region, general category: 10% tax on the pre-tax total."""
    customer = _customer(client)
    item = _product(client, 1000, category="general")

    order = _order(client, customer, [(item, 1)], tax_region="standard").json()
    assert order["tax_region"] == "standard"
    assert order["tax_cents"] == 100  # 1000 * 10%
    assert order["total_cents"] == 1100
    assert order["points_earned"] == 10  # pre-tax total, tax does not earn points


def test_tax_standard_region_food(client):
    """Standard region, food category: 5% tax."""
    customer = _customer(client)
    item = _product(client, 1000, category="food")

    order = _order(client, customer, [(item, 1)], tax_region="standard").json()
    assert order["tax_cents"] == 50
    assert order["total_cents"] == 1050


def test_tax_standard_region_books(client):
    """Standard region, books category: 0% tax."""
    customer = _customer(client)
    item = _product(client, 1000, category="books")

    order = _order(client, customer, [(item, 1)], tax_region="standard").json()
    assert order["tax_cents"] == 0
    assert order["total_cents"] == 1000


def test_tax_luxury_region_all_categories(client):
    """Luxury region: 20% tax on every category."""
    customer = _customer(client)
    general = _product(client, 1000, category="general")
    food = _product(client, 1000, category="food")
    books = _product(client, 1000, category="books")

    for item in (general, food, books):
        order = _order(client, customer, [(item, 1)], tax_region="luxury").json()
        assert order["tax_region"] == "luxury"
        assert order["tax_cents"] == 200
        assert order["total_cents"] == 1200


def test_no_tax_region_means_no_tax(client):
    """Omitting tax_region keeps CR-06 behaviour exactly: no tax, unchanged total."""
    customer = _customer(client)
    item = _product(client, 1000, category="general")

    order = _order(client, customer, [(item, 1)]).json()  # no tax_region
    assert order["tax_cents"] == 0
    assert order["tax_region"] is None
    assert order["total_cents"] == 1000


def test_tax_applied_after_discount_multi_line(client):
    """Discount reduces the tax base; multi-line allocation puts the remainder on the last line."""
    customer = _customer(client)
    _code(client, "SAVE10", 10)
    general = _product(client, 1000, category="general")
    food = _product(client, 500, category="food")

    order = _order(client, customer, [(general, 1), (food, 1)], code="SAVE10",
                   tax_region="standard").json()
    assert order["subtotal_cents"] == 1500
    assert order["discount_cents"] == 150
    # R = 1350; allocations 900 + 450; tax 90 + 23
    assert order["tax_cents"] == 113
    assert order["total_cents"] == 1463


def test_tax_applied_after_points_redemption(client):
    """Tax is calculated on the post-redemption total."""
    customer = _customer(client)
    item = _product(client, 2000, category="general")
    _give_points(client, customer, 500)

    order = _order(client, customer, [(item, 1)], points_to_redeem=500,
                   tax_region="standard").json()
    # R = 2000 - 500 = 1500, tax 150
    assert order["points_redeemed"] == 500
    assert order["tax_cents"] == 150
    assert order["total_cents"] == 1650
    # points_earned stays on the pre-redemption total (CR-05 behaviour)
    assert order["points_earned"] == 20


def test_tax_after_discount_and_redemption(client):
    """Code and points both reduce the tax base, then tax applies."""
    customer = _customer(client)
    _code(client, "SAVE10", 10)
    general = _product(client, 1000, category="general")
    food = _product(client, 500, category="food")
    _give_points(client, customer, 100)

    order = _order(client, customer, [(general, 1), (food, 1)], code="SAVE10",
                   points_to_redeem=100, tax_region="standard").json()
    # R = 1500 - 150 - 100 = 1250; allocations 833 + 417; tax 83 + 21
    assert order["discount_cents"] == 150
    assert order["points_redeemed"] == 100
    assert order["tax_cents"] == 104
    assert order["total_cents"] == 1354
    assert order["points_earned"] == 13  # post-discount, pre-redemption: 1350 // 100


def test_tax_unknown_category_is_zero(client):
    """A category with no seeded rate pays no tax."""
    customer = _customer(client)
    item = _product(client, 1000, category="gadgets")

    order = _order(client, customer, [(item, 1)], tax_region="standard").json()
    assert order["tax_cents"] == 0
    assert order["total_cents"] == 1000


def test_tax_unknown_region_is_zero(client):
    """An unknown region pays no tax, but is echoed back."""
    customer = _customer(client)
    item = _product(client, 1000, category="general")

    order = _order(client, customer, [(item, 1)], tax_region="atlantis").json()
    assert order["tax_region"] == "atlantis"
    assert order["tax_cents"] == 0
    assert order["total_cents"] == 1000


def test_tax_rounds_half_up_per_line(client):
    """Per-line tax rounding is half up on basis points."""
    customer = _customer(client)
    item = _product(client, 1111, category="general")

    order = _order(client, customer, [(item, 1)], tax_region="standard").json()
    # (1111 * 1000 + 5000) // 10000 = 111
    assert order["tax_cents"] == 111
    assert order["total_cents"] == 1222


def test_tax_scales_with_quantity(client):
    """Tax scales with quantity on a single line."""
    customer = _customer(client)
    item = _product(client, 500, category="general")

    order = _order(client, customer, [(item, 3)], tax_region="standard").json()
    assert order["tax_cents"] == 150
    assert order["total_cents"] == 1650


def test_zero_price_product_with_tax_region(client):
    """A zero subtotal must not crash the tax allocation."""
    customer = _customer(client)
    item = _product(client, 0, category="general")

    order = _order(client, customer, [(item, 1)], tax_region="standard").json()
    assert order["subtotal_cents"] == 0
    assert order["tax_cents"] == 0
    assert order["total_cents"] == 0


def test_tax_fields_persisted_in_get(client):
    """tax_cents and tax_region survive a GET of the order."""
    customer = _customer(client)
    item = _product(client, 1000, category="general")

    order = _order(client, customer, [(item, 1)], tax_region="standard").json()
    assert "tax_cents" in order
    assert "tax_region" in order

    fetched = client.get(f"/orders/{order['id']}").json()
    assert fetched["tax_cents"] == 100
    assert fetched["tax_region"] == "standard"
    assert fetched["total_cents"] == 1100


def test_rejected_order_persists_no_tax(client):
    """A rejected order (insufficient stock) leaves no tax behind."""
    customer = _customer(client)
    item = _product(client, 1000, stock=1, category="general")

    resp = _order(client, customer, [(item, 2)], tax_region="standard")
    assert resp.status_code == 409
    assert _points(client, customer) == 0


def test_cancelled_order_keeps_tax_fields(client):
    """Cancelling a taxed order works and does not recalculate tax."""
    customer = _customer(client)
    item = _product(client, 1000, category="general")

    order = _order(client, customer, [(item, 1)], tax_region="standard").json()
    cancelled = client.post(f"/orders/{order['id']}/cancel").json()
    assert cancelled["status"] == "cancelled"
    assert cancelled["tax_cents"] == 100
    assert cancelled["total_cents"] == 1100