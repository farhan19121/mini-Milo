from fastapi.testclient import TestClient


def test_create_and_fetch_customer(client: TestClient) -> None:
    create_resp = client.post(
        "/customers",
        json={"email": "alice@example.com", "name": "Alice"},
    )
    assert create_resp.status_code == 201
    customer = create_resp.json()
    assert customer == {
        "id": 1,
        "email": "alice@example.com",
        "name": "Alice",
        "loyalty_points": 0,
    }

    get_resp = client.get(f"/customers/{customer['id']}")
    assert get_resp.status_code == 200
    assert get_resp.json() == customer


def test_duplicate_customer_email_returns_409(client: TestClient) -> None:
    payload = {"email": "bob@example.com", "name": "Bob"}
    assert client.post("/customers", json=payload).status_code == 201

    dup_resp = client.post("/customers", json={"email": "bob@example.com", "name": "Bobby"})
    assert dup_resp.status_code == 409
    assert "detail" in dup_resp.json()


def test_get_missing_customer_returns_404(client: TestClient) -> None:
    resp = client.get("/customers/999")
    assert resp.status_code == 404
    assert "detail" in resp.json()
