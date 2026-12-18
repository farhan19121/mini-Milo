from fastapi.testclient import TestClient


def test_create_and_list_products(client: TestClient) -> None:
    resp1 = client.post(
        "/products",
        json={
            "name": "Coffee Mug",
            "price_cents": 1299,
            "stock": 10,
            "category": "kitchen",
        },
    )
    assert resp1.status_code == 201
    p1 = resp1.json()
    assert p1 == {
        "id": 1,
        "name": "Coffee Mug",
        "price_cents": 1299,
        "stock": 10,
        "active": True,
        "category": "kitchen",
    }

    resp2 = client.post(
        "/products",
        json={
            "name": "Vintage Lamp",
            "price_cents": 4500,
            "stock": 3,
            "active": False,
            "category": "home",
        },
    )
    assert resp2.status_code == 201
    p2 = resp2.json()
    assert p2["active"] is False

    list_resp = client.get("/products")
    assert list_resp.status_code == 200
    assert list_resp.json() == [p1, p2]


def test_create_product_validation_errors(client: TestClient) -> None:
    bad_payloads = [
        {"name": "", "price_cents": 100, "stock": 1, "category": "misc"},
        {"name": "Tea", "price_cents": -1, "stock": 1, "category": "misc"},
        {"name": "Tea", "price_cents": 100, "stock": -5, "category": "misc"},
        {"name": "Tea", "price_cents": 100, "stock": 1, "category": ""},
    ]
    for payload in bad_payloads:
        resp = client.post("/products", json=payload)
        assert resp.status_code == 422
        assert "detail" in resp.json()
