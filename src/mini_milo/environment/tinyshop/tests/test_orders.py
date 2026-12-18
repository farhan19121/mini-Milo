from datetime import datetime, timezone

from fastapi.testclient import TestClient

from tests.conftest import FakeClock


def _seed_customer(client: TestClient, email: str = "buyer@example.com") -> dict:
    resp = client.post("/customers", json={"email": email, "name": "Buyer"})
    assert resp.status_code == 201
    return resp.json()


def _seed_product(
    client: TestClient,
    *,
    name: str,
    price_cents: int,
    stock: int,
    active: bool = True,
    category: str = "general",
) -> dict:
    resp = client.post(
        "/products",
        json={
            "name": name,
            "price_cents": price_cents,
            "stock": stock,
            "active": active,
            "category": category,
        },
    )
    assert resp.status_code == 201
    return resp.json()


def test_create_and_fetch_order_deducts_stock_and_uses_clock(
    client: TestClient, clock: FakeClock
) -> None:
    customer = _seed_customer(client)
    p1 = _seed_product(client, name="Notebook", price_cents=550, stock=5)
    p2 = _seed_product(client, name="Pen", price_cents=125, stock=10)

    order_resp = client.post(
        "/orders",
        json={
            "customer_id": customer["id"],
            "items": [
                {"product_id": p1["id"], "quantity": 2},
                {"product_id": p2["id"], "quantity": 3},
            ],
        },
    )
    assert order_resp.status_code == 201
    order = order_resp.json()

    assert order["customer_id"] == customer["id"]
    assert order["status"] == "confirmed"
    assert order["subtotal_cents"] == 2 * 550 + 3 * 125
    assert order["discount_cents"] == 0
    assert order["total_cents"] == 1475
    assert datetime.fromisoformat(order["created_at"]) == clock.now
    assert len(order["items"]) == 2
    assert order["items"][0]["unit_price_cents"] == 550
    assert order["items"][1]["unit_price_cents"] == 125

    fetched = client.get(f"/orders/{order['id']}")
    assert fetched.status_code == 200
    assert fetched.json() == order

    products = {p["id"]: p for p in client.get("/products").json()}
    assert products[p1["id"]]["stock"] == 3
    assert products[p2["id"]]["stock"] == 7

    # Advance injected clock and place a second order
    later = clock.advance(hours=2)
    order2_resp = client.post(
        "/orders",
        json={
            "customer_id": customer["id"],
            "items": [{"product_id": p1["id"], "quantity": 1}],
        },
    )
    assert order2_resp.status_code == 201
    assert datetime.fromisoformat(order2_resp.json()["created_at"]) == later.astimezone(
        timezone.utc
    )


def test_order_rejects_insufficient_stock_atomically(client: TestClient) -> None:
    customer = _seed_customer(client)
    p1 = _seed_product(client, name="Sticker", price_cents=200, stock=5)
    p2 = _seed_product(client, name="Poster", price_cents=1500, stock=1)

    resp = client.post(
        "/orders",
        json={
            "customer_id": customer["id"],
            "items": [
                {"product_id": p1["id"], "quantity": 2},
                {"product_id": p2["id"], "quantity": 2},
            ],
        },
    )
    assert resp.status_code == 409
    assert "detail" in resp.json()

    # Combined duplicate lines exceeding stock must also fail cleanly
    dup_line_resp = client.post(
        "/orders",
        json={
            "customer_id": customer["id"],
            "items": [
                {"product_id": p1["id"], "quantity": 3},
                {"product_id": p1["id"], "quantity": 3},
            ],
        },
    )
    assert dup_line_resp.status_code == 409

    products = {p["id"]: p for p in client.get("/products").json()}
    assert products[p1["id"]]["stock"] == 5
    assert products[p2["id"]]["stock"] == 1


def test_order_errors(client: TestClient) -> None:
    customer = _seed_customer(client)
    inactive = _seed_product(client, name="Old Item", price_cents=900, stock=5, active=False)
    active = _seed_product(client, name="Active Item", price_cents=900, stock=5, active=True)

    # Missing customer -> 404
    r1 = client.post(
        "/orders",
        json={"customer_id": 999, "items": [{"product_id": active["id"], "quantity": 1}]},
    )
    assert r1.status_code == 404

    # Missing product -> 404
    r2 = client.post(
        "/orders",
        json={"customer_id": customer["id"], "items": [{"product_id": 999, "quantity": 1}]},
    )
    assert r2.status_code == 404

    # Inactive product -> 409
    r3 = client.post(
        "/orders",
        json={"customer_id": customer["id"], "items": [{"product_id": inactive["id"], "quantity": 1}]},
    )
    assert r3.status_code == 409

    # Empty items / invalid quantity -> 422
    assert client.post("/orders", json={"customer_id": customer["id"], "items": []}).status_code == 422
    assert (
        client.post(
            "/orders",
            json={"customer_id": customer["id"], "items": [{"product_id": active["id"], "quantity": 0}]},
        ).status_code
        == 422
    )

    # Missing order -> 404
    assert client.get("/orders/999").status_code == 404
