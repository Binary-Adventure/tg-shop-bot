import sqlite3
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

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


def list_catalog(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    """Every sellable product with what the Mini App draws. photo_file_id is reduced to a flag: it is Telegram's
    internal id and must not leave the server."""
    return conn.execute(
        """
        SELECT p.id, p.category_id, p.title, p.price_kop, p.description, p.in_stock,
               p.photo_file_id IS NOT NULL AS has_photo
        FROM products p JOIN categories c ON c.id = p.category_id
        WHERE p.is_active = 1 AND c.is_active = 1
        ORDER BY c.position, c.id, p.id
        """
    ).fetchall()


def get_category(conn: sqlite3.Connection, category_id: int) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT id, title FROM categories WHERE id = ? AND is_active = 1",
        (category_id,),
    ).fetchone()


def get_product(conn: sqlite3.Connection, product_id: int) -> sqlite3.Row | None:
    return conn.execute(
        """
        SELECT id, category_id, title, price_kop, description, in_stock, is_active, photo_file_id
        FROM products
        WHERE id = ? AND is_active = 1
        """,
        (product_id,),
    ).fetchone()


def get_product_any(conn: sqlite3.Connection, product_id: int) -> sqlite3.Row | None:
    """For the admin: hidden products must be reachable too."""
    return conn.execute(
        """
        SELECT id, category_id, title, price_kop, description, in_stock, is_active, photo_file_id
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


def get_cart(conn: sqlite3.Connection, user_id: int) -> dict[int, int]:
    """{product_id: qty}. Lines of products that were hidden or deleted are dropped here,
    so every screen sees the same cart."""
    with conn:
        conn.execute(
            "DELETE FROM cart_items WHERE user_id = ?"
            " AND product_id NOT IN (SELECT id FROM products WHERE is_active = 1)",
            (user_id,),
        )
    rows = conn.execute(
        "SELECT product_id, sum(qty) AS qty FROM cart_items WHERE user_id = ?"
        " GROUP BY product_id ORDER BY min(id)",
        (user_id,),
    ).fetchall()
    return {row["product_id"]: row["qty"] for row in rows}


def cart_count(conn: sqlite3.Connection, user_id: int) -> int:
    return sum(get_cart(conn, user_id).values())


def set_cart_qty(conn: sqlite3.Connection, user_id: int, product_id: int, qty: int) -> None:
    """qty <= 0 removes the line. A hidden or missing product is never put into a cart."""
    with conn:
        if qty <= 0:
            conn.execute(
                "DELETE FROM cart_items WHERE user_id = ? AND product_id = ? AND option_ids = ''",
                (user_id, product_id),
            )
            return
        conn.execute(
            """
            INSERT INTO cart_items (user_id, product_id, option_ids, qty)
            SELECT ?, id, '', ? FROM products WHERE id = ? AND is_active = 1
            ON CONFLICT(user_id, product_id, option_ids) DO UPDATE SET
                qty = excluded.qty,
                updated_at = datetime('now')
            """,
            (user_id, qty, product_id),
        )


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
    delivery_type: str = "pickup",
    address: str = "",
    delivery_fee_kop: int = 0,
    payment_method: str = "cod",
    promo_code: str | None = None,
    discount_kop: int = 0,
    bonus_spent_kop: int = 0,
) -> int:
    """items: [{"id", "title", "price_kop", "qty", "option_ids", "options"}]. price_kop is the unit price with
    options included. Title, price and chosen options are stored as a snapshot.

    Everything happens in one transaction: the order, the promo use, the bonus spending and the emptied cart.
    A promo code that ran out between the check and the order raises ValueError and nothing is written.
    An online payment starts as payment_status 'pending' and stays invisible to the admin until it is paid.
    """
    from bot.db import promo as promo_repo
    from bot.db.options import snapshot_options

    goods = sum(item["price_kop"] * item["qty"] for item in items)
    # the code is stored exactly as it was consumed, so cancelling refunds the same row
    promo_code = promo_repo.normalise_code(promo_code) if promo_code else None
    total = promo_repo.price_order(goods, delivery_fee_kop, discount_kop, bonus_spent_kop)
    payment_status = "none" if payment_method == "cod" else "pending"
    with conn:
        if promo_code and not _consume_promo(conn, promo_code):
            raise ValueError("promo code is used up")
        conn.execute("DELETE FROM cart_items WHERE user_id = ?", (tg_id,))
        cursor = conn.execute(
            """
            INSERT INTO orders (user_id, total_kop, customer_name, phone, comment,
                                delivery_type, address, delivery_fee_kop, payment_method, payment_status,
                                promo_code, discount_kop, bonus_spent_kop)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (tg_id, total, customer_name, phone, comment, delivery_type, address, delivery_fee_kop,
             payment_method, payment_status, promo_code, discount_kop, bonus_spent_kop),
        )
        order_id = cursor.lastrowid
        conn.executemany(
            """
            INSERT INTO order_items (order_id, product_id, title_snapshot, price_kop_snapshot, qty, options_snapshot)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    order_id, item["id"], item["title"], item["price_kop"], item["qty"],
                    snapshot_options(item.get("option_ids", ""), item.get("options", "")),
                )
                for item in items
            ],
        )
        if bonus_spent_kop:
            conn.execute(
                "INSERT INTO bonus_ledger (user_id, delta_kop, order_id, reason) VALUES (?, ?, ?, 'spent')",
                (tg_id, -bonus_spent_kop, order_id),
            )
        conn.execute("INSERT INTO order_events (order_id, status) VALUES (?, 'new')", (order_id,))
    return order_id


def _consume_promo(conn: sqlite3.Connection, code: str) -> bool:
    cursor = conn.execute(
        "UPDATE promo_codes SET used_count = used_count + 1"
        " WHERE code = ? AND is_active = 1 AND (max_uses IS NULL OR used_count < max_uses)",
        ("".join(code.split()).upper(),),
    )
    return cursor.rowcount == 1


def expire_unpaid(conn: sqlite3.Connection, minutes: int = 30, now: datetime | None = None) -> int:
    """Cancels online orders nobody paid for. Without it a customer could sit on a promo code's last use
    or on their bonuses with an invoice they never pay. Returns how many orders were cancelled."""
    cutoff = ((now or datetime.now(timezone.utc)) - timedelta(minutes=minutes)).strftime("%Y-%m-%d %H:%M:%S")
    ids = [
        row["id"]
        for row in conn.execute(
            "SELECT id FROM orders WHERE payment_status = 'pending' AND created_at <= ?", (cutoff,)
        )
    ]
    return sum(cancel_unpaid(conn, order_id) for order_id in ids)


def mark_paid(conn: sqlite3.Connection, order_id: int, charge_id: str) -> bool:
    """True only the first time: a repeated successful_payment update must not notify the admin twice."""
    with conn:
        cursor = conn.execute(
            "UPDATE orders SET payment_status = 'paid', payment_charge_id = ?, updated_at = datetime('now')"
            " WHERE id = ? AND payment_status = 'pending'",
            (charge_id, order_id),
        )
    return cursor.rowcount == 1


def cancel_unpaid(conn: sqlite3.Connection, order_id: int) -> bool:
    """An online order that was never paid is dropped and its bonus spending returned. Paid orders are not touched."""
    with conn:
        order = conn.execute(
            "SELECT user_id, bonus_spent_kop, promo_code FROM orders WHERE id = ? AND payment_status = 'pending'",
            (order_id,),
        ).fetchone()
        if order is None:
            return False
        conn.execute("UPDATE orders SET status = 'declined', payment_status = 'cancelled' WHERE id = ?", (order_id,))
        conn.execute("INSERT INTO order_events (order_id, status) VALUES (?, 'declined')", (order_id,))
        if order["bonus_spent_kop"]:
            conn.execute(
                "INSERT INTO bonus_ledger (user_id, delta_kop, order_id, reason) VALUES (?, ?, ?, 'refund')",
                (order["user_id"], order["bonus_spent_kop"], order_id),
            )
        if order["promo_code"]:
            conn.execute("UPDATE promo_codes SET used_count = max(0, used_count - 1) WHERE code = ?", (order["promo_code"],))
    return True


def get_order(conn: sqlite3.Connection, order_id: int) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT id, user_id, status, total_kop, customer_name, phone, comment, created_at,"
        " delivery_type, address, delivery_fee_kop, payment_method, payment_status, payment_charge_id,"
        " promo_code, discount_kop, bonus_spent_kop"
        " FROM orders WHERE id = ?",
        (order_id,),
    ).fetchone()


def today_start(tz: str) -> str:
    """Local midnight as a UTC timestamp string, to compare with orders.created_at (UTC)."""
    try:
        zone = ZoneInfo(tz)
    except ZoneInfoNotFoundError:
        zone = timezone.utc
    midnight = datetime.now(zone).replace(hour=0, minute=0, second=0, microsecond=0)
    return midnight.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def today_stats(conn: sqlite3.Connection, day_start: str) -> dict:
    """Orders since day_start (UTC 'YYYY-MM-DD HH:MM:SS'): count, revenue of handed-out orders, average check."""
    row = conn.execute(
        """
        SELECT count(*) AS orders,
               coalesce(sum(CASE WHEN status = 'done' THEN total_kop END), 0) AS revenue_kop,
               coalesce(avg(total_kop), 0) AS average_kop
        FROM orders WHERE created_at >= ? AND payment_status NOT IN ('pending', 'cancelled')
        """,
        (day_start,),
    ).fetchone()
    return {
        "orders": row["orders"],
        "revenue_kop": row["revenue_kop"],
        "average_kop": int(row["average_kop"] or 0),
    }


def get_order_items(conn: sqlite3.Connection, order_id: int) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT title_snapshot, price_kop_snapshot, qty, options_snapshot FROM order_items"
        " WHERE order_id = ? ORDER BY id",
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
        " WHERE status = ? AND payment_status NOT IN ('pending', 'cancelled') ORDER BY id LIMIT ?",
        (status, limit),
    ).fetchall()


def count_orders(conn: sqlite3.Connection, status: str) -> int:
    return conn.execute(
        "SELECT count(*) FROM orders WHERE status = ? AND payment_status NOT IN ('pending', 'cancelled')",
        (status,),
    ).fetchone()[0]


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


def set_product_photo(conn: sqlite3.Connection, product_id: int, file_id: str | None) -> None:
    """file_id is Telegram's id of an uploaded photo; the image itself is never downloaded."""
    conn.execute("UPDATE products SET photo_file_id = ? WHERE id = ?", (file_id, product_id))
    conn.commit()


def set_product_price(conn: sqlite3.Connection, product_id: int, price_kop: int) -> None:
    conn.execute("UPDATE products SET price_kop = ? WHERE id = ?", (price_kop, product_id))
    conn.commit()


def set_product_description(conn: sqlite3.Connection, product_id: int, description: str) -> None:
    conn.execute("UPDATE products SET description = ? WHERE id = ?", (description, product_id))
    conn.commit()


def set_product_category(conn: sqlite3.Connection, product_id: int, category_id: int) -> None:
    conn.execute("UPDATE products SET category_id = ? WHERE id = ?", (category_id, product_id))
    conn.commit()


def product_was_ordered(conn: sqlite3.Connection, product_id: int) -> bool:
    return bool(
        conn.execute("SELECT 1 FROM order_items WHERE product_id = ? LIMIT 1", (product_id,)).fetchone()
    )


def delete_product(conn: sqlite3.Connection, product_id: int) -> None:
    """Hard delete. Order history keeps its own title/price snapshot, but the foreign key
    order_items.product_id means a product that was ever ordered must be hidden, not removed."""
    conn.execute("DELETE FROM products WHERE id = ?", (product_id,))
    conn.commit()


def list_recent_orders(conn: sqlite3.Connection, limit: int = 10) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT id, status, total_kop, customer_name, phone, created_at FROM orders"
        " WHERE payment_status NOT IN ('pending', 'cancelled') ORDER BY id DESC LIMIT ?",
        (limit,),
    ).fetchall()


def create_product(
    conn: sqlite3.Connection, category_id: int, title: str, price_kop: int, description: str = ""
) -> int:
    cursor = conn.execute(
        "INSERT INTO products (category_id, title, price_kop, description) VALUES (?, ?, ?, ?)",
        (category_id, title, price_kop, description),
    )
    conn.commit()
    return cursor.lastrowid
