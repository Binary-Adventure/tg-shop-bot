import sqlite3

import pytest


def test_migrate_creates_all_tables(conn):
    tables = {
        row["name"]
        for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
    }
    assert {
        "categories",
        "products",
        "users",
        "orders",
        "order_items",
        "order_events",
    } <= tables


def test_migrate_is_idempotent(conn):
    from bot.db.migrate import migrate

    migrate(conn)
    migrate(conn)
    assert conn.execute("SELECT count(*) FROM categories").fetchone()[0] == 0


def old_database(tmp_path):
    """A database from the first release: schema.sql has no column from ADDED_COLUMNS, so it makes one."""
    from pathlib import Path

    from bot.db import migrate as migrate_module

    old = migrate_module.connect(tmp_path / "old.db")
    old.executescript(Path(migrate_module.__file__).with_name("schema.sql").read_text(encoding="utf-8"))
    old.execute("INSERT INTO categories (title) VALUES ('Пицца')")
    old.execute("INSERT INTO products (category_id, title, price_kop) VALUES (1, 'Маргарита', 45900)")
    old.commit()
    return old


def test_migrate_adds_new_columns_to_an_existing_database_and_keeps_data(tmp_path):
    from bot.db.migrate import ADDED_COLUMNS, migrate

    old = old_database(tmp_path)
    assert "photo_file_id" not in {row[1] for row in old.execute("PRAGMA table_info(products)")}

    migrate(old)
    migrate(old)

    for table, column, _ in ADDED_COLUMNS:
        assert column in {row[1] for row in old.execute(f"PRAGMA table_info({table})")}
    row = old.execute("SELECT title, price_kop, photo_file_id FROM products").fetchone()
    assert (row["title"], row["price_kop"], row["photo_file_id"]) == ("Маргарита", 45900, None)
    old.close()


def test_order_status_check_rejects_unknown_value(conn):
    conn.execute("INSERT INTO users (tg_id, first_name) VALUES (1, 'Тест')")
    conn.execute("INSERT INTO orders (user_id, total_kop) VALUES (1, 100)")
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("INSERT INTO orders (user_id, status, total_kop) VALUES (1, 'paid', 100)")
