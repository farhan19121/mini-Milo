import sqlite3
from typing import Any


class NotFoundError(Exception):
    """Raised when a requested entity does not exist."""


class ConflictError(Exception):
    """Raised when an operation conflicts with current state or constraints."""


def _row_to_product(row: sqlite3.Row) -> dict[str, Any]:
    data = dict(row)
    data["active"] = bool(data["active"])
    return data


def create_product(
    conn: sqlite3.Connection,
    *,
    name: str,
    price_cents: int,
    stock: int,
    active: bool,
    category: str,
) -> dict[str, Any]:
    cursor = conn.execute(
        """
        INSERT INTO products (name, price_cents, stock, active, category)
        VALUES (?, ?, ?, ?, ?)
        """,
        (name, price_cents, stock, int(active), category),
    )
    conn.commit()
    return get_product(conn, cursor.lastrowid)  # type: ignore[arg-type, return-value]


def get_product(conn: sqlite3.Connection, product_id: int) -> dict[str, Any] | None:
    row = conn.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
    return _row_to_product(row) if row is not None else None


def list_products(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = conn.execute("SELECT * FROM products ORDER BY id").fetchall()
    return [_row_to_product(row) for row in rows]


def decrement_product_stock(
    conn: sqlite3.Connection, product_id: int, quantity: int
) -> bool:
    cursor = conn.execute(
        """
        UPDATE products
        SET stock = stock - ?
        WHERE id = ? AND stock >= ?
        """,
        (quantity, product_id, quantity),
    )
    return cursor.rowcount == 1


def create_customer(
    conn: sqlite3.Connection, *, email: str, name: str
) -> dict[str, Any]:
    try:
        cursor = conn.execute(
            "INSERT INTO customers (email, name, loyalty_points) VALUES (?, ?, 0)",
            (email, name),
        )
        conn.commit()
    except sqlite3.IntegrityError as exc:
        conn.rollback()
        raise ConflictError(f"Customer with email '{email}' already exists") from exc
    return get_customer(conn, cursor.lastrowid)  # type: ignore[arg-type, return-value]


def get_customer(conn: sqlite3.Connection, customer_id: int) -> dict[str, Any] | None:
    row = conn.execute("SELECT * FROM customers WHERE id = ?", (customer_id,)).fetchone()
    return dict(row) if row is not None else None


def insert_order(
    conn: sqlite3.Connection,
    *,
    customer_id: int,
    status: str,
    subtotal_cents: int,
    discount_cents: int,
    total_cents: int,
    created_at: str,
) -> int:
    cursor = conn.execute(
        """
        INSERT INTO orders (
            customer_id, status, subtotal_cents, discount_cents, total_cents, created_at
        )
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (customer_id, status, subtotal_cents, discount_cents, total_cents, created_at),
    )
    assert cursor.lastrowid is not None
    return cursor.lastrowid


def insert_order_item(
    conn: sqlite3.Connection,
    *,
    order_id: int,
    product_id: int,
    quantity: int,
    unit_price_cents: int,
) -> None:
    conn.execute(
        """
        INSERT INTO order_items (order_id, product_id, quantity, unit_price_cents)
        VALUES (?, ?, ?, ?)
        """,
        (order_id, product_id, quantity, unit_price_cents),
    )


def get_order_with_items(
    conn: sqlite3.Connection, order_id: int
) -> dict[str, Any] | None:
    order_row = conn.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
    if order_row is None:
        return None
    item_rows = conn.execute(
        "SELECT * FROM order_items WHERE order_id = ? ORDER BY id",
        (order_id,),
    ).fetchall()
    order = dict(order_row)
    order["items"] = [dict(row) for row in item_rows]
    return order
