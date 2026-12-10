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


def test_order_status_check_rejects_unknown_value(conn):
    conn.execute("INSERT INTO users (tg_id, first_name) VALUES (1, 'Тест')")
    conn.execute("INSERT INTO orders (user_id, total_kop) VALUES (1, 100)")
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("INSERT INTO orders (user_id, status, total_kop) VALUES (1, 'paid', 100)")
