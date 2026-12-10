import asyncio


from bot.db import repo
from bot.db.demo import seed_demo_catalogue
from bot.db.repo import list_categories, list_products
from bot.handlers import checkout as co
from bot.handlers.catalog import show_product
from bot.handlers.orders import my_orders

from fakes import (
    FakeBot,
    FakeCallback,
    FakeContact,
    FakeMessage,
    FakeUser,
    invoke,
    make_config,
    make_state,
)


def fill_cart(conn, state, qty=1):
    product = list_products(conn, list_categories(conn)[0]["id"])[0]
    for _ in range(qty):
        invoke(show_product, callback=FakeCallback(f"product:{product['id']}:add"), state=state, conn=conn)
    return product


def test_phone_normalisation():
    assert co.normalise_phone("8 (912) 345-67-89") == "+79123456789"
    assert co.normalise_phone("+7 912 345 67 89") == "+79123456789"
    assert co.normalise_phone("9123456789") == "9123456789"
    assert co.normalise_phone("123") is None
    assert co.normalise_phone("") is None


def test_checkout_walks_through_the_steps(conn):
    seed_demo_catalogue(conn)
    state = make_state()
    product = fill_cart(conn, state)

    callback = FakeCallback("checkout")
    invoke(co.ask_name, callback=callback, state=state, conn=conn)
    assert callback.message.last_text == "Как вас зовут?"

    step = FakeMessage("Милат")
    invoke(co.take_name, message=step, state=state)
    assert "Телефон" in step.last_text

    phone = FakeMessage(contact=FakeContact("+79123456789"))
    invoke(co.take_phone_from_contact, message=phone, state=state)
    assert "Комментарий" in phone.last_text

    comment = FakeMessage("Домофон 12")
    invoke(co.take_comment, message=comment, state=state)
    assert "Проверьте заказ" in comment.last_text
    assert product["title"] in comment.last_text

    bot = FakeBot()
    confirm = FakeCallback("checkout:confirm", message=FakeMessage(), user=FakeUser(7))
    invoke(co.confirm, callback=confirm, state=state, conn=conn, config=make_config(), bot=bot)

    order = repo.get_order(conn, 1)
    assert order["status"] == "new"
    assert order["customer_name"] == "Милат"
    assert order["phone"] == "+79123456789"
    assert order["total_kop"] == product["price_kop"]

    items = repo.get_order_items(conn, 1)
    assert [(row["title_snapshot"], row["qty"]) for row in items] == [(product["title"], 1)]

    assert "Заказ" in confirm.message.last_text
    assert sorted(chat_id for chat_id, _ in bot.sent) == [111, 222]
    assert all(product["title"] in text for _, text in bot.sent)

    # корзина очищена: повторное оформление не создаёт заказ
    again = FakeCallback("checkout", message=FakeMessage())
    invoke(co.ask_name, callback=again, state=state, conn=conn)
    assert again.alerts and again.alerts[0][1] is True


def test_short_name_is_rejected(conn):
    state = make_state()
    step = FakeMessage("М")
    invoke(co.take_name, message=step, state=state)
    assert "Имя слишком короткое" in step.last_text


def test_bad_phone_is_rejected_and_good_one_accepted(conn):
    state = make_state()
    bad = FakeMessage("12345")
    invoke(co.take_phone_from_text, message=bad, state=state)
    assert "Не похоже на номер" in bad.last_text

    good = FakeMessage("8 912 345 67 89")
    invoke(co.take_phone_from_text, message=good, state=state)
    assert "Комментарий" in good.last_text


def test_phone_can_be_skipped(conn):
    state = make_state()
    asyncio.run(state.update_data(checkout_name="Милат"))
    callback = FakeCallback("checkout:skip")
    invoke(co.skip_phone, callback=callback, state=state)
    assert "Комментарий" in callback.message.last_text


def test_cancel_clears_state(conn):
    state = make_state()
    asyncio.run(state.update_data(checkout_name="Милат"))
    callback = FakeCallback("checkout:cancel")
    invoke(co.cancel, callback=callback, state=state)
    assert "отменено" in callback.message.last_text
    assert asyncio.run(state.get_data()) == {}


def test_my_orders_lists_own_orders_only(conn):
    seed_demo_catalogue(conn)
    state = make_state()
    fill_cart(conn, state)
    bot = FakeBot()
    for user_id in (7, 8):
        invoke(co.ask_name, callback=FakeCallback("checkout"), state=state, conn=conn)
        invoke(co.take_name, message=FakeMessage("Милат"), state=state)
        invoke(co.take_phone_from_text, message=FakeMessage("89123456789"), state=state)
        invoke(co.take_comment, message=FakeMessage(""), state=state)
        confirm = FakeCallback("checkout:confirm", message=FakeMessage(), user=FakeUser(user_id))
        invoke(co.confirm, callback=confirm, state=state, conn=conn, config=make_config(), bot=bot)
        fill_cart(conn, state)

    callback = FakeCallback("orders", user=FakeUser(7))
    invoke(my_orders, callback=callback, conn=conn)
    assert "Ваши последние заказы" in callback.message.last_text
    assert callback.message.last_text.count("№") == 1


def test_my_orders_empty_for_new_user(conn):
    callback = FakeCallback("orders", user=FakeUser(999))
    invoke(my_orders, callback=callback, conn=conn)
    assert callback.message.last_text == "Заказов пока нет."
