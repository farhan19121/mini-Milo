"""Hidden tests for CR-12: stock reservations with 15-minute holds."""
from fastapi.testclient import TestClient


def _product(client: TestClient, price=1000, stock=10) -> dict:
    resp = client.post(
        "/products",
        json={"name": "Item", "price_cents": price, "stock": stock, "category": "general"},
    )
    assert resp.status_code == 201
    return resp.json()


def _customer(client: TestClient, email="buyer@example.com") -> dict:
    resp = client.post("/customers", json={"email": email, "name": "Buyer"})
    assert resp.status_code == 201
    return resp.json()


def _order(client: TestClient, customer, product, quantity):
    return client.post(
        "/orders",
        json={"customer_id": customer["id"],
              "items": [{"product_id": product["id"], "quantity": quantity}]},
    )


def _reserve(client: TestClient, product, quantity):
    return client.post("/reservations", json={"product_id": product["id"], "quantity": quantity})


def _stock(client: TestClient, product) -> int:
    return client.get(f"/products/{product['id']}").json()["stock"]


def test_reservation_deducts_stock(client):
    item = _product(client, stock=10)
    resp = _reserve(client, item, 3)
    assert resp.status_code == 201
    body = resp.json()
    assert body["status"] == "held"
    assert body["product_id"] == item["id"]
    assert body["quantity"] == 3
    assert body["expires_at"] == "2026-01-15T10:15:00Z"  # clock + 15 min
    assert _stock(client, item) == 7


def test_held_stock_unavailable_to_orders(client):
    customer = _customer(client)
    item = _product(client, stock=10)
    _reserve(client, item, 3)

    assert _order(client, customer, item, 7).status_code == 201
    assert _order(client, customer, item, 1).status_code == 409


def test_release_restores_stock(client):
    customer = _customer(client)
    item = _product(client, stock=10)
    reservation = _reserve(client, item, 4).json()
    assert _stock(client, item) == 6

    resp = client.post(f"/reservations/{reservation['id']}/release")
    assert resp.status_code == 200
    assert resp.json()["status"] == "released"
    assert _stock(client, item) == 10

    # Released units are buyable again
    assert _order(client, customer, item, 10).status_code == 201


def test_double_release_409(client):
    item = _product(client, stock=10)
    reservation = _reserve(client, item, 2).json()
    assert client.post(f"/reservations/{reservation['id']}/release").status_code == 200

    resp = client.post(f"/reservations/{reservation['id']}/release")
    assert resp.status_code == 409
    assert "no longer held" in resp.json()["detail"]
    assert _stock(client, item) == 10  # restored exactly once


def test_release_expired_409(client, clock):
    item = _product(client, stock=10)
    reservation = _reserve(client, item, 2).json()
    clock.advance(hours=1)

    resp = client.post(f"/reservations/{reservation['id']}/release")
    assert resp.status_code == 409
    assert _stock(client, item) == 10  # expiry restored it, release did not


def test_get_reservation_shows_held(client):
    item = _product(client, stock=10)
    reservation = _reserve(client, item, 2).json()

    body = client.get(f"/reservations/{reservation['id']}").json()
    assert body["status"] == "held"
    assert body["quantity"] == 2


def test_lazy_expiry_via_get(client, clock):
    item = _product(client, stock=10)
    reservation = _reserve(client, item, 3).json()
    assert _stock(client, item) == 7

    clock.advance(minutes=15)  # exactly at expires_at -> expired (<=)
    body = client.get(f"/reservations/{reservation['id']}").json()
    assert body["status"] == "expired"
    assert _stock(client, item) == 10


def test_lazy_expiry_via_new_reservation(client, clock):
    item = _product(client, stock=10)
    first = _reserve(client, item, 3).json()
    clock.advance(hours=1)

    _reserve(client, item, 1)  # triggers lazy expiry first, then takes the hold
    assert client.get(f"/reservations/{first['id']}").json()["status"] == "expired"
    # 10 - 3 (first hold) + 3 (expired) - 1 (second hold) = 9
    assert _stock(client, item) == 9


def test_lazy_expiry_via_order(client, clock):
    customer = _customer(client)
    item = _product(client, stock=10)
    _reserve(client, item, 6)
    clock.advance(hours=1)

    assert _order(client, customer, item, 10).status_code == 201
    assert _stock(client, item) == 0


def test_expiry_happens_once(client, clock):
    item = _product(client, stock=10)
    reservation = _reserve(client, item, 4).json()
    clock.advance(hours=1)

    client.get(f"/reservations/{reservation['id']}")
    client.get(f"/reservations/{reservation['id']}")
    client.post("/reservations", json={"product_id": item["id"], "quantity": 1})
    # 10 - 1 (new hold) + 4 (expired hold restored) = 13? No: expiry restores 4,
    # new hold takes 1 -> 10 + 4 - 1 - 4? Stock started 10, hold took 4 -> 6,
    # expiry restores 4 -> 10, new hold takes 1 -> 9.
    assert _stock(client, item) == 9


def test_reservation_validation(client):
    item = _product(client, stock=10)
    assert client.post("/reservations", json={"product_id": item["id"], "quantity": 0}).status_code == 422
    assert client.post("/reservations", json={"product_id": 0, "quantity": 1}).status_code == 422
    assert client.post("/reservations", json={"product_id": 999, "quantity": 1}).status_code == 404


def test_insufficient_stock_for_hold_409(client):
    item = _product(client, stock=2)
    resp = _reserve(client, item, 3)
    assert resp.status_code == 409
    assert "Insufficient stock" in resp.json()["detail"]
    assert _stock(client, item) == 2  # unchanged


def test_get_unknown_reservation_404(client):
    assert client.get("/reservations/999").status_code == 404


def test_release_unknown_reservation_404(client):
    assert client.post("/reservations/999/release").status_code == 404


def test_orders_and_cancellations_do_not_touch_reservations(client, clock):
    """A hold survives an unrelated order; cancel restores stock but not holds."""
    customer = _customer(client)
    item = _product(client, stock=10)
    reservation = _reserve(client, item, 2).json()

    order = _order(client, customer, item, 1).json()
    assert client.get(f"/reservations/{reservation['id']}").json()["status"] == "held"

    client.post(f"/orders/{order['id']}/cancel")
    # start 10; hold 2 -> 8; order 1 -> 7; cancel restores 1 -> 8
    assert _stock(client, item) == 8