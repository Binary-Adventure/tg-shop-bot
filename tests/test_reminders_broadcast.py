import asyncio
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

from bot import broadcast, reminders
from bot.db import options, repo
from fakes import FakeBot, forbidden, make_config

NOW = datetime(2026, 12, 11, 12, 0, tzinfo=timezone.utc)


def stamp(delta_hours):
    return (NOW - timedelta(hours=delta_hours)).strftime("%Y-%m-%d %H:%M:%S")


@pytest.fixture()
def shop(conn):
    conn.execute("INSERT INTO categories (title) VALUES ('Пицца')")
    conn.execute("INSERT INTO products (category_id, title, price_kop) VALUES (1, 'Пицца', 50000)")
    for user_id in (7, 8, 9):
        conn.execute("INSERT INTO users (tg_id, first_name) VALUES (?, 'Тест')", (user_id,))
    conn.commit()
    return conn


def cart_of(conn, user_id, hours_ago):
    options.add_to_cart(conn, user_id, 1, "", 2)
    conn.execute("UPDATE cart_items SET updated_at = ? WHERE user_id = ?", (stamp(hours_ago), user_id))
    conn.commit()


def run(coro):
    return asyncio.run(coro)


def test_a_cart_forgotten_for_the_set_time_is_reminded_once(shop):
    cart_of(shop, 7, hours_ago=3)
    config = replace(make_config(), cart_reminder_hours=2)
    bot = FakeBot()
    assert run(reminders.run_once(bot, shop, config, NOW)) == 1
    assert run(reminders.run_once(bot, shop, config, NOW)) == 0
    assert [chat for chat, _ in bot.sent] == [7]
    assert "1000 ₽" in bot.sent[0][1] and "2 шт." in bot.sent[0][1]


def test_a_fresh_cart_and_an_ancient_one_are_left_alone(shop):
    cart_of(shop, 7, hours_ago=1)
    cart_of(shop, 8, hours_ago=24 * 30)
    assert reminders.due_users(shop, 2, NOW) == []


def test_changing_the_cart_after_a_reminder_allows_one_more(shop):
    cart_of(shop, 7, hours_ago=5)
    config = replace(make_config(), cart_reminder_hours=2)
    bot = FakeBot()
    run(reminders.run_once(bot, shop, config, NOW))
    shop.execute("UPDATE cart_items SET reminded_at = ? WHERE user_id = 7", (stamp(4),))
    shop.execute("UPDATE cart_items SET updated_at = ? WHERE user_id = 7", (stamp(3),))
    shop.commit()
    assert reminders.due_users(shop, 2, NOW) == [7]


def test_reminders_are_off_by_default(shop):
    cart_of(shop, 7, hours_ago=3)
    assert run(reminders.run_once(FakeBot(), shop, make_config(), NOW)) == 0


def test_a_blocked_customer_does_not_stop_the_others(shop):
    cart_of(shop, 7, hours_ago=3)
    cart_of(shop, 8, hours_ago=3)
    config = replace(make_config(), cart_reminder_hours=2)
    bot = FakeBot(fail={7: forbidden()})
    assert run(reminders.run_once(bot, shop, config, NOW)) == 1
    assert [chat for chat, _ in bot.sent] == [8]


def test_broadcast_reaches_everyone_counts_failures_and_is_recorded(shop):
    bot = FakeBot(fail={8: forbidden()})
    sent, failed = run(broadcast.send_all(bot, shop, "  Скидка 10% на всё  ", delay=0))
    assert (sent, failed) == (2, 1)
    assert sorted(chat for chat, _ in bot.sent) == [7, 9]
    row = shop.execute("SELECT text, status, sent, failed FROM broadcasts").fetchone()
    assert tuple(row) == ("Скидка 10% на всё", "done", 2, 1)


def test_empty_broadcast_is_refused_and_nothing_is_recorded(shop):
    with pytest.raises(ValueError):
        run(broadcast.send_all(FakeBot(), shop, "   ", delay=0))
    assert shop.execute("SELECT count(*) FROM broadcasts").fetchone()[0] == 0


def test_cart_lines_of_a_hidden_product_do_not_trigger_a_reminder(shop):
    cart_of(shop, 7, hours_ago=3)
    repo.set_product_active(shop, 1, False)
    config = replace(make_config(), cart_reminder_hours=2)
    bot = FakeBot()
    assert run(reminders.run_once(bot, shop, config, NOW)) == 0
    assert bot.sent == []
