"""Hidden tests for CR-11: order status machine."""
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


def _order(client: TestClient, customer, items):
    body = {
        "customer_id": customer["id"],
        "items": [{"product_id": p["id"], "quantity": q} for p, q in items],
    }
    return client.post("/orders", json=body)


def test_orders_start_confirmed(client):
    customer = _customer(client)
    item = _product(client)
    order = _order(client, customer, [(item, 1)]).json()
    assert order["status"] == "confirmed"


def test_ship_happy_path(client):
    customer = _customer(client)
    item = _product(client)
    order = _order(client, customer, [(item, 1)]).json()

    resp = client.post(f"/orders/{order['id']}/ship")
    assert resp.status_code == 200
    assert resp.json()["status"] == "shipped"
    assert client.get(f"/orders/{order['id']}").json()["status"] == "shipped"


def test_deliver_happy_path(client):
    customer = _customer(client)
    item = _product(client)
    order = _order(client, customer, [(item, 1)]).json()
    client.post(f"/orders/{order['id']}/ship")

    resp = client.post(f"/orders/{order['id']}/deliver")
    assert resp.status_code == 200
    assert resp.json()["status"] == "delivered"


def test_ship_twice_409(client):
    customer = _customer(client)
    item = _product(client)
    order = _order(client, customer, [(item, 1)]).json()
    client.post(f"/orders/{order['id']}/ship")

    resp = client.post(f"/orders/{order['id']}/ship")
    assert resp.status_code == 409
    assert "Only confirmed orders can be shipped" in resp.json()["detail"]


def test_deliver_before_ship_409(client):
    customer = _customer(client)
    item = _product(client)
    order = _order(client, customer, [(item, 1)]).json()

    resp = client.post(f"/orders/{order['id']}/deliver")
    assert resp.status_code == 409
    assert "Only shipped orders can be delivered" in resp.json()["detail"]


def test_deliver_twice_409(client):
    customer = _customer(client)
    item = _product(client)
    order = _order(client, customer, [(item, 1)]).json()
    client.post(f"/orders/{order['id']}/ship")
    client.post(f"/orders/{order['id']}/deliver")

    resp = client.post(f"/orders/{order['id']}/deliver")
    assert resp.status_code == 409


def test_cancel_shipped_409(client):
    customer = _customer(client)
    item = _product(client)
    order = _order(client, customer, [(item, 1)]).json()
    client.post(f"/orders/{order['id']}/ship")

    resp = client.post(f"/orders/{order['id']}/cancel")
    assert resp.status_code == 409
    assert "Only confirmed orders can be cancelled" in resp.json()["detail"]
    # Stock was NOT restored by the rejected cancel
    assert client.get(f"/products/{item['id']}").json()["stock"] == 49


def test_cancel_delivered_409(client):
    customer = _customer(client)
    item = _product(client)
    order = _order(client, customer, [(item, 1)]).json()
    client.post(f"/orders/{order['id']}/ship")
    client.post(f"/orders/{order['id']}/deliver")

    assert client.post(f"/orders/{order['id']}/cancel").status_code == 409


def test_transitions_do_not_touch_money_or_stock(client):
    customer = _customer(client)
    item = _product(client)
    order = _order(client, customer, [(item, 1)]).json()

    shipped = client.post(f"/orders/{order['id']}/ship").json()
    delivered = client.post(f"/orders/{order['id']}/deliver").json()
    for body in (shipped, delivered):
        assert body["total_cents"] == order["total_cents"]
        assert body["status"] in ("shipped", "delivered")
    assert client.get(f"/products/{item['id']}").json()["stock"] == 49


def test_ship_unknown_order_404(client):
    assert client.post("/orders/999/ship").status_code == 404


def test_deliver_unknown_order_404(client):
    assert client.post("/orders/999/deliver").status_code == 404