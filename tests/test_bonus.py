from dataclasses import replace

from bot.db import options, repo
from bot.db import promo as promo_repo
from bot.handlers import admin as ad
from bot.handlers.browse import show_bonus
from bot.handlers.orders import repeat_order
from fakes import FakeBot, FakeCallback, FakeUser, invoke, make_config

ADMIN = FakeUser(111)


def shop_with_order(conn, status="ready", fee=0):
    conn.execute("INSERT INTO categories (title) VALUES ('Пицца')")
    conn.execute("INSERT INTO products (category_id, title, price_kop) VALUES (1, 'Пицца', 50000)")
    conn.execute("INSERT INTO users (tg_id, first_name) VALUES (7, 'Тест')")
    conn.commit()
    order_id = repo.create_order(
        conn, 7, "Имя", "", "", [{"id": 1, "title": "Пицца", "price_kop": 50000, "qty": 2}], delivery_fee_kop=fee
    )
    repo.set_status(conn, order_id, status)
    return order_id


def hand_out(conn, order_id, config, bot=None):
    bot = bot or FakeBot()
    callback = FakeCallback(f"admin:set:{order_id}:done", user=ADMIN)
    invoke(ad.change_status, callback=callback, conn=conn, config=config, bot=bot)
    return bot


def test_handing_out_an_order_accrues_cashback_on_the_goods_not_the_delivery(conn):
    order_id = shop_with_order(conn, fee=15000)
    bot = hand_out(conn, order_id, replace(make_config(), bonus_percent=5))
    assert promo_repo.bonus_balance(conn, 7) == 5000  # 5% of 1000 rub, delivery excluded
    assert "Начислено бонусов: 50 ₽" in bot.sent[0][1]


def test_no_bonus_when_the_shop_pays_none(conn):
    order_id = shop_with_order(conn)
    bot = hand_out(conn, order_id, make_config())
    assert promo_repo.bonus_balance(conn, 7) == 0
    assert "бонус" not in bot.sent[0][1]


def test_bonus_is_never_accrued_twice_for_one_order(conn):
    order_id = shop_with_order(conn)
    config = replace(make_config(), bonus_percent=5)
    hand_out(conn, order_id, config)
    hand_out(conn, order_id, config)  # a stale button after the order is already handed out
    assert promo_repo.bonus_balance(conn, 7) == 5000


def test_bonus_screen_shows_the_balance(conn):
    promo_repo.bonus_add(conn, 7, 12345)
    callback = FakeCallback("bonus", user=FakeUser(7))
    invoke(show_bonus, callback=callback, conn=conn, config=replace(make_config(), bonus_percent=5))
    assert "123,45 ₽" in callback.message.last_text and "5%" in callback.message.last_text


def test_repeat_order_refills_the_cart_and_skips_what_is_gone(conn):
    order_id = shop_with_order(conn)
    conn.execute("INSERT INTO products (category_id, title, price_kop) VALUES (1, 'Кола', 10000)")
    conn.execute(
        "INSERT INTO order_items (order_id, product_id, title_snapshot, price_kop_snapshot, qty)"
        " VALUES (?, 2, 'Кола', 10000, 1)",
        (order_id,),
    )
    conn.execute("UPDATE products SET in_stock = 0 WHERE id = 2")
    conn.commit()
    callback = FakeCallback("repeat", user=FakeUser(7))
    invoke(repeat_order, callback=callback, conn=conn, config=make_config())
    lines = options.cart_lines(conn, 7)
    assert [(line["title"], line["qty"]) for line in lines] == [("Пицца", 2)]
    assert callback.alerts[0][1] is True and "1 поз" in callback.alerts[0][0]


def test_repeat_without_orders_says_so(conn):
    callback = FakeCallback("repeat", user=FakeUser(99))
    invoke(repeat_order, callback=callback, conn=conn, config=make_config())
    assert callback.alerts == [("Заказов пока нет, повторять нечего.", True)]
