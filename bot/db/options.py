"""Product options (size, add-ons), cart lines with options, favorites, search and "repeat order".
DB layer only: no Telegram, no texts. Prices are integer kopecks."""
import sqlite3


def _ids(option_ids_str: str) -> list[int]:
    return [int(part) for part in option_ids_str.split(",") if part.strip().isdigit()]


def _marks(count: int) -> str:
    return ",".join("?" * count)


def add_group(
    conn: sqlite3.Connection, product_id: int, title: str, kind: str = "single", required: bool = False
) -> int:
    with conn:
        position = conn.execute(
            "SELECT coalesce(max(position), 0) + 1 FROM option_groups WHERE product_id = ?", (product_id,)
        ).fetchone()[0]
        cursor = conn.execute(
            "INSERT INTO option_groups (product_id, title, kind, required, position) VALUES (?, ?, ?, ?, ?)",
            (product_id, title, kind, 1 if required else 0, position),
        )
    return cursor.lastrowid


def add_option(conn: sqlite3.Connection, group_id: int, title: str, price_delta_kop: int = 0) -> int:
    with conn:
        position = conn.execute(
            "SELECT coalesce(max(position), 0) + 1 FROM options WHERE group_id = ?", (group_id,)
        ).fetchone()[0]
        cursor = conn.execute(
            "INSERT INTO options (group_id, title, price_delta_kop, position) VALUES (?, ?, ?, ?)",
            (group_id, title, price_delta_kop, position),
        )
    return cursor.lastrowid


def list_groups(conn: sqlite3.Connection, product_id: int) -> list[dict]:
    """Groups of a product with their active options under the key "options"."""
    groups = [
        {**dict(row), "options": []}
        for row in conn.execute(
            "SELECT id, title, kind, required FROM option_groups WHERE product_id = ? ORDER BY position, id",
            (product_id,),
        )
    ]
    by_id = {group["id"]: group for group in groups}
    if not by_id:
        return []
    rows = conn.execute(
        f"SELECT id, group_id, title, price_delta_kop FROM options"
        f" WHERE is_active = 1 AND group_id IN ({_marks(len(by_id))}) ORDER BY position, id",
        tuple(by_id),
    )
    for row in rows:
        by_id[row["group_id"]]["options"].append(dict(row))
    return groups


def normalise_option_ids(conn: sqlite3.Connection, product_id: int, option_ids: list[int]) -> str | None:
    """Sorted 'id,id' string of a valid choice ('' when there are no options), None when the choice is invalid."""
    if not all(isinstance(i, int) and not isinstance(i, bool) for i in option_ids):
        return None
    chosen = sorted(set(option_ids))
    per_group: dict[int, int] = {}
    kinds: dict[int, str] = {}
    if chosen:
        rows = conn.execute(
            f"SELECT o.group_id, g.kind FROM options o JOIN option_groups g ON g.id = o.group_id"
            f" WHERE g.product_id = ? AND o.is_active = 1 AND o.id IN ({_marks(len(chosen))})",
            (product_id, *chosen),
        ).fetchall()
        if len(rows) != len(chosen):  # an unknown, disabled or foreign option
            return None
        for row in rows:
            per_group[row["group_id"]] = per_group.get(row["group_id"], 0) + 1
            kinds[row["group_id"]] = row["kind"]
    if any(kinds[group_id] == "single" and count > 1 for group_id, count in per_group.items()):
        return None
    required = conn.execute(
        "SELECT id FROM option_groups WHERE product_id = ? AND required = 1", (product_id,)
    ).fetchall()
    if any(row["id"] not in per_group for row in required):
        return None
    return ",".join(str(i) for i in chosen)


def option_price(conn: sqlite3.Connection, option_ids_str: str) -> int:
    ids = _ids(option_ids_str)
    if not ids:
        return 0
    return conn.execute(
        f"SELECT coalesce(sum(price_delta_kop), 0) FROM options WHERE id IN ({_marks(len(ids))})", tuple(ids)
    ).fetchone()[0]


def option_titles(conn: sqlite3.Connection, option_ids_str: str) -> str:
    ids = _ids(option_ids_str)
    if not ids:
        return ""
    titles = {
        row["id"]: row["title"]
        for row in conn.execute(f"SELECT id, title FROM options WHERE id IN ({_marks(len(ids))})", tuple(ids))
    }
    return ", ".join(titles[i] for i in ids if i in titles)


def add_to_cart(
    conn: sqlite3.Connection,
    user_id: int,
    product_id: int,
    option_ids_str: str,
    qty: int = 1,
    max_qty: int = 99,
) -> None:
    """Adds qty to the line (user, product, options), capped at max_qty. A hidden product is ignored."""
    if qty <= 0 or max_qty <= 0:
        return
    with conn:
        conn.execute(
            """
            INSERT INTO cart_items (user_id, product_id, option_ids, qty)
            SELECT ?, id, ?, min(?, ?) FROM products WHERE id = ? AND is_active = 1
            ON CONFLICT(user_id, product_id, option_ids) DO UPDATE SET
                qty = min(qty + excluded.qty, ?),
                updated_at = datetime('now')
            """,
            (user_id, option_ids_str, qty, max_qty, product_id, max_qty),
        )


def cart_lines(conn: sqlite3.Connection, user_id: int) -> list[dict]:
    with conn:  # same rule as repo.get_cart: lines of hidden or deleted products are dropped
        conn.execute(
            "DELETE FROM cart_items WHERE user_id = ?"
            " AND product_id NOT IN (SELECT id FROM products WHERE is_active = 1)",
            (user_id,),
        )
    rows = conn.execute(
        """
        SELECT c.id, c.product_id, c.option_ids, c.qty, p.title, p.price_kop
        FROM cart_items c JOIN products p ON p.id = c.product_id
        WHERE c.user_id = ? ORDER BY c.id
        """,
        (user_id,),
    ).fetchall()
    lines = []
    for row in rows:
        unit = row["price_kop"] + option_price(conn, row["option_ids"])
        lines.append(
            {
                "line_id": row["id"],
                "product_id": row["product_id"],
                "title": row["title"],
                "options": option_titles(conn, row["option_ids"]),
                "option_ids": row["option_ids"],
                "qty": row["qty"],
                "unit_kop": unit,
                "sum_kop": unit * row["qty"],
            }
        )
    return lines


def set_line_qty(conn: sqlite3.Connection, user_id: int, line_id: int, qty: int) -> None:
    """qty <= 0 removes the line. Only the user's own line is touched."""
    with conn:
        if qty <= 0:
            conn.execute("DELETE FROM cart_items WHERE id = ? AND user_id = ?", (line_id, user_id))
        else:
            conn.execute(
                "UPDATE cart_items SET qty = ?, updated_at = datetime('now') WHERE id = ? AND user_id = ?",
                (qty, line_id, user_id),
            )


def toggle_favorite(conn: sqlite3.Connection, user_id: int, product_id: int) -> bool:
    """True if the product is a favorite after the call. A hidden product is never added."""
    with conn:
        removed = conn.execute(
            "DELETE FROM favorites WHERE user_id = ? AND product_id = ?", (user_id, product_id)
        ).rowcount
        if removed:
            return False
        added = conn.execute(
            "INSERT INTO favorites (user_id, product_id) SELECT ?, id FROM products WHERE id = ? AND is_active = 1",
            (user_id, product_id),
        ).rowcount
    return added == 1


def list_favorites(conn: sqlite3.Connection, user_id: int) -> list[dict]:
    rows = conn.execute(
        """
        SELECT p.id, p.title, p.price_kop
        FROM favorites f JOIN products p ON p.id = f.product_id
        WHERE f.user_id = ? AND p.is_active = 1
        ORDER BY p.id
        """,
        (user_id,),
    ).fetchall()
    return [dict(row) for row in rows]


def is_favorite(conn: sqlite3.Connection, user_id: int, product_id: int) -> bool:
    return (
        conn.execute(
            "SELECT 1 FROM favorites WHERE user_id = ? AND product_id = ?", (user_id, product_id)
        ).fetchone()
        is not None
    )


def search_products(conn: sqlite3.Connection, query: str, limit: int = 20) -> list[dict]:
    """Case-insensitive search in title and description. Filtered in Python: SQLite lower()/LIKE
    do not fold Cyrillic. shortcut: scans all active products, fine for a shop menu, not for 10k+ rows."""
    needle = query.strip().casefold()
    if not needle or limit <= 0:
        return []
    rows = conn.execute(
        "SELECT id, title, price_kop, in_stock, description FROM products WHERE is_active = 1 ORDER BY id"
    )
    found = []
    for row in rows:
        if needle in row["title"].casefold() or needle in row["description"].casefold():
            found.append({key: row[key] for key in ("id", "title", "price_kop", "in_stock")})
            if len(found) == limit:
                break
    return found


def snapshot_options(option_ids_str: str, titles: str) -> str:
    """order_items.options_snapshot: '3,7|Размер 40 см, Сыр'. '' when there are no options."""
    return f"{option_ids_str}|{titles}" if option_ids_str else ""


def last_order_lines(conn: sqlite3.Connection, user_id: int) -> list[dict]:
    """Lines of the user's latest order for "repeat order": [{"product_id", "option_ids", "qty"}].
    Hidden products are skipped, missing or disabled options are dropped. The caller still runs
    normalise_option_ids: a dropped option can leave a required group empty."""
    order = conn.execute(
        "SELECT id FROM orders WHERE user_id = ? ORDER BY id DESC LIMIT 1", (user_id,)
    ).fetchone()
    if order is None:
        return []
    rows = conn.execute(
        """
        SELECT oi.product_id, oi.qty, oi.options_snapshot
        FROM order_items oi JOIN products p ON p.id = oi.product_id AND p.is_active = 1
        WHERE oi.order_id = ? ORDER BY oi.id
        """,
        (order["id"],),
    ).fetchall()
    lines = []
    for row in rows:
        ids = _ids(row["options_snapshot"].partition("|")[0])
        if ids:
            alive = {
                r["id"]
                for r in conn.execute(
                    f"SELECT id FROM options WHERE is_active = 1 AND id IN ({_marks(len(ids))})", tuple(ids)
                )
            }
            ids = [i for i in ids if i in alive]
        lines.append(
            {
                "product_id": row["product_id"],
                "option_ids": ",".join(str(i) for i in sorted(set(ids))),
                "qty": row["qty"],
            }
        )
    return lines


def clear_groups(conn: sqlite3.Connection, product_id: int) -> None:
    """Removes every option group of a product. Past orders keep their own snapshot. Cart lines that carry
    options are dropped: blanking them would collide with a plain line of the same product (UNIQUE key)."""
    with conn:
        conn.execute("DELETE FROM option_groups WHERE product_id = ?", (product_id,))
        conn.execute("DELETE FROM cart_items WHERE product_id = ? AND option_ids != ''", (product_id,))
