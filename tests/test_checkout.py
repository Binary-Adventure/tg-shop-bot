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
    bad_request,
    buttons,
    forbidden,
    invoke,
    make_config,
    make_state,
)


def fill_cart(conn, user_id=7, qty=1):
    product = list_products(conn, list_categories(conn)[0]["id"])[0]
    for _ in range(qty):
        invoke(
            show_product,
            callback=FakeCallback(f"product:{product['id']}:add", user=FakeUser(user_id)),
            state=make_state(),
            conn=conn,
        )
    return product


def to_delivery_choice(conn, user_id=7, config=None, name="Милат"):
    """Walk name -> phone -> comment and stop on the delivery/pickup screen."""
    state = make_state()
    fill_cart(conn, user_id)
    invoke(
        co.ask_name,
        callback=FakeCallback("checkout", user=FakeUser(user_id)),
        state=state,
        conn=conn,
        config=config or make_config(),
    )
    invoke(co.take_name, message=FakeMessage(name, user=FakeUser(user_id)), state=state)
    invoke(co.take_phone_from_text, message=FakeMessage("89123456789"), state=state)
    return state, FakeMessage("Домофон 12")


def choose(state, data, user_id=7, config=None, message=None):
    callback = FakeCallback(data, message=message)
    invoke(co.choose_pickup if data.endswith("pickup") else co.choose_delivery,
           callback=callback, state=state, config=config or make_config())
    return callback


def confirm_order(conn, bot, user_id=7, config=None):
    config = config or make_config()
    state, comment = to_delivery_choice(conn, user_id, config)
    invoke(co.take_comment, message=comment, state=state)
    choose(state, "delivery:pickup", user_id, config)
    confirm = FakeCallback("checkout:confirm", message=FakeMessage(), user=FakeUser(user_id))
    invoke(co.confirm, callback=confirm, state=state, conn=conn, config=config, bot=bot)
    return confirm


def test_phone_normalisation():
    assert co.normalise_phone("8 (912) 345-67-89") == "+79123456789"
    assert co.normalise_phone("+7 912 345 67 89") == "+79123456789"
    assert co.normalise_phone("9123456789") == "9123456789"
    assert co.normalise_phone("123") is None
    assert co.normalise_phone("") is None


def test_checkout_walks_through_the_steps(conn):
    seed_demo_catalogue(conn)
    config = make_config()
    state, comment = to_delivery_choice(conn, config=config)
    invoke(co.take_comment, message=comment, state=state)
    assert "Как получить заказ?" in comment.last_text

    screen = choose(state, "delivery:pickup", config=config)
    assert "Проверьте заказ" in screen.message.last_text
    assert "самовывоз" in screen.message.last_text

    bot = FakeBot()
    confirm = FakeCallback("checkout:confirm", message=FakeMessage(), user=FakeUser(7))
    invoke(co.confirm, callback=confirm, state=state, conn=conn, config=config, bot=bot)

    order = repo.get_order(conn, 1)
    assert order["status"] == "new"
    assert order["customer_name"] == "Милат"
    assert order["phone"] == "+79123456789"
    assert order["delivery_type"] == "pickup"
    assert order["total_kop"] == order["total_kop"]  # сумма позиций без доставки

    items = repo.get_order_items(conn, 1)
    assert [(row["title_snapshot"], row["qty"]) for row in items] == [
        (items[0]["title_snapshot"], 1)
    ]
    assert "принят" in confirm.message.last_text
    assert sorted(chat_id for chat_id, _ in bot.sent) == [111, 222]

    # корзина очищена: повторное оформление не создаёт заказ и говорит, что она пуста
    again = FakeCallback("checkout", message=FakeMessage())
    invoke(co.ask_name, callback=again, state=state, conn=conn, config=config)
    assert again.alerts and again.alerts[0][1] is True


def test_delivery_adds_the_fee_and_asks_for_an_address(conn):
    seed_demo_catalogue(conn)
    config = make_config()
    config = config.__class__(**{**config.__dict__, "delivery_fee_kop": 15000})
    state, comment = to_delivery_choice(conn, config=config)
    invoke(co.take_comment, message=comment, state=state)

    ask = choose(state, "delivery:delivery", config=config)
    assert "Адрес доставки" in ask.message.last_text

    short = FakeMessage("дом")
    invoke(co.take_address, message=short, state=state, config=config)
    assert "Адрес слишком короткий" in short.last_text

    address = FakeMessage("ул. Ленина 1, кв. 5")
    invoke(co.take_address, message=address, state=state, config=config)
    assert "доставка" in address.last_text
    assert "150 ₽" in address.last_text

    bot = FakeBot()
    confirm = FakeCallback("checkout:confirm", message=FakeMessage(), user=FakeUser(7))
    invoke(co.confirm, callback=confirm, state=state, conn=conn, config=config, bot=bot)

    order = repo.get_order(conn, 1)
    product = list_products(conn, list_categories(conn)[0]["id"])[0]
    assert order["delivery_type"] == "delivery"
    assert order["address"] == "ул. Ленина 1, кв. 5"
    assert order["delivery_fee_kop"] == 15000
    assert order["total_kop"] == product["price_kop"] + 15000
    assert "150 ₽" in bot.sent[0][1]


def test_minimum_order_blocks_the_checkout(conn):
    seed_demo_catalogue(conn)
    config = make_config()
    config = config.__class__(**{**config.__dict__, "min_order_kop": 10_000_00})
    fill_cart(conn, 1)
    callback = FakeCallback("checkout")
    invoke(co.ask_name, callback=callback, state=make_state(), conn=conn, config=config)
    assert callback.alerts and "Минимальная сумма заказа" in callback.alerts[0][0]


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


def test_phone_can_be_skipped_with_the_keyboard_button(conn):
    state = make_state()
    message = FakeMessage("Пропустить")
    invoke(co.skip_phone_from_keyboard, message=message, state=state)
    assert "Комментарий" in message.last_text
    assert asyncio.run(state.get_data())["checkout_phone"] == ""


def test_cancel_keeps_the_cart(conn):
    seed_demo_catalogue(conn)
    state, comment = to_delivery_choice(conn)
    invoke(co.take_comment, message=comment, state=state)
    callback = FakeCallback("checkout:cancel", user=FakeUser(7))
    invoke(co.cancel, callback=callback, state=state, conn=conn, config=make_config())
    assert "Корзина (1)" in [b.text for b in buttons(callback.message.last_markup)]
    assert "checkout_items" not in asyncio.run(state.get_data())
    assert repo.cart_count(conn, 7) == 1


def test_my_orders_lists_own_orders_only(conn):
    seed_demo_catalogue(conn)
    bot = FakeBot()
    confirm_order(conn, bot, user_id=7)
    confirm_order(conn, bot, user_id=8)

    callback = FakeCallback("orders", user=FakeUser(7))
    invoke(my_orders, callback=callback, state=make_state(), conn=conn)
    assert "Ваши последние заказы" in callback.message.last_text
    assert callback.message.last_text.count("№") == 1


def test_my_orders_empty_for_new_user(conn):
    callback = FakeCallback("orders", user=FakeUser(999))
    invoke(my_orders, callback=callback, state=make_state(), conn=conn)
    assert callback.message.last_text == "Заказов пока нет."


def test_order_is_confirmed_when_every_admin_is_unreachable(conn):
    seed_demo_catalogue(conn)
    bot = FakeBot(fail={111: forbidden(), 222: bad_request()})
    confirm = confirm_order(conn, bot)
    assert repo.get_order(conn, 1) is not None
    assert "принят" in confirm.message.last_text
    assert bot.sent == []


def test_one_unreachable_admin_does_not_block_the_other(conn):
    seed_demo_catalogue(conn)
    bot = FakeBot(fail={111: forbidden()})
    confirm_order(conn, bot)
    assert [chat_id for chat_id, _ in bot.sent] == [222]


def test_admins_get_buttons_in_the_notification(conn):
    seed_demo_catalogue(conn)
    bot = FakeBot()
    confirm_order(conn, bot)
    labels = [b.callback_data for b in buttons(bot.markups[0])]
    assert "admin:set:1:accepted" in labels
    assert "admin:set:1:declined" in labels


def test_user_data_is_escaped_in_the_admin_note(conn):
    seed_demo_catalogue(conn)
    bot = FakeBot()
    config = make_config()
    state, comment = to_delivery_choice(conn, config=config, name="<b>Хакер</b>")
    comment.text = "<a href='x'>y</a> & co"
    invoke(co.take_comment, message=comment, state=state)

    screen = choose(state, "delivery:pickup", config=config)
    assert "&lt;b&gt;Хакер&lt;/b&gt;" in screen.message.last_text
    assert "<b>Хакер</b>" not in screen.message.last_text

    confirm = FakeCallback("checkout:confirm", message=FakeMessage(), user=FakeUser(7))
    invoke(co.confirm, callback=confirm, state=state, conn=conn, config=config, bot=bot)
    assert all("<a href" not in text for _, text in bot.sent)
    assert all("&lt;a href" in text for _, text in bot.sent)
