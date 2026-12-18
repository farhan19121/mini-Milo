"""Hidden tests for CR-03: discount code expiry, usage limits, minimum order."""
from datetime import datetime

import pytest
from fastapi.testclient import TestClient

# The shared `clock` fixture starts at 2026-01-15T10:00:00Z.


def _customer(client: TestClient) -> dict:
    resp = client.post("/customers", json={"email": "buyer@example.com", "name": "Buyer"})
    assert resp.status_code == 201
    return resp.json()


def _product(client: TestClient, price=1000, stock=50) -> dict:
    resp = client.post(
        "/products",
        json={"name": "Item", "price_cents": price, "stock": stock, "category": "general"},
    )
    assert resp.status_code == 201
    return resp.json()


def _code(client: TestClient, code="SAVE10", percent_off=10, **extra):
    return client.post(
        "/discount-codes", json={"code": code, "percent_off": percent_off, **extra}
    )


def _order(client: TestClient, customer, product, qty=1, code=None):
    body = {
        "customer_id": customer["id"],
        "items": [{"product_id": product["id"], "quantity": qty}],
    }
    if code is not None:
        body["code"] = code
    return client.post("/orders", json=body)


def _times_used(client: TestClient, code: str) -> int:
    return client.get(f"/discount-codes/{code}").json()["times_used"]


def _stock(client: TestClient, product) -> int:
    return {p["id"]: p["stock"] for p in client.get("/products").json()}[product["id"]]


# ---------- creating restricted codes ----------

def test_restrictions_are_echoed_back(client):
    resp = _code(
        client,
        "LIMITED",
        20,
        expires_at="2026-02-01T00:00:00Z",
        max_uses=5,
        min_order_cents=1500,
    )
    assert resp.status_code == 201
    body = resp.json()
    assert datetime.fromisoformat(body["expires_at"]) == datetime.fromisoformat(
        "2026-02-01T00:00:00+00:00"
    )
    assert body["max_uses"] == 5
    assert body["min_order_cents"] == 1500
    assert body["times_used"] == 0


def test_unrestricted_code_has_null_restrictions(client):
    body = _code(client, "PLAIN", 10).json()
    assert body["expires_at"] is None
    assert body["max_uses"] is None
    assert body["min_order_cents"] is None
    assert body["times_used"] == 0
    assert client.get("/discount-codes/PLAIN").json()["times_used"] == 0


@pytest.mark.parametrize(
    "extra",
    [
        {"max_uses": 0},
        {"max_uses": -1},
        {"min_order_cents": -1},
        {"expires_at": "not-a-date"},
        {"expires_at": "2026-02-01T00:00:00"},  # no timezone offset
    ],
)
def test_invalid_restrictions_are_422(client, extra):
    resp = _code(client, "BAD", 10, **extra)
    assert resp.status_code == 422
    assert "detail" in resp.json()


def test_min_order_zero_is_valid(client):
    assert _code(client, "ZERO", 10, min_order_cents=0).status_code == 201


# ---------- expiry (uses the injected clock) ----------

def test_code_works_before_expiry_and_fails_exactly_at_expiry(client, clock):
    customer = _customer(client)
    item = _product(client, 1000, stock=10)
    _code(client, "SOON", 10, expires_at="2026-01-15T12:00:00Z")

    ok = _order(client, customer, item, code="SOON")
    assert ok.status_code == 201
    assert ok.json()["discount_cents"] == 100

    clock.advance(hours=2)  # now == expires_at exactly
    expired = _order(client, customer, item, code="SOON")
    assert expired.status_code == 409
    assert "detail" in expired.json()
    assert _stock(client, item) == 9
    assert _times_used(client, "SOON") == 1


def test_code_still_valid_one_second_before_expiry(client, clock):
    customer = _customer(client)
    item = _product(client)
    _code(client, "SOON", 10, expires_at="2026-01-15T12:00:00Z")
    clock.advance(hours=1, minutes=59, seconds=59)
    assert _order(client, customer, item, code="SOON").status_code == 201


def test_code_is_expired_one_second_after_expiry(client, clock):
    customer = _customer(client)
    item = _product(client)
    _code(client, "SOON", 10, expires_at="2026-01-15T12:00:00Z")
    clock.advance(hours=2, seconds=1)
    assert _order(client, customer, item, code="SOON").status_code == 409


def test_expiry_honours_non_utc_offsets(client, clock):
    customer = _customer(client)
    item = _product(client)
    # 17:30 at +05:30 is 12:00 UTC.
    _code(client, "OFFSET", 10, expires_at="2026-01-15T17:30:00+05:30")
    assert _order(client, customer, item, code="OFFSET").status_code == 201
    clock.advance(hours=2)
    assert _order(client, customer, item, code="OFFSET").status_code == 409


def test_already_expired_code_can_be_created_but_not_used(client):
    customer = _customer(client)
    item = _product(client)
    assert _code(client, "OLD", 10, expires_at="2025-01-01T00:00:00Z").status_code == 201
    assert _order(client, customer, item, code="OLD").status_code == 409


def test_orders_without_a_code_ignore_expired_codes(client, clock):
    customer = _customer(client)
    item = _product(client)
    _code(client, "OLD", 10, expires_at="2025-01-01T00:00:00Z")
    assert _order(client, customer, item).status_code == 201


# ---------- usage limits ----------

def test_max_uses_is_enforced(client):
    customer = _customer(client)
    item = _product(client, 1000, stock=10)
    _code(client, "TWICE", 10, max_uses=2)

    assert _order(client, customer, item, code="TWICE").status_code == 201
    assert _times_used(client, "TWICE") == 1
    assert _order(client, customer, item, code="TWICE").status_code == 201
    assert _times_used(client, "TWICE") == 2

    third = _order(client, customer, item, code="TWICE")
    assert third.status_code == 409
    assert "detail" in third.json()
    assert _times_used(client, "TWICE") == 2
    assert _stock(client, item) == 8


def test_rejected_orders_do_not_consume_a_use(client):
    customer = _customer(client)
    item = _product(client, 1000, stock=1)
    _code(client, "ONCE", 10, max_uses=1)

    # Fails on stock, so the code must not be consumed.
    assert _order(client, customer, item, qty=5, code="ONCE").status_code == 409
    assert _times_used(client, "ONCE") == 0
    assert _stock(client, item) == 1

    # Fails on an unknown product, same expectation.
    bad = client.post(
        "/orders",
        json={"customer_id": customer["id"], "items": [{"product_id": 999, "quantity": 1}], "code": "ONCE"},
    )
    assert bad.status_code == 404
    assert _times_used(client, "ONCE") == 0

    # The single use is still available.
    assert _order(client, customer, item, qty=1, code="ONCE").status_code == 201
    assert _times_used(client, "ONCE") == 1


def test_unlimited_code_keeps_counting(client):
    customer = _customer(client)
    item = _product(client, 1000, stock=20)
    _code(client, "FREE", 10)
    for _ in range(5):
        assert _order(client, customer, item, code="FREE").status_code == 201
    assert _times_used(client, "FREE") == 5


def test_each_code_tracks_its_own_uses(client):
    customer = _customer(client)
    item = _product(client, 1000, stock=20)
    _code(client, "A", 10, max_uses=1)
    _code(client, "B", 10, max_uses=1)
    assert _order(client, customer, item, code="A").status_code == 201
    assert _order(client, customer, item, code="B").status_code == 201
    assert _order(client, customer, item, code="A").status_code == 409


# ---------- minimum order ----------

def test_min_order_uses_subtotal_and_is_inclusive(client):
    customer = _customer(client)
    cheap = _product(client, 999, stock=10)
    exact = _product(client, 1000, stock=10)
    _code(client, "BIG", 50, min_order_cents=1000)

    below = _order(client, customer, cheap, code="BIG")
    assert below.status_code == 409
    assert "detail" in below.json()
    assert _times_used(client, "BIG") == 0
    assert _stock(client, cheap) == 10

    at_min = _order(client, customer, exact, code="BIG")
    assert at_min.status_code == 201
    # Minimum applies to the subtotal, not to the discounted total.
    assert at_min.json()["subtotal_cents"] == 1000
    assert at_min.json()["total_cents"] == 500


def test_min_order_counts_quantities(client):
    customer = _customer(client)
    item = _product(client, 400, stock=10)
    _code(client, "BIG", 10, min_order_cents=1000)
    assert _order(client, customer, item, qty=2, code="BIG").status_code == 409
    assert _order(client, customer, item, qty=3, code="BIG").status_code == 201


def test_rejected_order_leaves_no_order_behind(client):
    customer = _customer(client)
    item = _product(client, 100)
    _code(client, "BIG", 10, min_order_cents=5000)
    assert _order(client, customer, item, code="BIG").status_code == 409
    assert client.get("/orders/1").status_code == 404


def test_all_restrictions_must_hold_together(client, clock):
    customer = _customer(client)
    item = _product(client, 1000, stock=20)
    _code(client, "ALL", 10, expires_at="2026-01-15T12:00:00Z", max_uses=2, min_order_cents=1000)

    assert _order(client, customer, item, qty=1, code="ALL").status_code == 201
    assert _order(client, customer, item, qty=1, code="ALL").status_code == 201
    assert _order(client, customer, item, qty=1, code="ALL").status_code == 409  # max uses
    clock.advance(hours=3)
    assert _order(client, customer, item, qty=1, code="ALL").status_code == 409  # expired
