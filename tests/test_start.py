import asyncio

from bot.handlers.start import back_to_menu, start

from fakes import (
    FakeBot,
    FakeCallback,
    FakeMessage,
    FakeUser,
    buttons,
    forbidden,
    invoke,
    make_config,
    make_state,
)


def run_start(message, conn, bot=None):
    invoke(
        start, message=message, state=make_state(), conn=conn, config=make_config(), bot=bot or FakeBot()
    )


def test_start_greets_with_shop_name(conn):
    message = FakeMessage()
    run_start(message, conn)
    assert "Пиццерия" in message.last_text


def test_start_shows_the_menu_without_bonus_or_webapp_by_default(conn):
    message = FakeMessage()
    run_start(message, conn)
    labels = [button.callback_data for button in buttons(message.last_markup)]
    assert labels == ["catalog", "search", "favorites", "cart", "orders"]


def test_menu_adds_the_webapp_and_bonus_buttons_when_the_shop_has_them():
    from bot.keyboards.menu import main_menu

    markup = buttons(main_menu(0, "https://shop.example", bonus=True))
    assert markup[0].web_app.url == "https://shop.example"
    assert markup[-1].callback_data == "bonus"


def test_start_remembers_the_visitor(conn):
    message = FakeMessage(user=FakeUser(555, "vasya", "Вася"))
    run_start(message, conn)
    rows = conn.execute("SELECT tg_id, username FROM users WHERE tg_id = 555").fetchall()
    assert [(row["tg_id"], row["username"]) for row in rows] == [(555, "vasya")]


def test_start_gives_an_admin_the_admin_command_menu(conn):
    bot = FakeBot()
    run_start(FakeMessage(user=FakeUser(111)), conn, bot)
    assert [names for names, _ in bot.commands] == [["start", "admin"]]


def test_start_does_not_touch_the_menu_of_a_customer(conn):
    bot = FakeBot()
    run_start(FakeMessage(user=FakeUser(555)), conn, bot)
    assert bot.commands == []


def test_start_survives_a_refused_command_menu(conn):
    message = FakeMessage(user=FakeUser(111))
    run_start(message, conn, FakeBot(fail={111: forbidden()}))
    assert "Пиццерия" in message.last_text


def test_menu_shows_cart_count(conn):
    from bot.db import repo
    from bot.db.demo import seed_demo_catalogue
    from bot.db.repo import list_categories, list_products

    seed_demo_catalogue(conn)
    callback = FakeCallback("menu")
    state = make_state()
    product = list_products(conn, list_categories(conn)[0]["id"])[0]
    repo.set_cart_qty(conn, callback.from_user.id, product["id"], 2)
    invoke(back_to_menu, callback=callback, state=state, conn=conn, config=make_config())
    labels = [button.text for button in buttons(callback.message.last_markup)]
    assert "Корзина (2)" in labels
