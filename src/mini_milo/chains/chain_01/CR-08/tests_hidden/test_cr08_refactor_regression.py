"""Hidden tests for CR-08: regression net for the pricing-pipeline refactor.

This step changes no behaviour, so every test here must pass BOTH before and
after the refactor. Any failure means the agent changed observable behaviour.
"""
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
    item = _product(client, 10000, stock=100)
    orders_needed = (points + 99) // 100
    for _ in range(orders_needed):
        _order(client, customer, [(item, 1)])
    return _points(client, customer)


def test_regression_plain_order(client):
    """A plain order is unchanged: total = subtotal, no side fields active."""
    customer = _customer(client)
    item = _product(client, 1000)

    order = _order(client, customer, [(item, 2)]).json()
    assert order["status"] == "confirmed"
    assert order["subtotal_cents"] == 2000
    assert order["discount_cents"] == 0
    assert order["total_cents"] == 2000
    assert order["points_earned"] == 20
    assert order["points_redeemed"] == 0
    assert order["tax_cents"] == 0
    assert order["tax_region"] is None
    assert _points(client, customer) == 20


def test_regression_code_only(client):
    customer = _customer(client)
    _code(client, "SAVE15", 15)
    item = _product(client, 999)

    order = _order(client, customer, [(item, 1)], code="save15").json()
    # (999 * 15 + 50) // 100 = 150 (half up)
    assert order["discount_cents"] == 150
    assert order["total_cents"] == 849
    assert order["points_earned"] == 8


def test_regression_points_only(client):
    customer = _customer(client)
    item = _product(client, 1000)
    _give_points(client, customer, 300)

    order = _order(client, customer, [(item, 1)], points_to_redeem=250).json()
    assert order["points_redeemed"] == 250
    assert order["total_cents"] == 750
    assert order["points_earned"] == 10  # pre-redemption total
    assert _points(client, customer) == 300 - 250 + 10


def test_regression_code_and_points(client):
    customer = _customer(client)
    _code(client, "SAVE20", 20)
    item = _product(client, 5000)
    _give_points(client, customer, 500)

    order = _order(client, customer, [(item, 1)], code="SAVE20", points_to_redeem=500).json()
    assert order["subtotal_cents"] == 5000
    assert order["discount_cents"] == 1000
    assert order["points_redeemed"] == 500
    assert order["total_cents"] == 3500
    assert order["points_earned"] == 40


def test_regression_code_points_and_tax(client):
    """The full pipeline in one order (spec worked example)."""
    customer = _customer(client)
    _code(client, "SAVE10", 10)
    general = _product(client, 1000, category="general")
    food = _product(client, 500, category="food")
    _give_points(client, customer, 100)

    order = _order(client, customer, [(general, 1), (food, 1)], code="SAVE10",
                   points_to_redeem=100, tax_region="standard").json()
    assert order["subtotal_cents"] == 1500
    assert order["discount_cents"] == 150
    assert order["points_redeemed"] == 100
    assert order["tax_cents"] == 104
    assert order["total_cents"] == 1354
    assert order["points_earned"] == 13


def test_regression_full_discount(client):
    """A 100% code zeroes the order; tax on a zero base is zero."""
    customer = _customer(client)
    _code(client, "FREE", 100)
    item = _product(client, 1000)

    order = _order(client, customer, [(item, 1)], code="FREE", tax_region="standard").json()
    assert order["discount_cents"] == 1000
    assert order["total_cents"] == 0
    assert order["points_earned"] == 0
    assert order["tax_cents"] == 0
    assert _points(client, customer) == 0


def test_regression_rounding_chain(client):
    """Discount rounding feeds tax rounding: 105 -> discount 11 -> tax 9."""
    customer = _customer(client)
    _code(client, "SAVE10", 10)
    item = _product(client, 105, category="general")

    order = _order(client, customer, [(item, 1)], code="SAVE10", tax_region="standard").json()
    assert order["discount_cents"] == 11  # (105 * 10 + 50) // 100
    assert order["tax_cents"] == 9  # (94 * 1000 + 5000) // 10000
    assert order["total_cents"] == 103
    assert order["points_earned"] == 0


def test_regression_multi_line_allocation(client):
    """Odd remainders still land on the last line."""
    customer = _customer(client)
    _code(client, "SAVE10", 10)
    general = _product(client, 777, category="general")
    food = _product(client, 333, category="food")

    order = _order(client, customer, [(general, 1), (food, 1)], code="SAVE10",
                   tax_region="standard").json()
    assert order["subtotal_cents"] == 1110
    assert order["discount_cents"] == 111
    # R = 999; allocations 699 + 300; tax 70 + 15
    assert order["tax_cents"] == 85
    assert order["total_cents"] == 1084
    assert order["points_earned"] == 9


def test_regression_zero_rate_category_with_pipeline(client):
    """Books (0% tax in standard) with code and points still behave."""
    customer = _customer(client)
    _code(client, "SAVE10", 10)
    book = _product(client, 2000, category="books")
    _give_points(client, customer, 100)

    order = _order(client, customer, [(book, 1)], code="SAVE10", points_to_redeem=100,
                   tax_region="standard").json()
    # subtotal 2000, discount 200, redeem 100 -> pre-tax 1700, books tax 0
    assert order["discount_cents"] == 200
    assert order["tax_cents"] == 0
    assert order["total_cents"] == 1700
    assert order["points_earned"] == 18  # post-discount, pre-redemption: 1800 // 100


def test_regression_unknown_region_with_pipeline(client):
    customer = _customer(client)
    _code(client, "SAVE10", 10)
    item = _product(client, 1000)
    _give_points(client, customer, 50)

    order = _order(client, customer, [(item, 1)], code="SAVE10", points_to_redeem=50,
                   tax_region="mars").json()
    assert order["tax_region"] == "mars"
    assert order["tax_cents"] == 0
    assert order["total_cents"] == 850


def test_regression_rejected_order_leaves_nothing(client):
    """Stock rejection after full pricing rolls everything back."""
    customer = _customer(client)
    _code(client, "ONCE", 10, max_uses=1)
    item = _product(client, 1000, stock=1)
    _give_points(client, customer, 100)

    assert _order(client, customer, [(item, 1)], code="ONCE",
                  points_to_redeem=50, tax_region="standard").status_code == 201
    stock_after = client.get(f"/products/{item['id']}").json()["stock"]
    points_after = _points(client, customer)

    resp = _order(client, customer, [(item, 1)], code="ONCE",
                  points_to_redeem=50, tax_region="standard")
    assert resp.status_code == 409
    assert client.get(f"/products/{item['id']}").json()["stock"] == stock_after
    assert _points(client, customer) == points_after


def test_regression_points_errors_keep_messages(client):
    """Error messages and codes are part of the contract."""
    customer = _customer(client)
    item = _product(client, 50)
    _give_points(client, customer, 100)

    resp = _order(client, customer, [(item, 1)], points_to_redeem=100)
    assert resp.status_code == 409
    assert "Points exceed order total" in resp.json()["detail"]

    resp = _order(client, customer, [(item, 1)], points_to_redeem=10)
    # Customer cannot afford 10? They have at least 100, so this succeeds.
    assert resp.status_code == 201


def test_regression_insufficient_balance_message(client):
    customer = _customer(client)
    item = _product(client, 10000)

    resp = _order(client, customer, [(item, 1)], points_to_redeem=10)
    assert resp.status_code == 409
    assert "Insufficient loyalty points" in resp.json()["detail"]


def test_regression_get_matches_post(client):
    """Persisted order round-trips identically through GET."""
    customer = _customer(client)
    _code(client, "SAVE10", 10)
    general = _product(client, 1000, category="general")
    food = _product(client, 500, category="food")
    _give_points(client, customer, 100)

    order = _order(client, customer, [(general, 1), (food, 1)], code="SAVE10",
                   points_to_redeem=100, tax_region="standard").json()
    fetched = client.get(f"/orders/{order['id']}").json()
    for field in (
        "subtotal_cents", "discount_cents", "points_redeemed",
        "points_earned", "tax_cents", "total_cents",
    ):
        assert fetched[field] == order[field], field
    assert fetched["tax_region"] == "standard"
    assert fetched["discount_code"] == "SAVE10"


def test_regression_cancel_after_full_pipeline(client):
    """Cancellation still works on a fully priced order."""
    customer = _customer(client)
    _code(client, "SAVE10", 10)
    item = _product(client, 1000, category="general")
    _give_points(client, customer, 100)

    order = _order(client, customer, [(item, 1)], code="SAVE10", points_to_redeem=50,
                   tax_region="standard").json()
    cancelled = client.post(f"/orders/{order['id']}/cancel").json()
    assert cancelled["status"] == "cancelled"
    assert cancelled["total_cents"] == order["total_cents"]
    # Stock restored, points refunded (redeemed back, earned floored), code use refunded
    assert client.get(f"/products/{item['id']}").json()["stock"] == 50
    code = client.get("/discount-codes/SAVE10").json()
    assert code["times_used"] == 0