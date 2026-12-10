from bot.db import repo
from bot.db.demo import seed_demo_catalogue
from bot.db.repo import list_categories, list_products
from bot.handlers import admin as ad
from bot.handlers import checkout as co
from bot.handlers.catalog import show_product

from fakes import (
    FakeBot,
    FakeCallback,
    FakeMessage,
    FakeUser,
    buttons,
    invoke,
    make_state,
)


def make_order(conn, user_id=7):
    """Один заказ на claude... нет: на демо-каталоге, руками через репозиторий."""
    product = list_products(conn, list_categories(conn)[0]["id"])[0]
    repo.upsert_user(conn, user_id, "milat", "Милат")
    order_id = repo.create_order(
        conn,
        user_id,
        "Милат",
        "+79123456789",
        "Домофон 12",
        [{"id": product["id"], "title": product["title"], "price_kop": product["price_kop"], "qty": 2}],
    )
    return order_id, product


def test_parse_price_variants():
    assert ad.parse_price("459") == 45900
    assert ad.parse_price("459.5") == 45950
    assert ad.parse_price("459,50") == 45950
    assert ad.parse_price("0") is None
    assert ad.parse_price("много") is None
    assert ad.parse_price("459.999") is None


def test_admin_menu_counts_new_orders(conn):
    seed_demo_catalogue(conn)
    make_order(conn)
    callback = FakeCallback("admin", user=FakeUser(111))
    invoke(ad.admin_menu_callback, callback=callback, conn=conn)
    assert "Новых заказов: 1" in callback.message.last_text


def test_queue_lists_new_orders_and_opens_the_card(conn):
    seed_demo_catalogue(conn)
    order_id, product = make_order(conn)
    callback = FakeCallback("admin:queue", user=FakeUser(111))
    invoke(ad.show_queue, callback=callback, conn=conn)
    labels = [button.callback_data for button in buttons(callback.message.last_markup)]
    assert f"admin:order:{order_id}" in labels

    card = FakeCallback(f"admin:order:{order_id}", user=FakeUser(111))
    invoke(ad.show_order, callback=card, conn=conn)
    assert f"Заказ №{order_id}" in card.message.last_text
    assert product["title"] in card.message.last_text
    assert "+79123456789" in card.message.last_text


def test_accept_changes_status_and_notifies_the_customer(conn):
    seed_demo_catalogue(conn)
    order_id, _ = make_order(conn)
    bot = FakeBot()
    callback = FakeCallback(f"admin:set:{order_id}:accepted", user=FakeUser(111))
    invoke(ad.change_status, callback=callback, conn=conn, bot=bot)

    assert repo.get_order(conn, order_id)["status"] == "accepted"
    assert bot.sent and bot.sent[0][0] == 7
    assert "принят" in bot.sent[0][1]
    events = conn.execute(
        "SELECT status FROM order_events WHERE order_id = ? ORDER BY id", (order_id,)
    ).fetchall()
    assert [row["status"] for row in events] == ["new", "accepted"]


def test_decline_hides_the_next_step_button(conn):
    seed_demo_catalogue(conn)
    order_id, _ = make_order(conn)
    callback = FakeCallback(f"admin:set:{order_id}:declined", user=FakeUser(111))
    invoke(ad.change_status, callback=callback, conn=conn, bot=FakeBot())
    labels = [button.callback_data for button in buttons(callback.message.last_markup)]
    assert not any("admin:set" in label for label in labels)


def test_product_stock_toggle(conn):
    seed_demo_catalogue(conn)
    product = list_products(conn, list_categories(conn)[0]["id"])[0]
    callback = FakeCallback(f"admin:stock:{product['id']}", user=FakeUser(111))
    invoke(ad.toggle_stock, callback=callback, conn=conn)
    assert repo.get_product_any(conn, product["id"])["in_stock"] == 0
    assert "В наличии" in callback.message.last_markup.inline_keyboard[0][0].text


def test_hidden_product_disappears_from_the_catalog(conn):
    seed_demo_catalogue(conn)
    category_id = list_categories(conn)[0]["id"]
    product = list_products(conn, category_id)[0]
    callback = FakeCallback(f"admin:hide:{product['id']}", user=FakeUser(111))
    invoke(ad.toggle_visibility, callback=callback, conn=conn)
    assert product["id"] not in [row["id"] for row in list_products(conn, category_id)]

    back = FakeCallback(f"admin:hide:{product['id']}", user=FakeUser(111))
    invoke(ad.toggle_visibility, callback=back, conn=conn)
    assert product["id"] in [row["id"] for row in list_products(conn, category_id)]


def test_add_product_flow(conn):
    seed_demo_catalogue(conn)
    state = make_state()
    callback = FakeCallback("admin:add", user=FakeUser(111))
    invoke(ad.add_product, callback=callback, state=state)

    title = FakeMessage("Фокачча", user=FakeUser(111))
    invoke(ad.add_title, message=title, state=state)
    price = FakeMessage("349", user=FakeUser(111))
    invoke(ad.add_price, message=price, state=state, conn=conn)
    assert "Категория" in price.last_text

    category_id = list_categories(conn)[0]["id"]
    pick = FakeCallback(f"admin:cat:{category_id}", user=FakeUser(111))
    invoke(ad.add_category, callback=pick, state=state, conn=conn)

    titles = [row["title"] for row in list_products(conn, category_id)]
    assert "Фокачча" in titles
    assert "добавлен" in pick.message.last_text


def test_add_product_rejects_a_bad_price(conn):
    seed_demo_catalogue(conn)
    state = make_state()
    message = FakeMessage("дорого", user=FakeUser(111))
    invoke(ad.add_price, message=message, state=state, conn=conn)
    assert "Не понял цену" in message.last_text


def test_catalog_ignores_deactivated_products(conn):
    seed_demo_catalogue(conn)
    category_id = list_categories(conn)[0]["id"]
    product = list_products(conn, category_id)[0]
    repo.set_product_active(conn, product["id"], False)
    card = FakeCallback(f"product:{product['id']}")
    invoke(show_product, callback=card, state=make_state(), conn=conn)
    assert card.alerts and card.alerts[0][1] is True
