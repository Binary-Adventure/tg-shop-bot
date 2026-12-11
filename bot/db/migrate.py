import sqlite3
from pathlib import Path


def connect(db_path: Path | str) -> sqlite3.Connection:
    """Open (and create) the database. Rows behave like dicts, foreign keys are on."""
    path = Path(db_path)
    if path.parent and str(path.parent) not in ("", "."):
        path.parent.mkdir(parents=True, exist_ok=True)
    # check_same_thread=False: the bot and the web server share this connection, but both run on one event loop
    # and use it without awaiting in the middle of a query, so two threads never touch it at the same moment.
    conn = sqlite3.connect(path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


# CREATE TABLE IF NOT EXISTS leaves an existing table as it is, so columns added after the first release
# are applied here with ALTER TABLE: (table, column, definition). New tables go to schema.sql.
ADDED_COLUMNS = (
    ("products", "photo_file_id", "TEXT"),
    ("orders", "delivery_type", "TEXT NOT NULL DEFAULT 'pickup'"),
    ("orders", "address", "TEXT NOT NULL DEFAULT ''"),
    ("orders", "delivery_fee_kop", "INTEGER NOT NULL DEFAULT 0"),
    # payment_status is separate from status: the status CHECK of an existing table cannot be widened by ALTER.
    # An unpaid online order keeps status 'new' but is hidden from the admin until payment_status is 'paid'.
    ("orders", "payment_method", "TEXT NOT NULL DEFAULT 'cod'"),
    ("orders", "payment_status", "TEXT NOT NULL DEFAULT 'none'"),
    ("orders", "payment_charge_id", "TEXT"),
    ("orders", "promo_code", "TEXT"),
    ("orders", "discount_kop", "INTEGER NOT NULL DEFAULT 0"),
    ("orders", "bonus_spent_kop", "INTEGER NOT NULL DEFAULT 0"),
    ("order_items", "options_snapshot", "TEXT NOT NULL DEFAULT ''"),
)


def _columns(conn: sqlite3.Connection, table: str) -> set[str]:
    return {row[1] for row in conn.execute(f"PRAGMA table_info({table})")}


def _rebuild_cart(conn: sqlite3.Connection) -> bool:
    """cart_items was keyed (user_id, product_id); options need a third key part, which ALTER cannot add.
    The old table is renamed away here, schema.sql creates the new one, copy_old_cart() moves the lines."""
    if "option_ids" in _columns(conn, "cart_items") or not _columns(conn, "cart_items"):
        return False
    conn.execute("ALTER TABLE cart_items RENAME TO cart_items_old")
    return True


def migrate(conn: sqlite3.Connection) -> None:
    """Apply schema.sql, then add the missing columns. Safe to run on every start, data is kept."""
    rebuilt = _rebuild_cart(conn)
    schema = Path(__file__).with_name("schema.sql").read_text(encoding="utf-8")
    conn.executescript(schema)
    if rebuilt:
        conn.execute(
            "INSERT INTO cart_items (user_id, product_id, qty, updated_at)"
            " SELECT user_id, product_id, qty, updated_at FROM cart_items_old"
        )
        conn.execute("DROP TABLE cart_items_old")
    for table, column, definition in ADDED_COLUMNS:
        if column not in _columns(conn, table):
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")
    conn.commit()
