"""Hidden tests for CR-13: audit log."""
from fastapi.testclient import TestClient


def _customer(client: TestClient, email="buyer@example.com") -> dict:
    resp = client.post("/customers", json={"email": email, "name": "Buyer"})
    assert resp.status_code == 201
    return resp.json()


def _product(client: TestClient, price=1000, stock=10) -> dict:
    resp = client.post(
        "/products",
        json={"name": "Item", "price_cents": price, "stock": stock, "category": "general"},
    )
    assert resp.status_code == 201
    return resp.json()


def _order(client: TestClient, customer, product, quantity=1):
    return client.post(
        "/orders",
        json={"customer_id": customer["id"],
              "items": [{"product_id": product["id"], "quantity": quantity}]},
    )


def _log(client: TestClient, **params):
    return client.get("/audit-log", params=params).json()


def test_empty_log(client):
    assert _log(client) == []


def test_order_created_logged(client):
    customer = _customer(client)
    item = _product(client, 1000)
    order = _order(client, customer, item, 2).json()

    entries = _log(client)
    assert len(entries) == 1
    entry = entries[0]
    assert entry["action"] == "order_created"
    assert entry["entity_type"] == "order"
    assert entry["entity_id"] == order["id"]
    assert entry["detail"] == {"order_id": order["id"], "total_cents": order["total_cents"]}
    assert entry["created_at"] == "2026-01-15T10:00:00Z"  # injected clock


def test_rejected_order_logs_nothing(client):
    customer = _customer(client)
    item = _product(client, stock=0)

    assert _order(client, customer, item, 1).status_code == 409
    assert _log(client) == []


def test_cancel_logged_once(client):
    customer = _customer(client)
    item = _product(client)
    order = _order(client, customer, item).json()

    client.post(f"/orders/{order['id']}/cancel")
    entries = _log(client)
    assert [e["action"] for e in entries] == ["order_created", "order_cancelled"]
    assert entries[1]["detail"] == {"order_id": order["id"]}

    # Idempotent re-cancel writes nothing new
    client.post(f"/orders/{order['id']}/cancel")
    assert len(_log(client)) == 2


def test_rejected_cancel_logs_nothing(client):
    """Cancelling a shipped order fails and leaves no entry."""
    customer = _customer(client)
    item = _product(client)
    order = _order(client, customer, item).json()
    client.post(f"/orders/{order['id']}/ship")
    before = len(_log(client))

    assert client.post(f"/orders/{order['id']}/cancel").status_code == 409
    assert len(_log(client)) == before


def test_refund_logged(client):
    customer = _customer(client)
    item = _product(client, 1000)
    order = _order(client, customer, item).json()

    refunded = client.post(
        f"/orders/{order['id']}/refund",
        json={"product_id": item["id"], "quantity": 1},
    ).json()

    entries = _log(client)
    assert [e["action"] for e in entries] == ["order_created", "order_refunded"]
    assert entries[1]["detail"] == {
        "order_id": order["id"],
        "refund_cents": refunded["refunded_cents"],
    }


def test_rejected_refund_logs_nothing(client):
    customer = _customer(client)
    item = _product(client)
    order = _order(client, customer, item).json()

    resp = client.post(
        f"/orders/{order['id']}/refund",
        json={"product_id": item["id"], "quantity": 99},
    )
    assert resp.status_code == 409
    assert len(_log(client)) == 1  # only order_created


def test_reservation_lifecycle_logged(client, clock):
    item = _product(client, stock=10)

    reservation = client.post(
        "/reservations", json={"product_id": item["id"], "quantity": 3}
    ).json()
    client.post(f"/reservations/{reservation['id']}/release")

    entries = _log(client)
    assert [e["action"] for e in entries] == ["reservation_created", "reservation_released"]
    assert entries[0]["entity_type"] == "reservation"
    assert entries[0]["detail"] == {
        "reservation_id": reservation["id"],
        "product_id": item["id"],
        "quantity": 3,
    }
    assert entries[1]["detail"] == {"reservation_id": reservation["id"]}


def test_expired_reservation_logged(client, clock):
    item = _product(client, stock=10)
    reservation = client.post(
        "/reservations", json={"product_id": item["id"], "quantity": 2}
    ).json()

    clock.advance(hours=1)
    client.get(f"/reservations/{reservation['id']}")  # triggers lazy expiry

    entries = _log(client)
    assert [e["action"] for e in entries] == ["reservation_created", "reservation_expired"]
    assert entries[1]["detail"] == {"reservation_id": reservation["id"]}


def test_filter_by_entity_type(client):
    customer = _customer(client)
    item = _product(client)
    order = _order(client, customer, item).json()
    client.post(f"/orders/{order['id']}/cancel")
    client.post("/reservations", json={"product_id": item["id"], "quantity": 1})

    entries = _log(client, entity_type="order")
    assert all(e["entity_type"] == "order" for e in entries)
    assert len(entries) == 2


def test_filter_by_entity_id(client):
    customer = _customer(client)
    item_a = _product(client)
    item_b = _product(client)
    order_a = _order(client, customer, item_a).json()
    _order(client, customer, item_b).json()

    entries = _log(client, entity_type="order", entity_id=order_a["id"])
    assert len(entries) == 1
    assert entries[0]["entity_id"] == order_a["id"]


def test_entries_ordered_by_id(client):
    customer = _customer(client)
    item = _product(client)
    order = _order(client, customer, item).json()
    client.post(f"/orders/{order['id']}/cancel")
    client.post("/reservations", json={"product_id": item["id"], "quantity": 1})

    ids = [e["id"] for e in _log(client)]
    assert ids == sorted(ids)