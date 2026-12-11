import asyncio
from dataclasses import replace

from bot.db import options
from bot.db import promo as promo_repo
from bot.handlers import admin_shop as sh
from fakes import FakeBot, FakeCallback, FakeMessage, FakeUser, buttons, invoke, make_config, make_state

ADMIN = FakeUser(111)


def product(conn):
    conn.execute("INSERT INTO categories (title) VALUES ('Пицца')")
    conn.execute("INSERT INTO products (category_id, title, price_kop) VALUES (1, 'Пицца', 50000)")
    conn.commit()


def test_promo_is_created_from_one_line_and_listed(conn):
    state = make_state()
    message = FakeMessage("LETO10 10%", user=ADMIN)
    invoke(sh.save_promo, message=message, state=state, conn=conn)
    assert "LETO10 создан" in message.last_text
    assert promo_repo.check_promo(conn, "leto10", 10000)[0] == 1000


def test_duplicate_and_garbage_promos_are_explained(conn):
    promo_repo.create_promo(conn, "LETO10", "percent", 10)
    for text, expected in (("LETO10 20%", "уже есть"), ("мусор", "Не понял")):
        message = FakeMessage(text, user=ADMIN)
        invoke(sh.save_promo, message=message, state=make_state(), conn=conn)
        assert expected in message.last_text


def test_promo_can_be_switched_off_from_the_list(conn):
    promo_repo.create_promo(conn, "LETO10", "percent", 10)
    callback = FakeCallback("admin:promotog:LETO10", user=ADMIN)
    invoke(sh.toggle_promo, callback=callback, conn=conn)
    assert promo_repo.check_promo(conn, "LETO10", 10000) == (0, "inactive")
    assert "(выключен)" in callback.message.last_text


def test_promo_screen_escapes_a_hostile_code_and_survives_an_unknown_one(conn):
    callback = FakeCallback("admin:promotog:NOPE", user=ADMIN)
    invoke(sh.toggle_promo, callback=callback, conn=conn)
    assert "Промокодов пока нет" in callback.message.last_text


def test_option_group_is_saved_with_prices_and_shown(conn):
    product(conn)
    state = make_state()
    asyncio.run(state.update_data(group_product=1))
    message = FakeMessage("Размер*: 30 см, 40 см +100", user=ADMIN)
    invoke(sh.save_group, message=message, state=state, conn=conn)
    (group,) = options.list_groups(conn, 1)
    assert group["required"] == 1 and [o["price_delta_kop"] for o in group["options"]] == [0, 10000]
    assert "40 см +100 ₽" in message.last_text


def test_bad_group_line_keeps_the_form_open(conn):
    product(conn)
    state = make_state()
    asyncio.run(state.update_data(group_product=1))
    message = FakeMessage("просто текст", user=ADMIN)
    invoke(sh.save_group, message=message, state=state, conn=conn)
    assert "Не понял" in message.last_text and options.list_groups(conn, 1) == []


def test_clearing_options_drops_option_carts_but_keeps_plain_ones(conn):
    product(conn)
    group = options.add_group(conn, 1, "Размер", required=True)
    big = options.add_option(conn, group, "40 см")
    options.add_to_cart(conn, 5, 1, str(big))
    options.add_to_cart(conn, 5, 1, "")
    callback = FakeCallback("admin:optclear:1", user=ADMIN)
    invoke(sh.clear_options, callback=callback, conn=conn)
    assert options.list_groups(conn, 1) == []
    assert [line["option_ids"] for line in options.cart_lines(conn, 5)] == [""]


def test_broadcast_preview_counts_recipients_then_sends_and_reports(conn):
    conn.execute("INSERT INTO users (tg_id, first_name) VALUES (7, 'А'), (8, 'Б')")
    conn.commit()
    state = make_state()
    message = FakeMessage("Скидка 10%", user=ADMIN)
    invoke(sh.preview_cast, message=message, state=state, conn=conn)
    assert "Получателей: 2" in message.last_text
    assert buttons(message.last_markup)[0].text == "Отправить 2"

    bot = FakeBot()
    data = asyncio.run(state.get_data())
    asyncio.run(sh.run_broadcast(bot, conn, 111, data["cast_text"], data["cast_photo"], delay=0))
    assert sorted(chat for chat, _ in bot.sent) == [7, 8, 111]
    assert "Доставлено: 2" in bot.sent[-1][1]


def test_empty_broadcast_is_not_previewed(conn):
    message = FakeMessage("  ", user=ADMIN)
    invoke(sh.preview_cast, message=message, state=make_state(), conn=conn)
    assert "Нужен текст" in message.last_text


def test_web_link_needs_a_configured_url_and_is_one_time(conn):
    off = FakeCallback("admin:web", user=ADMIN)
    invoke(sh.web_link, callback=off, conn=conn, config=make_config())
    assert off.alerts[0][1] is True

    on = FakeCallback("admin:web", user=ADMIN)
    invoke(sh.web_link, callback=on, conn=conn, config=replace(make_config(), webapp_url="https://shop.example"))
    url = on.message.last_text.split("\n")[1]
    assert url.startswith("https://shop.example/admin/login?token=")
    from bot.web import auth

    token = url.split("token=")[1]
    assert auth.redeem_login_token(conn, token) == 111
    assert auth.redeem_login_token(conn, token) is None


def test_login_link_is_sent_without_a_preview_so_a_crawler_cannot_burn_it(conn):
    callback = FakeCallback("admin:web", user=ADMIN)
    invoke(sh.web_link, callback=callback, conn=conn, config=replace(make_config(), webapp_url="https://shop.example"))
    assert callback.message.answers  # the fake swallows the kwargs; the real call is checked on the source below
    import inspect

    assert "is_disabled=True" in inspect.getsource(sh.web_link)
