"""Hidden tests for CR-14: idempotency keys and cursor pagination."""
from fastapi.testclient import TestClient


def _customer(client: TestClient, email="buyer@example.com") -> dict:
    resp = client.post("/customers", json={"email": email, "name": "Buyer"})
    assert resp.status_code == 201
    return resp.json()


def _product(client: TestClient, price=1000, stock=10, category="general") -> dict:
    resp = client.post(
        "/products",
        json={"name": "Item", "price_cents": price, "stock": stock, "category": category},
    )
    assert resp.status_code == 201
    return resp.json()


def _order_body(customer, product, quantity=1):
    return {
        "customer_id": customer["id"],
        "items": [{"product_id": product["id"], "quantity": quantity}],
    }


def _order(client: TestClient, body, key=None):
    headers = {"Idempotency-Key": key} if key is not None else {}
    return client.post("/orders", json=body, headers=headers)


# --- Idempotency -------------------------------------------------------------


def test_replay_same_key_same_body(client):
    """A replayed request returns the original order without side effects."""
    customer = _customer(client)
    item = _product(client, stock=5)
    body = _order_body(customer, item, 2)

    first = _order(client, body, key="key-1")
    assert first.status_code == 201
    replay = _order(client, body, key="key-1")
    assert replay.status_code == 200
    assert replay.json()["id"] == first.json()["id"]
    assert replay.json()["total_cents"] == first.json()["total_cents"]

    # Stock deducted once, points earned once
    assert client.get(f"/products/{item['id']}").json()["stock"] == 3
    points = client.get(f"/customers/{customer['id']}").json()["loyalty_points"]
    assert points == first.json()["points_earned"]


def test_same_key_different_body_409(client):
    customer = _customer(client)
    item = _product(client)

    assert _order(client, _order_body(customer, item, 1), key="k").status_code == 201
    resp = _order(client, _order_body(customer, item, 2), key="k")
    assert resp.status_code == 409
    assert "different request" in resp.json()["detail"]


def test_same_key_different_customer_409(client):
    item = _product(client)
    c1 = _customer(client, email="a@example.com")
    c2 = _customer(client, email="b@example.com")

    assert _order(client, _order_body(c1, item), key="k").status_code == 201
    assert _order(client, _order_body(c2, item), key="k").status_code == 409


def test_different_keys_create_separate_orders(client):
    customer = _customer(client)
    item = _product(client, stock=10)

    first = _order(client, _order_body(customer, item), key="k1")
    second = _order(client, _order_body(customer, item), key="k2")
    assert first.status_code == 201
    assert second.status_code == 201
    assert first.json()["id"] != second.json()["id"]
    assert client.get(f"/products/{item['id']}").json()["stock"] == 8


def test_failed_request_does_not_consume_key(client):
    """A key used by a failing request stays free for a later success."""
    customer = _customer(client)
    item = _product(client, stock=1)
    body = {**_order_body(customer, item, 1), "points_to_redeem": 10}

    # Fails: customer has no points
    assert _order(client, body, key="k").status_code == 409

    # Earn some points with a separate (keyless) order
    earner = _product(client, 10000, stock=10)
    _order(client, _order_body(customer, earner, 1))

    # Same key, same body now succeeds
    resp = _order(client, body, key="k")
    assert resp.status_code == 201


def test_no_key_behaves_as_before(client):
    customer = _customer(client)
    item = _product(client)

    first = _order(client, _order_body(customer, item))
    second = _order(client, _order_body(customer, item))
    assert first.status_code == 201
    assert second.status_code == 201
    assert first.json()["id"] != second.json()["id"]


def test_replay_after_failure_chain(client):
    """Key recorded once; repeated replays keep returning the same order."""
    customer = _customer(client)
    item = _product(client, stock=10)
    body = _order_body(customer, item, 1)

    first = _order(client, body, key="kk")
    for _ in range(3):
        replay = _order(client, body, key="kk")
        assert replay.status_code == 200
        assert replay.json()["id"] == first.json()["id"]
    assert client.get(f"/products/{item['id']}").json()["stock"] == 9


# --- Cursor pagination ---------------------------------------------------------


def _make_products(client, count=5, category="general"):
    return [_product(client, category=category) for _ in range(count)]


def test_pagination_first_page(client):
    _make_products(client, 5)

    body = client.get("/products", params={"limit": 2}).json()
    assert [p["id"] for p in body["items"]] == [1, 2]
    assert body["next_cursor"] == 2


def test_pagination_walk(client):
    _make_products(client, 5)

    page2 = client.get("/products", params={"limit": 2, "cursor": 2}).json()
    assert [p["id"] for p in page2["items"]] == [3, 4]
    assert page2["next_cursor"] == 4

    page3 = client.get("/products", params={"limit": 2, "cursor": 4}).json()
    assert [p["id"] for p in page3["items"]] == [5]
    assert page3["next_cursor"] is None


def test_pagination_past_end(client):
    _make_products(client, 2)

    body = client.get("/products", params={"limit": 2, "cursor": 99}).json()
    assert body["items"] == []
    assert body["next_cursor"] is None


def test_pagination_with_filters(client):
    _make_products(client, 3, category="food")
    _make_products(client, 2, category="general")

    body = client.get("/products", params={"limit": 2, "category": "food"}).json()
    assert [p["id"] for p in body["items"]] == [1, 2]
    assert body["next_cursor"] == 2

    last = client.get("/products", params={"limit": 2, "cursor": 2, "category": "food"}).json()
    assert [p["id"] for p in last["items"]] == [3]
    assert last["next_cursor"] is None


def test_pagination_invalid_cursor_422(client):
    assert client.get("/products", params={"limit": 2, "cursor": "abc"}).status_code == 422
    assert client.get("/products", params={"limit": 2, "cursor": 0}).status_code == 422
    assert client.get("/products", params={"limit": 2, "cursor": -1}).status_code == 422


def test_pagination_invalid_limit_422(client):
    assert client.get("/products", params={"limit": 0}).status_code == 422
    assert client.get("/products", params={"limit": -3}).status_code == 422


def test_no_limit_returns_plain_list(client):
    """Regression: without limit the response shape is unchanged."""
    _make_products(client, 3)

    body = client.get("/products").json()
    assert isinstance(body, list)
    assert len(body) == 3
    assert body[0]["id"] == 1