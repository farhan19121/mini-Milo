"""Hidden tests for CR-01: product list filters and single-product lookup."""
import pytest
from fastapi.testclient import TestClient


def _product(client: TestClient, name, price, category, active=True, stock=10) -> dict:
    resp = client.post(
        "/products",
        json={
            "name": name,
            "price_cents": price,
            "stock": stock,
            "active": active,
            "category": category,
        },
    )
    assert resp.status_code == 201
    return resp.json()


@pytest.fixture
def catalog(client: TestClient) -> dict:
    """ids: 1 Mug, 2 Lamp, 3 Pen, 4 Notebook, 5 Kettle."""
    return {
        "mug": _product(client, "Mug", 1299, "kitchen"),
        "lamp": _product(client, "Lamp", 4500, "home", active=False),
        "pen": _product(client, "Pen", 125, "office"),
        "notebook": _product(client, "Notebook", 550, "office"),
        "kettle": _product(client, "Kettle", 4500, "kitchen"),
    }


def _ids(resp) -> list[int]:
    assert resp.status_code == 200
    return [p["id"] for p in resp.json()]


def test_no_filters_returns_everything_in_id_order(client, catalog):
    assert _ids(client.get("/products")) == [1, 2, 3, 4, 5]


def test_filter_by_active(client, catalog):
    assert _ids(client.get("/products", params={"active": "true"})) == [1, 3, 4, 5]
    assert _ids(client.get("/products", params={"active": "false"})) == [2]


def test_filter_by_category_is_exact_and_case_sensitive(client, catalog):
    assert _ids(client.get("/products", params={"category": "office"})) == [3, 4]
    assert _ids(client.get("/products", params={"category": "Office"})) == []
    assert _ids(client.get("/products", params={"category": "offic"})) == []


def test_min_price_is_inclusive(client, catalog):
    assert _ids(client.get("/products", params={"min_price": 550})) == [1, 2, 4, 5]
    assert _ids(client.get("/products", params={"min_price": 551})) == [1, 2, 5]


def test_max_price_is_inclusive(client, catalog):
    assert _ids(client.get("/products", params={"max_price": 550})) == [3, 4]
    assert _ids(client.get("/products", params={"max_price": 549})) == [3]


def test_price_range_both_bounds_inclusive(client, catalog):
    resp = client.get("/products", params={"min_price": 550, "max_price": 1299})
    assert _ids(resp) == [1, 4]


def test_min_equal_max_is_allowed(client, catalog):
    assert _ids(client.get("/products", params={"min_price": 125, "max_price": 125})) == [3]


def test_filters_combine_with_and(client, catalog):
    resp = client.get(
        "/products",
        params={"category": "kitchen", "active": "true", "max_price": 2000},
    )
    assert _ids(resp) == [1]
    resp = client.get("/products", params={"category": "home", "active": "true"})
    assert _ids(resp) == []


def test_no_match_returns_empty_list_with_200(client, catalog):
    resp = client.get("/products", params={"min_price": 999999})
    assert resp.status_code == 200
    assert resp.json() == []


def test_filtered_results_are_full_product_objects(client, catalog):
    resp = client.get("/products", params={"category": "office", "max_price": 125})
    assert resp.json() == [catalog["pen"]]


def test_min_price_greater_than_max_price_is_422(client, catalog):
    resp = client.get("/products", params={"min_price": 1000, "max_price": 100})
    assert resp.status_code == 422
    assert "detail" in resp.json()


@pytest.mark.parametrize(
    "params",
    [
        {"min_price": -1},
        {"max_price": -1},
        {"min_price": "abc"},
        {"max_price": "1.5"},
        {"active": "maybe"},
    ],
)
def test_invalid_filter_values_are_422(client, catalog, params):
    resp = client.get("/products", params=params)
    assert resp.status_code == 422
    assert "detail" in resp.json()


def test_get_single_product(client, catalog):
    resp = client.get(f"/products/{catalog['notebook']['id']}")
    assert resp.status_code == 200
    assert resp.json() == catalog["notebook"]


def test_get_single_product_includes_inactive(client, catalog):
    resp = client.get(f"/products/{catalog['lamp']['id']}")
    assert resp.status_code == 200
    assert resp.json()["active"] is False


def test_get_missing_product_is_404(client, catalog):
    resp = client.get("/products/999")
    assert resp.status_code == 404
    assert "detail" in resp.json()


def test_get_product_with_non_integer_id_is_422(client, catalog):
    assert client.get("/products/abc").status_code == 422
