from datetime import datetime, timezone

import pytest

from bot.db import promo

NOW = datetime(2026, 12, 10, 12, 0, tzinfo=timezone.utc)


def test_percent_rounds_down_and_fixed_is_capped_by_the_goods(conn):
    promo.create_promo(conn, "ten", "percent", 10)
    promo.create_promo(conn, "big", "fixed", 100000)
    assert promo.check_promo(conn, "TEN", 45905, NOW) == (4590, None)
    assert promo.check_promo(conn, "big", 45900, NOW) == (45900, None)


def test_code_is_case_and_space_insensitive(conn):
    promo.create_promo(conn, " Pizza 10 ", "percent", 10)
    assert promo.check_promo(conn, "pizza10", 10000, NOW)[1] is None


def test_refusal_reasons(conn):
    promo.create_promo(conn, "OLD", "percent", 10, expires_at="2026-01-01 00:00:00")
    promo.create_promo(conn, "BIG", "percent", 10, min_order_kop=100000)
    promo.create_promo(conn, "OFF", "percent", 10)
    promo.set_promo_active(conn, "off", False)
    assert promo.check_promo(conn, "nope", 10000, NOW) == (0, "unknown")
    assert promo.check_promo(conn, "OLD", 10000, NOW) == (0, "expired")
    assert promo.check_promo(conn, "BIG", 10000, NOW) == (0, "too_small")
    assert promo.check_promo(conn, "OFF", 10000, NOW) == (0, "inactive")


def test_percent_outside_range_is_refused(conn):
    for bad in (0, 101):
        with pytest.raises(ValueError):
            promo.create_promo(conn, "X", "percent", bad)


def test_usage_limit_is_enforced_by_consume(conn):
    promo.create_promo(conn, "ONCE", "fixed", 5000, max_uses=1)
    assert promo.consume_promo(conn, "once") is True
    assert promo.consume_promo(conn, "once") is False
    assert promo.check_promo(conn, "ONCE", 10000, NOW) == (0, "used_up")


def test_unlimited_promo_keeps_counting(conn):
    promo.create_promo(conn, "ALWAYS", "fixed", 5000)
    assert promo.consume_promo(conn, "ALWAYS") and promo.consume_promo(conn, "ALWAYS")
    assert promo.list_promos(conn)[0]["used_count"] == 2


def test_bonus_balance_is_the_sum_of_the_ledger(conn):
    promo.bonus_add(conn, 1, 5000, reason="accrual")
    promo.bonus_add(conn, 1, -2000, reason="spent")
    promo.bonus_add(conn, 2, 999)
    assert promo.bonus_balance(conn, 1) == 3000
    assert promo.bonus_balance(conn, 3) == 0


def test_bonus_spend_is_limited_by_balance_and_by_share(conn):
    assert promo.max_bonus_spend(100000, 10000) == 5000
    assert promo.max_bonus_spend(300, 10000) == 300
    assert promo.max_bonus_spend(0, 10000) == 0


def test_accrual_rounds_down():
    assert promo.accrual(45999, 5) == 2299
    assert promo.accrual(10, 5) == 0


def test_price_order_adds_fee_and_subtracts_discounts():
    assert promo.price_order(50000, 15000, 5000, 2000) == 58000


def test_price_order_refuses_a_discount_larger_than_the_goods():
    with pytest.raises(ValueError):
        promo.price_order(10000, 0, 8000, 3000)
    assert promo.price_order(10000, 0, 5000, 5000) == 0
