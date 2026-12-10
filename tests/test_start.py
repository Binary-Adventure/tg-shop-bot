import asyncio

from bot.handlers.start import back_to_menu, start

from fakes import FakeCallback, FakeMessage, buttons, invoke, make_config, make_state


def test_start_greets_with_shop_name(conn):
    message = FakeMessage()
    invoke(start, message=message, state=make_state(), conn=conn, config=make_config())
    assert "Пиццерия" in message.last_text


def test_start_shows_three_menu_buttons(conn):
    message = FakeMessage()
    invoke(start, message=message, state=make_state(), conn=conn, config=make_config())
    labels = [button.callback_data for button in buttons(message.last_markup)]
    assert labels == ["catalog", "cart", "orders"]


def test_start_remembers_the_visitor(conn):
    message = FakeMessage(user=__import__("fakes").FakeUser(555, "vasya", "Вася"))
    invoke(start, message=message, state=make_state(), conn=conn, config=make_config())
    rows = conn.execute("SELECT tg_id, username FROM users WHERE tg_id = 555").fetchall()
    assert [(row["tg_id"], row["username"]) for row in rows] == [(555, "vasya")]


def test_menu_shows_cart_count(conn):
    from bot import cart

    callback = FakeCallback("menu")
    state = make_state()
    asyncio.run(cart.save(state, {4: 2}))
    invoke(back_to_menu, callback=callback, state=state, config=make_config())
    labels = [button.text for button in buttons(callback.message.last_markup)]
    assert "Корзина (2)" in labels
