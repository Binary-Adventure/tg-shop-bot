from bot.db import options as opt
from bot.db import repo


def _product(conn, title="Пицца", price=50000, description="", active=True):
    category_id = conn.execute("INSERT INTO categories (title) VALUES ('Меню')").lastrowid
    product_id = repo.create_product(conn, category_id, title, price, description)
    if not active:
        repo.set_product_active(conn, product_id, False)
    return product_id


def _pizza(conn):
    """Required size (30 cm +0, 40 cm +150 rub) and optional add-ons (cheese +50 rub, bacon +70 rub)."""
    product_id = _product(conn)
    size = opt.add_group(conn, product_id, "Размер", "single", required=True)
    s30 = opt.add_option(conn, size, "30 см")
    s40 = opt.add_option(conn, size, "40 см", 15000)
    extra = opt.add_group(conn, product_id, "Добавки", "multi")
    cheese = opt.add_option(conn, extra, "Сыр", 5000)
    bacon = opt.add_option(conn, extra, "Бекон", 7000)
    return product_id, s30, s40, cheese, bacon


def test_list_groups_skips_disabled_options(conn):
    product_id, s30, s40, cheese, bacon = _pizza(conn)
    conn.execute("UPDATE options SET is_active = 0 WHERE id = ?", (bacon,))
    groups = opt.list_groups(conn, product_id)
    assert [g["title"] for g in groups] == ["Размер", "Добавки"]
    assert [o["id"] for o in groups[1]["options"]] == [cheese]


def test_single_group_rejects_two_values(conn):
    product_id, s30, s40, *_ = _pizza(conn)
    assert opt.normalise_option_ids(conn, product_id, [s30, s40]) is None


def test_required_group_without_choice_is_rejected(conn):
    product_id, _s30, _s40, cheese, _bacon = _pizza(conn)
    assert opt.normalise_option_ids(conn, product_id, [cheese]) is None
    assert opt.normalise_option_ids(conn, product_id, []) is None


def test_option_of_another_product_is_rejected(conn):
    product_id, s30, *_ = _pizza(conn)
    _other, other_size, *_ = _pizza(conn)
    assert opt.normalise_option_ids(conn, product_id, [other_size]) is None


def test_disabled_option_is_rejected(conn):
    product_id, s30, s40, *_ = _pizza(conn)
    conn.execute("UPDATE options SET is_active = 0 WHERE id = ?", (s40,))
    assert opt.normalise_option_ids(conn, product_id, [s40]) is None


def test_normalise_returns_sorted_string(conn):
    product_id, s30, s40, cheese, bacon = _pizza(conn)
    assert opt.normalise_option_ids(conn, product_id, [bacon, s30, cheese]) == f"{s30},{cheese},{bacon}"


def test_product_without_options_gives_empty_string(conn):
    assert opt.normalise_option_ids(conn, _product(conn), []) == ""


def test_price_and_titles(conn):
    _pid, s30, s40, cheese, _bacon = _pizza(conn)
    ids = f"{s40},{cheese}"
    assert opt.option_price(conn, ids) == 20000
    assert opt.option_titles(conn, ids) == "40 см, Сыр"
    assert opt.option_price(conn, "") == 0


def test_same_pizza_in_two_sizes_is_two_lines(conn):
    product_id, s30, s40, *_ = _pizza(conn)
    opt.add_to_cart(conn, 1, product_id, str(s30))
    opt.add_to_cart(conn, 1, product_id, str(s40))
    assert len(opt.cart_lines(conn, 1)) == 2


def test_same_combination_in_other_order_is_one_line(conn):
    product_id, s30, s40, cheese, bacon = _pizza(conn)
    first = opt.normalise_option_ids(conn, product_id, [s30, cheese, bacon])
    second = opt.normalise_option_ids(conn, product_id, [bacon, cheese, s30])
    opt.add_to_cart(conn, 1, product_id, first)
    opt.add_to_cart(conn, 1, product_id, second)
    lines = opt.cart_lines(conn, 1)
    assert len(lines) == 1 and lines[0]["qty"] == 2


def test_line_sum_includes_surcharge(conn):
    product_id, s30, s40, cheese, _bacon = _pizza(conn)
    opt.add_to_cart(conn, 1, product_id, f"{s40},{cheese}", qty=2)
    (line,) = opt.cart_lines(conn, 1)
    assert line["unit_kop"] == 70000 and line["sum_kop"] == 140000
    assert line["options"] == "40 см, Сыр" and line["title"] == "Пицца"


def test_cart_qty_is_capped(conn):
    product_id = _product(conn)
    opt.add_to_cart(conn, 1, product_id, "", qty=60, max_qty=99)
    opt.add_to_cart(conn, 1, product_id, "", qty=60, max_qty=99)
    assert opt.cart_lines(conn, 1)[0]["qty"] == 99


def test_hidden_product_is_not_added_and_hidden_lines_are_dropped(conn):
    hidden = _product(conn, active=False)
    shown = _product(conn, "Суп")
    opt.add_to_cart(conn, 1, hidden, "")
    opt.add_to_cart(conn, 1, shown, "")
    repo.set_product_active(conn, shown, False)
    assert opt.cart_lines(conn, 1) == []


def test_set_line_qty_changes_and_deletes(conn):
    product_id = _product(conn)
    opt.add_to_cart(conn, 1, product_id, "")
    line_id = opt.cart_lines(conn, 1)[0]["line_id"]
    opt.set_line_qty(conn, 1, line_id, 5)
    assert opt.cart_lines(conn, 1)[0]["qty"] == 5
    opt.set_line_qty(conn, 1, line_id, 0)
    assert opt.cart_lines(conn, 1) == []


def test_set_line_qty_ignores_foreign_line(conn):
    product_id = _product(conn)
    opt.add_to_cart(conn, 1, product_id, "")
    line_id = opt.cart_lines(conn, 1)[0]["line_id"]
    opt.set_line_qty(conn, 2, line_id, 9)
    opt.set_line_qty(conn, 2, line_id, 0)
    assert opt.cart_lines(conn, 1)[0]["qty"] == 1


def test_toggle_favorite(conn):
    product_id = _product(conn)
    assert opt.toggle_favorite(conn, 1, product_id) is True
    assert opt.is_favorite(conn, 1, product_id) and not opt.is_favorite(conn, 2, product_id)
    assert [f["id"] for f in opt.list_favorites(conn, 1)] == [product_id]
    assert opt.toggle_favorite(conn, 1, product_id) is False
    assert opt.list_favorites(conn, 1) == []


def test_hidden_product_is_not_a_favorite(conn):
    hidden = _product(conn, active=False)
    shown = _product(conn, "Суп")
    assert opt.toggle_favorite(conn, 1, hidden) is False
    assert opt.is_favorite(conn, 1, hidden) is False
    opt.toggle_favorite(conn, 1, shown)
    repo.set_product_active(conn, shown, False)
    assert opt.list_favorites(conn, 1) == []


def test_search_is_case_insensitive_for_cyrillic(conn):
    pizza = _product(conn, "Пицца Пепперони")
    soup = _product(conn, "Суп", description="Острый, с ПЕРЦЕМ")
    assert [p["id"] for p in opt.search_products(conn, "ПЕППЕР")] == [pizza]
    assert [p["id"] for p in opt.search_products(conn, "перц")] == [soup]


def test_search_skips_hidden_and_empty_query(conn):
    _product(conn, "Пицца Пепперони", active=False)
    assert opt.search_products(conn, "пеппер") == []
    assert opt.search_products(conn, "   ") == []


def test_search_limit(conn):
    for i in range(3):
        _product(conn, f"Пицца {i}")
    assert len(opt.search_products(conn, "пицца", limit=2)) == 2


def test_last_order_lines_use_latest_order_and_drop_dead_options(conn):
    product_id, s30, s40, cheese, _bacon = _pizza(conn)
    gone = _product(conn, "Суп")
    repo.upsert_user(conn, 7, None, None)
    repo.create_order(conn, 7, "A", "1", "", [{"id": product_id, "title": "Пицца", "price_kop": 1, "qty": 1}])
    new_id = repo.create_order(
        conn, 7, "A", "1", "",
        [
            {"id": product_id, "title": "Пицца", "price_kop": 1, "qty": 2},
            {"id": gone, "title": "Суп", "price_kop": 1, "qty": 1},
        ],
    )
    snapshot = opt.snapshot_options(f"{s40},{cheese}", "40 см, Сыр")
    assert snapshot == f"{s40},{cheese}|40 см, Сыр"
    conn.execute(
        "UPDATE order_items SET options_snapshot = ? WHERE order_id = ? AND product_id = ?",
        (snapshot, new_id, product_id),
    )
    conn.execute("UPDATE options SET is_active = 0 WHERE id = ?", (cheese,))
    repo.set_product_active(conn, gone, False)
    assert opt.last_order_lines(conn, 7) == [{"product_id": product_id, "option_ids": str(s40), "qty": 2}]
    assert opt.last_order_lines(conn, 8) == []
