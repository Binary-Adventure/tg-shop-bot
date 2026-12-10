import asyncio
from pathlib import Path

from bot import cart, handlers
from bot.db import repo
from bot.db.demo import seed_demo_catalogue
from bot.db.repo import create_product, list_categories, list_products
from bot.handlers.cart import change_cart, show_cart
from bot.handlers.catalog import PER_PAGE, show_categories, show_product, show_products
from bot.main import create_bot

from fakes import FakeCallback, buttons, invoke, make_state


def first_product(conn):
    return list_products(conn, list_categories(conn)[0]["id"])[0]


def test_categories_screen_lists_every_category(conn):
    seed_demo_catalogue(conn)
    callback = FakeCallback("catalog")
    invoke(show_categories, callback=callback, conn=conn)
    assert callback.message.last_text == "Категории:"
    labels = [button.text for button in buttons(callback.message.last_markup)]
    assert {"Пицца", "Напитки", "Десерты"} <= set(labels)


def test_products_screen_shows_the_category_products(conn):
    seed_demo_catalogue(conn)
    category_id = list_categories(conn)[0]["id"]
    callback = FakeCallback(f"catalog:{category_id}:0")
    invoke(show_products, callback=callback, conn=conn)
    expected = [row["title"] for row in list_products(conn, category_id)]
    labels = [button.text for button in buttons(callback.message.last_markup)]
    assert [label for label in labels if label in expected] == expected


def test_product_card_shows_title_price_and_stock(conn):
    seed_demo_catalogue(conn)
    product = first_product(conn)
    callback = FakeCallback(f"product:{product['id']}")
    invoke(show_product, callback=callback, state=make_state(), conn=conn)
    text = callback.message.last_text
    assert product["title"] in text
    assert "459 ₽" in text
    assert "В наличии" in text


def test_add_to_cart_through_the_card(conn):
    seed_demo_catalogue(conn)
    product = first_product(conn)
    state = make_state()
    invoke(show_product, callback=FakeCallback(f"product:{product['id']}"), state=state, conn=conn)
    callback = FakeCallback(f"product:{product['id']}:add")
    invoke(show_product, callback=callback, state=state, conn=conn)
    assert callback.alerts == [(f"Добавлено: {product['title']}", False)]

    screen = FakeCallback("cart")
    invoke(show_cart, callback=screen, state=state, conn=conn)
    assert product["title"] in screen.message.last_text
    assert "459 ₽" in screen.message.last_text


def test_cart_math_after_increment(conn):
    seed_demo_catalogue(conn)
    product = first_product(conn)
    state = make_state()
    invoke(show_product, callback=FakeCallback(f"product:{product['id']}:add"), state=state, conn=conn)
    callback = FakeCallback(f"cart:inc:{product['id']}")
    invoke(change_cart, callback=callback, state=state, conn=conn)
    assert "× 2" in callback.message.last_text
    assert "918 ₽" in callback.message.last_text


def test_decrement_to_zero_empties_the_cart(conn):
    seed_demo_catalogue(conn)
    product = first_product(conn)
    state = make_state()
    invoke(show_product, callback=FakeCallback(f"product:{product['id']}:add"), state=state, conn=conn)
    callback = FakeCallback(f"cart:dec:{product['id']}")
    invoke(change_cart, callback=callback, state=state, conn=conn)
    assert callback.message.last_text == "Корзина пуста."


def test_product_card_keeps_its_html_and_escapes_data(conn):
    seed_demo_catalogue(conn)
    category_id = list_categories(conn)[0]["id"]
    product_id = create_product(conn, category_id, "Кола <0,5> & лёд", 14900, "<script>")
    callback = FakeCallback(f"product:{product_id}")
    invoke(show_product, callback=callback, state=make_state(), conn=conn)
    text = callback.message.last_text
    assert text.startswith("<b>Кола &lt;0,5&gt; &amp; лёд</b>\n&lt;script&gt;")
    assert "Цена: <b>149 ₽</b>" in text


def test_bot_sends_html_by_default_and_handlers_do_not_override_it():
    bot = create_bot("123:test")
    assert bot.default.parse_mode == "HTML"
    for path in Path(handlers.__file__).parent.glob("*.py"):
        assert "parse_mode" not in path.read_text(encoding="utf-8"), path.name


def test_out_of_stock_product_cannot_be_added(conn):
    seed_demo_catalogue(conn)
    product = first_product(conn)
    conn.execute("UPDATE products SET in_stock = 0 WHERE id = ?", (product["id"],))
    state = make_state()
    callback = FakeCallback(f"product:{product['id']}:add")
    invoke(show_product, callback=callback, state=state, conn=conn)
    assert callback.alerts == [("Нет в наличии", True)]
    assert repo.get_cart(conn, callback.from_user.id) == {}


def test_hidden_product_leaves_the_cart_screen(conn):
    seed_demo_catalogue(conn)
    product = first_product(conn)
    state = make_state()
    invoke(show_product, callback=FakeCallback(f"product:{product['id']}:add"), state=state, conn=conn)
    repo.set_product_active(conn, product["id"], False)
    screen = FakeCallback("cart")
    invoke(show_cart, callback=screen, state=state, conn=conn)
    assert screen.message.last_text == "Корзина пуста."


def test_second_page_of_products_is_reachable(conn):
    seed_demo_catalogue(conn)
    category_id = list_categories(conn)[0]["id"]
    for number in range(PER_PAGE):
        create_product(conn, category_id, f"Extra {number}", 100)
    total = len(list_products(conn, category_id))

    first = FakeCallback(f"catalog:{category_id}:0")
    invoke(show_products, callback=first, conn=conn)
    second = FakeCallback(f"catalog:{category_id}:1")
    invoke(show_products, callback=second, conn=conn)
    on_first = [b for b in buttons(first.message.last_markup) if b.callback_data.startswith("product:")]
    on_second = [b for b in buttons(second.message.last_markup) if b.callback_data.startswith("product:")]
    assert len(on_first) == PER_PAGE
    assert len(on_second) == total - PER_PAGE
    assert "catalog:%d:0" % category_id in [b.callback_data for b in buttons(second.message.last_markup)]


def test_page_beyond_the_end_is_clamped_and_garbage_data_is_ignored(conn):
    seed_demo_catalogue(conn)
    category_id = list_categories(conn)[0]["id"]
    far = FakeCallback(f"catalog:{category_id}:99")
    invoke(show_products, callback=far, conn=conn)
    assert far.message.last_markup is not None

    garbage = FakeCallback("catalog:x:y")
    invoke(show_products, callback=garbage, conn=conn)
    assert garbage.alerts == [(None, False)] and garbage.message.answers == []

    gone = FakeCallback("catalog:999:0")
    invoke(show_products, callback=gone, conn=conn)
    assert gone.alerts == [("Такой категории больше нет.", True)]


def test_missing_product_alerts_instead_of_crashing(conn):
    callback = FakeCallback("product:999")
    invoke(show_product, callback=callback, state=make_state(), conn=conn)
    assert callback.alerts and callback.alerts[0][1] is True
