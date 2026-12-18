from datetime import datetime
import sqlite3
from typing import Any

from app import repositories
from app.repositories import ConflictError, NotFoundError
from app.schemas import OrderCreate
from app.services.pricing import compute_totals


def create_order(
    conn: sqlite3.Connection, payload: OrderCreate, now: datetime
) -> dict[str, Any]:
    """Validate stock and customer, deduct inventory, and persist a new order."""
    if repositories.get_customer(conn, payload.customer_id) is None:
        raise NotFoundError(f"Customer {payload.customer_id} not found")

    products_by_id: dict[int, dict[str, Any]] = {}
    qty_by_product: dict[int, int] = {}
    line_items: list[tuple[int, int, int]] = []

    for item in payload.items:
        product = products_by_id.get(item.product_id)
        if product is None:
            product = repositories.get_product(conn, item.product_id)
            if product is None:
                raise NotFoundError(f"Product {item.product_id} not found")
            if not product["active"]:
                raise ConflictError(f"Product {item.product_id} is inactive")
            products_by_id[item.product_id] = product

        qty_by_product[item.product_id] = qty_by_product.get(item.product_id, 0) + item.quantity
        line_items.append((item.product_id, item.quantity, product["price_cents"]))

    for product_id, total_qty in qty_by_product.items():
        if products_by_id[product_id]["stock"] < total_qty:
            raise ConflictError(f"Insufficient stock for product {product_id}")

    totals = compute_totals([(qty, unit_price) for _, qty, unit_price in line_items])

    try:
        for product_id, total_qty in qty_by_product.items():
            if not repositories.decrement_product_stock(conn, product_id, total_qty):
                raise ConflictError(f"Insufficient stock for product {product_id}")

        order_id = repositories.insert_order(
            conn,
            customer_id=payload.customer_id,
            status="confirmed",
            subtotal_cents=totals.subtotal_cents,
            discount_cents=totals.discount_cents,
            total_cents=totals.total_cents,
            created_at=now.isoformat(),
        )
        for product_id, quantity, unit_price_cents in line_items:
            repositories.insert_order_item(
                conn,
                order_id=order_id,
                product_id=product_id,
                quantity=quantity,
                unit_price_cents=unit_price_cents,
            )
        conn.commit()
    except Exception:
        conn.rollback()
        raise

    return get_order(conn, order_id)


def get_order(conn: sqlite3.Connection, order_id: int) -> dict[str, Any]:
    """Fetch an order with its line items or raise NotFoundError."""
    order = repositories.get_order_with_items(conn, order_id)
    if order is None:
        raise NotFoundError(f"Order {order_id} not found")
    return order
