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


def list_products(
    conn: sqlite3.Connection,
    *,
    active: bool | None = None,
    category: str | None = None,
    min_price: int | None = None,
    max_price: int | None = None,
) -> list[dict[str, Any]]:
    clauses = []
    params = []
    if active is not None:
        clauses.append("active = ?")
        params.append(int(active))
    if category is not None:
        clauses.append("category = ?")
        params.append(category)
    if min_price is not None:
        clauses.append("price_cents >= ?")
        params.append(min_price)
    if max_price is not None:
        clauses.append("price_cents <= ?")
        params.append(max_price)
    where = "WHERE " + " AND ".join(clauses) if clauses else ""
    rows = conn.execute("SELECT * FROM products " + where + " ORDER BY id", params).fetchall()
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
    discount_code: str | None = None,
    points_earned: int = 0,
) -> int:
    cursor = conn.execute(
        """
        INSERT INTO orders (
            customer_id, status, subtotal_cents, discount_cents, total_cents,
            created_at, discount_code, points_earned
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            customer_id,
            status,
            subtotal_cents,
            discount_cents,
            total_cents,
            created_at,
            discount_code,
            points_earned,
        ),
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


def create_discount_code(
    conn: sqlite3.Connection,
    *,
    code: str,
    percent_off: int,
    expires_at: str | None = None,
    max_uses: int | None = None,
    min_order_cents: int | None = None,
) -> dict[str, Any]:
    try:
        cursor = conn.execute(
            """
            INSERT INTO discount_codes
                (code, percent_off, expires_at, max_uses, min_order_cents)
            VALUES (?, ?, ?, ?, ?)
            """,
            (code, percent_off, expires_at, max_uses, min_order_cents),
        )
        conn.commit()
    except sqlite3.IntegrityError as exc:
        conn.rollback()
        raise ConflictError(f"Discount code '{code}' already exists") from exc
    row = conn.execute(
        "SELECT * FROM discount_codes WHERE id = ?", (cursor.lastrowid,)
    ).fetchone()
    return dict(row)


def get_discount_code(conn: sqlite3.Connection, code: str) -> dict[str, Any] | None:
    """Look up a code; `code` must already be normalized (trimmed, uppercase)."""
    row = conn.execute("SELECT * FROM discount_codes WHERE code = ?", (code,)).fetchone()
    return dict(row) if row is not None else None


def consume_discount_code_use(conn: sqlite3.Connection, code_id: int) -> bool:
    """Record one use; returns False (and changes nothing) if the limit is reached."""
    cursor = conn.execute(
        """
        UPDATE discount_codes
        SET times_used = times_used + 1
        WHERE id = ? AND (max_uses IS NULL OR times_used < max_uses)
        """,
        (code_id,),
    )
    return cursor.rowcount == 1


def add_loyalty_points(conn: sqlite3.Connection, customer_id: int, points: int) -> None:
    conn.execute(
        "UPDATE customers SET loyalty_points = loyalty_points + ? WHERE id = ?",
        (points, customer_id),
    )
