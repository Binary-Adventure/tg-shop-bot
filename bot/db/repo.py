import sqlite3

CATALOG_PREFIX = "catalog:"


def list_categories(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT id, title FROM categories WHERE is_active = 1 ORDER BY position, id"
    ).fetchall()


def list_products(conn: sqlite3.Connection, category_id: int) -> list[sqlite3.Row]:
    return conn.execute(
        """
        SELECT id, title, price_kop, in_stock
        FROM products
        WHERE category_id = ? AND is_active = 1
        ORDER BY id
        """,
        (category_id,),
    ).fetchall()


def get_category(conn: sqlite3.Connection, category_id: int) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT id, title FROM categories WHERE id = ? AND is_active = 1",
        (category_id,),
    ).fetchone()


def get_product(conn: sqlite3.Connection, product_id: int) -> sqlite3.Row | None:
    return conn.execute(
        """
        SELECT id, category_id, title, price_kop, description, in_stock, is_active
        FROM products
        WHERE id = ? AND is_active = 1
        """,
        (product_id,),
    ).fetchone()


def get_product_any(conn: sqlite3.Connection, product_id: int) -> sqlite3.Row | None:
    """For the admin: hidden products must be reachable too."""
    return conn.execute(
        """
        SELECT id, category_id, title, price_kop, description, in_stock, is_active
        FROM products WHERE id = ?
        """,
        (product_id,),
    ).fetchone()


def get_products(conn: sqlite3.Connection, product_ids: list[int]) -> list[sqlite3.Row]:
    if not product_ids:
        return []
    placeholders = ",".join("?" * len(product_ids))
    return conn.execute(
        f"SELECT id, title, price_kop FROM products WHERE is_active = 1 AND id IN ({placeholders})",
        tuple(product_ids),
    ).fetchall()


def upsert_user(conn: sqlite3.Connection, tg_id: int, username: str | None, first_name: str | None) -> None:
    conn.execute(
        """
        INSERT INTO users (tg_id, username, first_name) VALUES (?, ?, ?)
        ON CONFLICT(tg_id) DO UPDATE SET
            username = excluded.username,
            first_name = excluded.first_name
        """,
        (tg_id, username, first_name),
    )
    conn.commit()


def create_order(
    conn: sqlite3.Connection,
    tg_id: int,
    customer_name: str,
    phone: str,
    comment: str,
    items: list[dict],
) -> int:
    """items: [{"id", "title", "price_kop", "qty"}]. Title and price are stored as a snapshot."""
    total = sum(item["price_kop"] * item["qty"] for item in items)
    with conn:
        cursor = conn.execute(
            """
            INSERT INTO orders (user_id, total_kop, customer_name, phone, comment)
            VALUES (?, ?, ?, ?, ?)
            """,
            (tg_id, total, customer_name, phone, comment),
        )
        order_id = cursor.lastrowid
        conn.executemany(
            """
            INSERT INTO order_items (order_id, product_id, title_snapshot, price_kop_snapshot, qty)
            VALUES (?, ?, ?, ?, ?)
            """,
            [
                (order_id, item["id"], item["title"], item["price_kop"], item["qty"])
                for item in items
            ],
        )
        conn.execute("INSERT INTO order_events (order_id, status) VALUES (?, 'new')", (order_id,))
    return order_id


def get_order(conn: sqlite3.Connection, order_id: int) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT id, user_id, status, total_kop, customer_name, phone, comment, created_at"
        " FROM orders WHERE id = ?",
        (order_id,),
    ).fetchone()


def get_order_items(conn: sqlite3.Connection, order_id: int) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT title_snapshot, price_kop_snapshot, qty FROM order_items WHERE order_id = ? ORDER BY id",
        (order_id,),
    ).fetchall()


def list_user_orders(conn: sqlite3.Connection, tg_id: int, limit: int = 5) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT id, status, total_kop, created_at FROM orders WHERE user_id = ?"
        " ORDER BY id DESC LIMIT ?",
        (tg_id, limit),
    ).fetchall()


def list_orders_by_status(conn: sqlite3.Connection, status: str, limit: int = 10) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT id, status, total_kop, customer_name, phone, created_at FROM orders"
        " WHERE status = ? ORDER BY id LIMIT ?",
        (status, limit),
    ).fetchall()


def count_orders(conn: sqlite3.Connection, status: str) -> int:
    return conn.execute("SELECT count(*) FROM orders WHERE status = ?", (status,)).fetchone()[0]


def set_status(conn: sqlite3.Connection, order_id: int, status: str) -> None:
    with conn:
        conn.execute(
            "UPDATE orders SET status = ?, updated_at = datetime('now') WHERE id = ?",
            (status, order_id),
        )
        conn.execute("INSERT INTO order_events (order_id, status) VALUES (?, ?)", (order_id, status))


def list_products_admin(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    """Everything, including hidden products: the owner has to see what he turned off."""
    return conn.execute(
        """
        SELECT p.id, p.title, p.price_kop, p.in_stock, p.is_active, c.title AS category
        FROM products p JOIN categories c ON c.id = p.category_id
        ORDER BY c.position, p.id
        """
    ).fetchall()


def set_product_stock(conn: sqlite3.Connection, product_id: int, in_stock: bool) -> None:
    conn.execute("UPDATE products SET in_stock = ? WHERE id = ?", (1 if in_stock else 0, product_id))
    conn.commit()


def set_product_active(conn: sqlite3.Connection, product_id: int, is_active: bool) -> None:
    conn.execute("UPDATE products SET is_active = ? WHERE id = ?", (1 if is_active else 0, product_id))
    conn.commit()


def create_product(
    conn: sqlite3.Connection, category_id: int, title: str, price_kop: int, description: str = ""
) -> int:
    cursor = conn.execute(
        "INSERT INTO products (category_id, title, price_kop, description) VALUES (?, ?, ?, ?)",
        (category_id, title, price_kop, description),
    )
    conn.commit()
    return cursor.lastrowid
