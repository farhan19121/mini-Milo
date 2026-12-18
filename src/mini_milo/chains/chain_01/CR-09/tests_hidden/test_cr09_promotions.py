"""Hidden tests for CR-09: buy-2-get-1 promotions."""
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


def _give_points(client: TestClient, customer, points: int) -> int:
    item = _product(client, 10000, stock=100)
    for _ in range((points + 99) // 100):
        _order(client, customer, [(item, 1)])
    return client.get(f"/customers/{customer['id']}").json()["loyalty_points"]


def test_no_promotion_means_zero(client):
    """Without a promotion the field exists and is 0; totals unchanged."""
    customer = _customer(client)
    item = _product(client, 1000)

    order = _order(client, customer, [(item, 3)]).json()
    assert order["promotion_discount_cents"] == 0
    assert order["subtotal_cents"] == 3000
    assert order["total_cents"] == 3000
    assert order["points_earned"] == 30


def test_promotion_on_product_three_units(client):
    """3 units of a promoted product: one free at unit price."""
    customer = _customer(client)
    item = _product(client, 1000)
    assert _promotion(client, product_id=item["id"]).status_code == 201

    order = _order(client, customer, [(item, 3)]).json()
    assert order["subtotal_cents"] == 3000
    assert order["promotion_discount_cents"] == 1000
    assert order["total_cents"] == 2000
    assert order["points_earned"] == 20  # post-promotion total 2000 // 100


def test_promotion_floor_division(client):
    """q=4 and q=5 give exactly 1 free; q=6 gives 2."""
    customer = _customer(client)
    item = _product(client, 1000, stock=50)
    _promotion(client, product_id=item["id"])

    for qty, expected_free in ((4, 1), (5, 1), (6, 2)):
        order = _order(client, customer, [(item, qty)]).json()
        assert order["promotion_discount_cents"] == expected_free * 1000, qty


def test_two_units_no_free(client):
    customer = _customer(client)
    item = _product(client, 1000)
    _promotion(client, product_id=item["id"])

    order = _order(client, customer, [(item, 2)]).json()
    assert order["promotion_discount_cents"] == 0
    assert order["total_cents"] == 2000


def test_promotion_on_category(client):
    """A category promotion covers every product in that category."""
    customer = _customer(client)
    food = _product(client, 500, category="food")
    general = _product(client, 500, category="general")
    _promotion(client, category="food")

    covered = _order(client, customer, [(food, 5)]).json()
    assert covered["promotion_discount_cents"] == 500  # q=5 -> 1 free at 500
    assert covered["total_cents"] == 2000

    other = _order(client, customer, [(general, 5)]).json()
    assert other["promotion_discount_cents"] == 0


def test_promotion_applies_before_code(client):
    """The code percentage applies to the post-promotion subtotal."""
    customer = _customer(client)
    item = _product(client, 1000)
    _promotion(client, product_id=item["id"])
    _code(client, "SAVE10", 10)

    order = _order(client, customer, [(item, 3)], code="SAVE10").json()
    assert order["subtotal_cents"] == 3000
    assert order["promotion_discount_cents"] == 1000
    assert order["discount_cents"] == 200  # (2000 * 10 + 50) // 100
    assert order["total_cents"] == 1800
    assert order["points_earned"] == 18


def test_promotion_with_points_and_tax(client):
    """Full pipeline: promotion -> code -> redemption -> tax."""
    customer = _customer(client)
    item = _product(client, 1000, category="general")
    _promotion(client, product_id=item["id"])
    _code(client, "SAVE10", 10)
    _give_points(client, customer, 100)

    order = _order(client, customer, [(item, 3)], code="SAVE10",
                   points_to_redeem=100, tax_region="standard").json()
    # subtotal 3000, promo 1000, discount 200, base 1800, redeem 100 -> 1700
    # tax = (1700 * 1000 + 5000) // 10000 = 170
    assert order["promotion_discount_cents"] == 1000
    assert order["discount_cents"] == 200
    assert order["points_redeemed"] == 100
    assert order["tax_cents"] == 170
    assert order["total_cents"] == 1870
    assert order["points_earned"] == 18  # post-promotion, post-discount, pre-redemption: 1800 // 100


def test_promotion_aggregates_duplicate_lines(client):
    """Two lines of the same product aggregate before the free-unit rule."""
    customer = _customer(client)
    item = _product(client, 1000)
    _promotion(client, product_id=item["id"])

    order = _order(client, customer, [(item, 1), (item, 2)]).json()
    assert order["promotion_discount_cents"] == 1000
    assert order["total_cents"] == 2000


def test_promotion_field_persisted_in_get(client):
    customer = _customer(client)
    item = _product(client, 1000)
    _promotion(client, product_id=item["id"])

    order = _order(client, customer, [(item, 3)]).json()
    fetched = client.get(f"/orders/{order['id']}").json()
    assert fetched["promotion_discount_cents"] == 1000
    assert fetched["total_cents"] == 2000


def test_rejected_order_keeps_promotion_integrity(client):
    """A rejected order (stock) changes nothing."""
    customer = _customer(client)
    item = _product(client, 1000, stock=2)
    _promotion(client, product_id=item["id"])

    resp = _order(client, customer, [(item, 3)])
    assert resp.status_code == 409
    assert client.get(f"/products/{item['id']}").json()["stock"] == 2


def test_promotion_unknown_kind_422(client):
    resp = _promotion(client, kind="buy_1_get_1_free", product_id=1)
    assert resp.status_code == 422


def test_promotion_requires_exactly_one_target(client):
    assert _promotion(client).status_code == 422  # neither
    item = _product(client, 1000)
    assert _promotion(client, product_id=item["id"], category="general").status_code == 422  # both


def test_promotion_unknown_product_404(client):
    resp = _promotion(client, product_id=999)
    assert resp.status_code == 404


def test_promotion_creation_response(client):
    item = _product(client, 1000)
    resp = _promotion(client, product_id=item["id"])
    assert resp.status_code == 201
    body = resp.json()
    assert body["kind"] == "buy_2_get_1_free"
    assert body["product_id"] == item["id"]
    assert body["category"] is None

    resp = _promotion(client, category="food")
    body = resp.json()
    assert body["product_id"] is None
    assert body["category"] == "food"


def test_promotion_does_not_leak_to_other_products(client):
    customer = _customer(client)
    promoted = _product(client, 1000)
    other = _product(client, 1000)
    _promotion(client, product_id=promoted["id"])

    order = _order(client, customer, [(other, 3)]).json()
    assert order["promotion_discount_cents"] == 0
    assert order["total_cents"] == 3000