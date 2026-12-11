import pytest

from bot.db import options, promo, repo


def line(product_id=1, price=45900, qty=1, option_ids="", titles=""):
    return {"id": product_id, "title": "Пицца", "price_kop": price, "qty": qty, "option_ids": option_ids, "options": titles}


@pytest.fixture()
def shop(conn):
    conn.execute("INSERT INTO categories (title) VALUES ('Пицца')")
    conn.execute("INSERT INTO products (category_id, title, price_kop) VALUES (1, 'Пицца', 45900)")
    conn.execute("INSERT INTO users (tg_id, first_name) VALUES (7, 'Тест')")
    conn.commit()
    return conn


def make(conn, **kwargs):
    return repo.create_order(conn, 7, "Имя", "+79123456789", "", [line()], **kwargs)


def test_options_snapshot_is_stored_for_repeat_order(shop):
    group = options.add_group(shop, 1, "Размер", required=True)
    big = options.add_option(shop, group, "40 см", 10000)
    repo.create_order(shop, 7, "Имя", "", "", [line(price=55900, option_ids=str(big), titles="40 см")])
    assert options.last_order_lines(shop, 7) == [{"product_id": 1, "option_ids": str(big), "qty": 1}]


def test_discount_bonus_and_fee_make_the_total_and_the_bonus_is_written_off(shop):
    promo.bonus_add(shop, 7, 5000)
    order_id = make(shop, delivery_fee_kop=15000, discount_kop=4590, bonus_spent_kop=2000)
    assert repo.get_order(shop, order_id)["total_kop"] == 45900 + 15000 - 4590 - 2000
    assert promo.bonus_balance(shop, 7) == 3000


def test_used_up_promo_aborts_the_whole_order(shop):
    promo.create_promo(shop, "ONCE", "fixed", 5000, max_uses=1)
    make(shop, promo_code="once", discount_kop=5000)
    with pytest.raises(ValueError):
        make(shop, promo_code="once", discount_kop=5000)
    assert shop.execute("SELECT count(*) FROM orders").fetchone()[0] == 1


def test_discount_larger_than_goods_is_refused_and_nothing_is_written(shop):
    with pytest.raises(ValueError):
        make(shop, discount_kop=50000)
    assert shop.execute("SELECT count(*) FROM orders").fetchone()[0] == 0


def test_unpaid_online_order_is_hidden_from_the_admin_until_paid(shop):
    order_id = make(shop, payment_method="card")
    assert repo.count_orders(shop, "new") == 0
    assert repo.list_orders_by_status(shop, "new") == []
    assert repo.list_recent_orders(shop) == []
    assert repo.mark_paid(shop, order_id, "charge-1") is True
    assert repo.count_orders(shop, "new") == 1


def test_repeated_successful_payment_is_not_processed_twice(shop):
    order_id = make(shop, payment_method="stars")
    assert repo.mark_paid(shop, order_id, "c1") is True
    assert repo.mark_paid(shop, order_id, "c1") is False


def test_cash_order_is_visible_immediately(shop):
    make(shop)
    assert repo.count_orders(shop, "new") == 1


def test_cancelling_an_unpaid_order_returns_bonus_and_promo_use(shop):
    promo.create_promo(shop, "ONCE", "fixed", 5000, max_uses=1)
    promo.bonus_add(shop, 7, 2000)
    order_id = make(shop, payment_method="card", promo_code="ONCE", discount_kop=5000, bonus_spent_kop=2000)
    assert promo.bonus_balance(shop, 7) == 0
    assert repo.cancel_unpaid(shop, order_id) is True
    assert promo.bonus_balance(shop, 7) == 2000
    assert promo.check_promo(shop, "ONCE", 10000)[1] is None


def test_a_paid_order_cannot_be_cancelled_as_unpaid(shop):
    order_id = make(shop, payment_method="card")
    repo.mark_paid(shop, order_id, "c1")
    assert repo.cancel_unpaid(shop, order_id) is False


def test_expire_unpaid_cancels_only_old_pending_online_orders(shop):
    from datetime import datetime, timedelta, timezone

    stale = make(shop, payment_method="card")
    fresh = make(shop, payment_method="stars")
    cash = make(shop)
    paid = make(shop, payment_method="card")
    repo.mark_paid(shop, paid, "c1")
    shop.execute("UPDATE orders SET created_at = datetime('now', '-2 hours') WHERE id IN (?, ?, ?)", (stale, cash, paid))
    shop.execute("UPDATE orders SET created_at = datetime('now', '-5 minutes') WHERE id = ?", (fresh,))
    shop.commit()
    assert repo.expire_unpaid(shop, minutes=30) == 1
    status = lambda i: repo.get_order(shop, i)["payment_status"]
    assert (status(stale), status(fresh), status(cash), status(paid)) == ("cancelled", "pending", "none", "paid")


def test_expiring_returns_the_promo_use_and_the_bonuses(shop):
    promo.create_promo(shop, "ONCE", "fixed", 5000, max_uses=1)
    promo.bonus_add(shop, 7, 2000)
    order_id = make(shop, payment_method="card", promo_code="ONCE", discount_kop=5000, bonus_spent_kop=2000)
    shop.execute("UPDATE orders SET created_at = datetime('now', '-1 hours') WHERE id = ?", (order_id,))
    shop.commit()
    repo.expire_unpaid(shop, minutes=30)
    assert promo.bonus_balance(shop, 7) == 2000
    assert promo.check_promo(shop, "ONCE", 10000)[1] is None
