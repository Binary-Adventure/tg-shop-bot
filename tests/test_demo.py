from bot.db.demo import DEMO_CATALOGUE, seed_demo_catalogue
from bot.db.repo import list_categories, list_products


def test_seed_inserts_the_whole_demo_catalogue(conn):
    expected = sum(len(items) for items in DEMO_CATALOGUE.values())
    assert seed_demo_catalogue(conn) == expected
    assert conn.execute("SELECT count(*) FROM categories").fetchone()[0] == len(DEMO_CATALOGUE)


def test_seed_twice_does_not_duplicate(conn):
    seed_demo_catalogue(conn)
    assert seed_demo_catalogue(conn) == 0
    assert conn.execute("SELECT count(*) FROM products").fetchone()[0] == sum(
        len(items) for items in DEMO_CATALOGUE.values()
    )


def test_categories_come_in_configured_order(conn):
    seed_demo_catalogue(conn)
    assert [row["title"] for row in list_categories(conn)] == list(DEMO_CATALOGUE)


def test_products_are_filtered_by_category(conn):
    seed_demo_catalogue(conn)
    drinks = [row["title"] for row in list_categories(conn) if row["title"] == "Напитки"]
    assert drinks
    category_id = next(row["id"] for row in list_categories(conn) if row["title"] == "Напитки")
    titles = [row["title"] for row in list_products(conn, category_id)]
    assert titles == [title for title, _, _ in DEMO_CATALOGUE["Напитки"]]


def test_hidden_product_does_not_show_up(conn):
    seed_demo_catalogue(conn)
    category_id = list_categories(conn)[0]["id"]
    conn.execute("UPDATE products SET is_active = 0 WHERE category_id = ? AND id = ("
                 "SELECT min(id) FROM products WHERE category_id = ?)", (category_id, category_id))
    conn.commit()
    visible = [row["title"] for row in list_products(conn, category_id)]
    assert DEMO_CATALOGUE["Пицца"][0][0] not in visible


def test_pizza_preset_has_sizes_addons_and_a_welcome_promo(conn):
    from bot.db import options, promo

    seed_demo_catalogue(conn, with_extras=True)
    pepperoni = conn.execute("SELECT id FROM products WHERE title = 'Пепперони'").fetchone()["id"]
    groups = options.list_groups(conn, pepperoni)
    assert [(g["title"], g["kind"], g["required"]) for g in groups] == [("Размер", "single", 1), ("Добавки", "multi", 0)]
    assert promo.check_promo(conn, "welcome10", 10000)[0] == 1000


def test_shop_preset_is_a_different_catalogue(conn):
    assert seed_demo_catalogue(conn, "shop", with_extras=True) == 8
    assert [g["title"] for g in __import__("bot.db.options", fromlist=["x"]).list_groups(conn, 4)] == ["Размер", "Добавки"]
    assert "Круассан с миндалём" in [r["title"] for r in conn.execute("SELECT title FROM products")]


def test_unknown_preset_is_refused_and_nothing_is_seeded(conn):
    import pytest

    with pytest.raises(ValueError):
        seed_demo_catalogue(conn, "casino")
    assert conn.execute("SELECT count(*) FROM products").fetchone()[0] == 0
