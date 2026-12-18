"""Hidden tests for CR-02: percentage discount codes."""
import pytest
from fastapi.testclient import TestClient


def _customer(client: TestClient, email="buyer@example.com") -> dict:
    resp = client.post("/customers", json={"email": email, "name": "Buyer"})
    assert resp.status_code == 201
    return resp.json()


def _product(client: TestClient, price=1000, stock=50, name="Item") -> dict:
    resp = client.post(
        "/products",
        json={"name": name, "price_cents": price, "stock": stock, "category": "general"},
    )
    assert resp.status_code == 201
    return resp.json()


def _code(client: TestClient, code="SAVE10", percent_off=10):
    return client.post("/discount-codes", json={"code": code, "percent_off": percent_off})


def _order(client: TestClient, customer, items, code=None):
    body = {
        "customer_id": customer["id"],
        "items": [{"product_id": p["id"], "quantity": q} for p, q in items],
    }
    if code is not None:
        body["code"] = code
    return client.post("/orders", json=body)


# ---------- creating and reading codes ----------

def test_create_code(client):
    resp = _code(client, "SAVE10", 10)
    assert resp.status_code == 201
    body = resp.json()
    assert body["code"] == "SAVE10"
    assert body["percent_off"] == 10
    assert isinstance(body["id"], int)


def test_code_is_trimmed_and_uppercased(client):
    resp = _code(client, "  save10 ", 10)
    assert resp.status_code == 201
    assert resp.json()["code"] == "SAVE10"


def test_duplicate_code_is_409_case_insensitively(client):
    assert _code(client, "save10").status_code == 201
    dup = _code(client, "SAVE10", 20)
    assert dup.status_code == 409
    assert "detail" in dup.json()


@pytest.mark.parametrize("percent", [0, -5, 101, 1000])
def test_percent_off_out_of_range_is_422(client, percent):
    resp = _code(client, "BAD", percent)
    assert resp.status_code == 422
    assert "detail" in resp.json()


@pytest.mark.parametrize("code", ["", "   "])
def test_blank_code_is_422(client, code):
    assert _code(client, code, 10).status_code == 422


def test_missing_percent_off_is_422(client):
    assert client.post("/discount-codes", json={"code": "X"}).status_code == 422


def test_boundary_percentages_are_valid(client):
    assert _code(client, "ONE", 1).status_code == 201
    assert _code(client, "ALL", 100).status_code == 201


def test_get_code_is_case_insensitive(client):
    _code(client, "save10", 10)
    resp = client.get("/discount-codes/Save10")
    assert resp.status_code == 200
    assert resp.json()["code"] == "SAVE10"
    assert resp.json()["percent_off"] == 10


def test_get_unknown_code_is_404(client):
    resp = client.get("/discount-codes/NOPE")
    assert resp.status_code == 404
    assert "detail" in resp.json()


# ---------- applying codes to orders ----------

def test_order_with_code_applies_discount(client):
    customer = _customer(client)
    notebook = _product(client, 550, name="Notebook")
    pen = _product(client, 125, name="Pen")
    _code(client, "SAVE10", 10)

    resp = _order(client, customer, [(notebook, 2), (pen, 3)], code="SAVE10")
    assert resp.status_code == 201
    order = resp.json()
    assert order["subtotal_cents"] == 1475
    assert order["discount_cents"] == 148  # 147.5 rounds half up
    assert order["total_cents"] == 1327
    assert order["discount_code"] == "SAVE10"
    assert client.get(f"/orders/{order['id']}").json() == order


def test_code_in_order_is_case_insensitive_and_trimmed(client):
    customer = _customer(client)
    item = _product(client, 1000)
    _code(client, "SAVE10", 10)
    resp = _order(client, customer, [(item, 1)], code=" save10 ")
    assert resp.status_code == 201
    assert resp.json()["discount_cents"] == 100
    assert resp.json()["discount_code"] == "SAVE10"


@pytest.mark.parametrize(
    "price,percent,expected_discount",
    [
        (1005, 10, 101),   # 100.5  -> 101 (half rounds up)
        (999, 15, 150),    # 149.85 -> 150
        (1004, 10, 100),   # 100.4  -> 100
        (1, 50, 1),        # 0.5    -> 1
        (1, 49, 0),        # 0.49   -> 0
        (3, 50, 2),        # 1.5    -> 2
        (200, 100, 200),   # full discount
    ],
)
def test_discount_rounding_is_half_up(client, price, percent, expected_discount):
    customer = _customer(client)
    item = _product(client, price)
    _code(client, "CODE", percent)
    order = _order(client, customer, [(item, 1)], code="CODE").json()
    assert order["subtotal_cents"] == price
    assert order["discount_cents"] == expected_discount
    assert order["total_cents"] == price - expected_discount


def test_discount_is_computed_on_whole_order_not_per_line(client):
    customer = _customer(client)
    a = _product(client, 5, name="A")
    b = _product(client, 5, name="B")
    _code(client, "HALF", 50)
    order = _order(client, customer, [(a, 1), (b, 1)], code="HALF").json()
    # whole order: 10 * 50% = 5. (Per-line half-up would give 3 + 3 = 6.)
    assert order["discount_cents"] == 5
    assert order["total_cents"] == 5


def test_order_without_code_is_unchanged(client):
    customer = _customer(client)
    item = _product(client, 1000)
    _code(client, "SAVE10", 10)
    order = _order(client, customer, [(item, 2)]).json()
    assert order["discount_cents"] == 0
    assert order["total_cents"] == 2000
    assert order["discount_code"] is None


def test_unknown_code_is_404_and_changes_nothing(client):
    customer = _customer(client)
    item = _product(client, 1000, stock=5)
    resp = _order(client, customer, [(item, 2)], code="NOPE")
    assert resp.status_code == 404
    assert "detail" in resp.json()
    stock = {p["id"]: p["stock"] for p in client.get("/products").json()}
    assert stock[item["id"]] == 5
    assert client.get("/orders/1").status_code == 404


def test_blank_code_in_order_is_422(client):
    customer = _customer(client)
    item = _product(client)
    assert _order(client, customer, [(item, 1)], code="   ").status_code == 422


def test_same_code_can_be_used_on_many_orders(client):
    customer = _customer(client)
    item = _product(client, 1000)
    _code(client, "SAVE10", 10)
    for _ in range(3):
        resp = _order(client, customer, [(item, 1)], code="SAVE10")
        assert resp.status_code == 201
        assert resp.json()["discount_cents"] == 100


def test_discounted_order_still_deducts_stock(client):
    customer = _customer(client)
    item = _product(client, 1000, stock=10)
    _code(client, "SAVE10", 10)
    assert _order(client, customer, [(item, 4)], code="SAVE10").status_code == 201
    stock = {p["id"]: p["stock"] for p in client.get("/products").json()}
    assert stock[item["id"]] == 6


def test_insufficient_stock_with_valid_code_is_409_and_changes_nothing(client):
    customer = _customer(client)
    item = _product(client, 1000, stock=2)
    _code(client, "SAVE10", 10)
    resp = _order(client, customer, [(item, 3)], code="SAVE10")
    assert resp.status_code == 409
    stock = {p["id"]: p["stock"] for p in client.get("/products").json()}
    assert stock[item["id"]] == 2
