from bot.db import repo
from bot.db.demo import seed_demo_catalogue
from bot.db.repo import list_categories, list_products
from bot.handlers import admin as ad

from fakes import FakeCallback, FakeMessage, FakeUser, buttons, invoke, make_config, make_state

ADMIN = FakeUser(111)


def make_order(conn, user_id=7, delivery_type="delivery", fee=15000):
    product = list_products(conn, list_categories(conn)[0]["id"])[0]
    repo.upsert_user(conn, user_id, "milat", "Милат")
    order_id = repo.create_order(
        conn,
        user_id,
        "Милат",
        "+79123456789",
        "Домофон 12",
        [{"id": product["id"], "title": product["title"], "price_kop": product["price_kop"], "qty": 2}],
        delivery_type=delivery_type,
        address="ул. Ленина 1" if delivery_type == "delivery" else "",
        delivery_fee_kop=fee,
    )
    return order_id, product


def test_order_card_shows_delivery_and_address(conn):
    seed_demo_catalogue(conn)
    order_id, _ = make_order(conn)
    callback = FakeCallback(f"admin:order:{order_id}", user=ADMIN)
    invoke(ad.show_order, callback=callback, conn=conn)
    text = callback.message.last_text
    assert "доставка" in text
    assert "ул. Ленина 1" in text
    assert "150 ₽" in text


def test_queue_filters_by_status(conn):
    seed_demo_catalogue(conn)
    first, _ = make_order(conn)
    second, _ = make_order(conn)
    repo.set_status(conn, first, "accepted")

    new_only = FakeCallback("admin:queue:new", user=ADMIN)
    invoke(ad.filter_queue, callback=new_only, conn=conn)
    labels = [b.callback_data for b in buttons(new_only.message.last_markup)]
    assert f"admin:order:{second}" in labels
    assert f"admin:order:{first}" not in labels

    accepted = FakeCallback("admin:queue:accepted", user=ADMIN)
    invoke(ad.filter_queue, callback=accepted, conn=conn)
    labels = [b.callback_data for b in buttons(accepted.message.last_markup)]
    assert f"admin:order:{first}" in labels

    everything = FakeCallback("admin:queue:all", user=ADMIN)
    invoke(ad.filter_queue, callback=everything, conn=conn)
    labels = [b.callback_data for b in buttons(everything.message.last_markup)]
    assert {f"admin:order:{first}", f"admin:order:{second}"} <= set(labels)


def test_today_stats_counts_orders_and_done_revenue(conn):
    seed_demo_catalogue(conn)
    first, product = make_order(conn, delivery_type="pickup", fee=0)
    make_order(conn)
    repo.set_status(conn, first, "accepted")
    repo.set_status(conn, first, "ready")
    repo.set_status(conn, first, "done")

    callback = FakeCallback("admin:stats", user=ADMIN)
    invoke(ad.show_stats, callback=callback, conn=conn, config=make_config())
    text = callback.message.last_text
    assert "Заказов: 2" in text
    assert "Выручка" in text
    prices = [segment for segment in text.split("\n") if "Выручка" in segment]
    # заказ «done» был на 2 позиции: 459 ₽ * 2 = 918 ₽
    assert prices and "918 ₽" in prices[0]


def test_price_edit(conn):
    seed_demo_catalogue(conn)
    product = list_products(conn, list_categories(conn)[0]["id"])[0]
    state = make_state()
    invoke(ad.ask_price, callback=FakeCallback(f"admin:price:{product['id']}", user=ADMIN), state=state)
    message = FakeMessage("999,50", user=ADMIN)
    invoke(ad.save_price, message=message, state=state, conn=conn)
    assert repo.get_product_any(conn, product["id"])["price_kop"] == 99950
    assert "Сохранено" in message.last_text


def test_bad_price_keeps_the_form(conn):
    seed_demo_catalogue(conn)
    product = list_products(conn, list_categories(conn)[0]["id"])[0]
    state = make_state()
    invoke(ad.ask_price, callback=FakeCallback(f"admin:price:{product['id']}", user=ADMIN), state=state)
    message = FakeMessage("дорого", user=ADMIN)
    invoke(ad.save_price, message=message, state=state, conn=conn)
    assert "Не понял значение" in message.last_text
    assert repo.get_product_any(conn, product["id"])["price_kop"] == product["price_kop"]


def test_description_edit(conn):
    seed_demo_catalogue(conn)
    product = list_products(conn, list_categories(conn)[0]["id"])[0]
    state = make_state()
    invoke(ad.ask_description, callback=FakeCallback(f"admin:desc:{product['id']}", user=ADMIN), state=state)
    invoke(ad.save_description, message=FakeMessage("Острая, с халапеньо", user=ADMIN), state=state, conn=conn)
    assert repo.get_product_any(conn, product["id"])["description"] == "Острая, с халапеньо"


def test_category_move(conn):
    seed_demo_catalogue(conn)
    categories = list_categories(conn)
    product = list_products(conn, categories[0]["id"])[0]
    target = categories[1]["id"]
    invoke(
        ad.move_category,
        callback=FakeCallback(f"admin:movecat:{product['id']}:{target}", user=ADMIN),
        conn=conn,
    )
    assert repo.get_product_any(conn, product["id"])["category_id"] == target
    assert product["id"] not in [row["id"] for row in list_products(conn, categories[0]["id"])]


def test_delete_removes_a_product_that_was_never_ordered(conn):
    seed_demo_catalogue(conn)
    product = list_products(conn, list_categories(conn)[0]["id"])[0]
    callback = FakeCallback(f"admin:del:{product['id']}", user=ADMIN)
    invoke(ad.delete_product, callback=callback, conn=conn)
    assert repo.get_product_any(conn, product["id"]) is None
    assert callback.alerts == [("Товар удалён.", False)]


def test_delete_hides_a_product_that_is_in_order_history(conn):
    seed_demo_catalogue(conn)
    order_id, product = make_order(conn)
    callback = FakeCallback(f"admin:del:{product['id']}", user=ADMIN)
    invoke(ad.delete_product, callback=callback, conn=conn)
    stored = repo.get_product_any(conn, product["id"])
    assert stored is not None and stored["is_active"] == 0
    assert callback.alerts and "скрыт" in callback.alerts[0][0]
    assert repo.get_order_items(conn, order_id)[0]["title_snapshot"] == product["title"]


def test_missing_product_in_edit_does_not_crash(conn):
    seed_demo_catalogue(conn)
    callback = FakeCallback("admin:del:999", user=ADMIN)
    invoke(ad.delete_product, callback=callback, conn=conn)
    assert callback.alerts and callback.alerts[0][1] is True
