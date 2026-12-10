import pytest

from bot.cart import MAX_QTY, add, item_count, remove, set_qty, total_kop
from bot.money import format_price


@pytest.mark.parametrize(
    ("kop", "expected"),
    [(45900, "459 ₽"), (45950, "459,50 ₽"), (5, "0,05 ₽"), (0, "0 ₽")],
)
def test_format_price(kop, expected):
    assert format_price(kop) == expected


def test_add_accumulates_and_clamps():
    cart = {}
    add(cart, 7)
    add(cart, 7)
    assert cart == {7: 2}
    add(cart, 7, 999)
    assert cart[7] == MAX_QTY


def test_set_qty_zero_removes_the_line():
    cart = {7: 3}
    set_qty(cart, 7, 0)
    assert cart == {}


def test_set_qty_clamps_above_maximum():
    assert set_qty({}, 7, 500) == {7: MAX_QTY}


def test_remove_is_safe_for_missing_lines():
    assert remove({1: 2}, 99) == {1: 2}


def test_total_multiplies_and_skips_unknown_products():
    cart = {1: 2, 2: 1, 3: 5}
    prices = {1: 10000, 2: 25050}
    assert total_kop(cart, prices) == 45050
    assert item_count(cart) == 8
