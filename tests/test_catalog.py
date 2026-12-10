from bot.db.demo import seed_demo_catalogue
from bot.db.repo import list_categories, list_products
from bot.handlers.cart import change_cart, show_cart
from bot.handlers.catalog import show_categories, show_product, show_products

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


def test_missing_product_alerts_instead_of_crashing(conn):
    callback = FakeCallback("product:999")
    invoke(show_product, callback=callback, state=make_state(), conn=conn)
    assert callback.alerts and callback.alerts[0][1] is True
