from datetime import datetime
import sqlite3
from typing import Any

from app import repositories
from app.repositories import ConflictError, NotFoundError
from app.schemas import OrderCreate
from app.services.pricing import compute_totals


def _check_code_is_usable(
    code: dict[str, Any], subtotal_cents: int, now: datetime
) -> None:
    """Raise ConflictError if the code is expired, used up, or the order is too small."""
    if code["expires_at"] is not None and now >= datetime.fromisoformat(code["expires_at"]):
        raise ConflictError(f"Discount code '{code['code']}' has expired")
    if code["max_uses"] is not None and code["times_used"] >= code["max_uses"]:
        raise ConflictError(f"Discount code '{code['code']}' has reached its usage limit")
    if code["min_order_cents"] is not None and subtotal_cents < code["min_order_cents"]:
        raise ConflictError(
            f"Discount code '{code['code']}' requires a subtotal of at least "
            f"{code['min_order_cents']} cents"
        )


def create_order(
    conn: sqlite3.Connection, payload: OrderCreate, now: datetime
) -> dict[str, Any]:
    """Validate stock and customer, deduct inventory, and persist a new order."""
    if repositories.get_customer(conn, payload.customer_id) is None:
        raise NotFoundError(f"Customer {payload.customer_id} not found")

    products_by_id = {}
    qty_by_product = {}
    line_items = []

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

    discount_code = None
    if payload.code is not None:
        discount_code = repositories.get_discount_code(conn, payload.code)
        if discount_code is None:
            raise NotFoundError(f"Discount code '{payload.code}' not found")
        _check_code_is_usable(
            discount_code,
            sum(qty * unit_price for _, qty, unit_price in line_items),
            now,
        )

    for product_id, total_qty in qty_by_product.items():
        if products_by_id[product_id]["stock"] < total_qty:
            raise ConflictError(f"Insufficient stock for product {product_id}")

    totals = compute_totals(
        [(qty, unit_price) for _, qty, unit_price in line_items],
        percent_off=discount_code["percent_off"] if discount_code else 0,
    )

    # One loyalty point per full 100 cents of the final (post-discount) total.
    points_earned = totals.total_cents // 100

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
            discount_code=discount_code["code"] if discount_code else None,
            points_earned=points_earned,
        )
        if points_earned > 0:
            repositories.add_loyalty_points(conn, payload.customer_id, points_earned)
        if discount_code is not None and not repositories.consume_discount_code_use(
            conn, discount_code["id"]
        ):
            raise ConflictError(f"Discount code '{discount_code['code']}' has reached its usage limit")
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
