import pytest

from bot.db import options, repo
from bot.handlers.cart import change_cart, show_cart
from bot.handlers.catalog import pick_options, show_product, toggle_favorite
from fakes import FakeCallback, FakeUser, buttons, invoke, make_state


@pytest.fixture()
def pizza(conn):
    conn.execute("INSERT INTO categories (title) VALUES ('Пицца')")
    conn.execute("INSERT INTO products (category_id, title, price_kop) VALUES (1, 'Пепперони', 50000)")
    conn.commit()
    size = options.add_group(conn, 1, "Размер", required=True)
    small = options.add_option(conn, size, "30 см")
    big = options.add_option(conn, size, "40 см", 10000)
    extra = options.add_group(conn, 1, "Добавки", kind="multi")
    cheese = options.add_option(conn, extra, "Сыр", 5000)
    return {"small": small, "big": big, "cheese": cheese}


def press(conn, data, user=1):
    callback = FakeCallback(data, user=FakeUser(user))
    handler = pick_options if data.startswith("pick:") else show_product
    invoke(handler, callback=callback, state=make_state(), conn=conn)
    return callback


def test_product_with_options_opens_the_picker_instead_of_adding(conn, pizza):
    callback = press(conn, "product:1:add")
    assert options.cart_lines(conn, 1) == []
    assert "Размер: выберите" in callback.message.last_text
    assert "500 ₽" in callback.message.last_text


def test_single_group_keeps_one_choice_and_the_price_follows(conn, pizza):
    callback = press(conn, f"pick:1::{pizza['small']}")
    callback = press(conn, f"pick:1:{pizza['small']}:{pizza['big']}")
    assert "40 см" in callback.message.last_text and "30 см" not in callback.message.last_text
    assert "600 ₽" in callback.message.last_text


def test_done_without_a_required_choice_is_refused(conn, pizza):
    callback = press(conn, "pick:1::done")
    assert callback.alerts == [("Выберите обязательные варианты.", True)]
    assert options.cart_lines(conn, 1) == []


def test_done_adds_one_line_with_the_options_price(conn, pizza):
    selected = f"{pizza['big']},{pizza['cheese']}"
    press(conn, f"pick:1:{selected}:done")
    (line,) = options.cart_lines(conn, 1)
    assert line["unit_kop"] == 65000 and line["options"] == "40 см, Сыр"


def test_forged_option_of_another_product_is_ignored(conn, pizza):
    conn.execute("INSERT INTO products (category_id, title, price_kop) VALUES (1, 'Кола', 10000)")
    conn.commit()
    press(conn, f"pick:2:{pizza['big']}:done")
    (line,) = options.cart_lines(conn, 1)
    assert line["title"] == "Кола" and line["option_ids"] == "" and line["unit_kop"] == 10000


def test_cart_shows_options_and_plus_minus_work_per_line(conn, pizza):
    press(conn, f"pick:1:{pizza['small']}:done")
    press(conn, f"pick:1:{pizza['big']}:done")
    screen = FakeCallback("cart", user=FakeUser(1))
    invoke(show_cart, callback=screen, state=make_state(), conn=conn)
    assert "Пепперони (30 см)" in screen.message.last_text and "Пепперони (40 см)" in screen.message.last_text
    line_id = options.cart_lines(conn, 1)[0]["line_id"]
    invoke(change_cart, callback=FakeCallback(f"cart:inc:{line_id}", user=FakeUser(1)), state=make_state(), conn=conn)
    assert options.cart_lines(conn, 1)[0]["qty"] == 2


def test_someone_elses_cart_line_cannot_be_changed(conn, pizza):
    press(conn, f"pick:1:{pizza['small']}:done", user=1)
    line_id = options.cart_lines(conn, 1)[0]["line_id"]
    invoke(change_cart, callback=FakeCallback(f"cart:del:{line_id}", user=FakeUser(2)), state=make_state(), conn=conn)
    assert len(options.cart_lines(conn, 1)) == 1


def test_favorite_toggle_flips_the_button(conn, pizza):
    callback = FakeCallback("fav:1", user=FakeUser(1))
    invoke(toggle_favorite, callback=callback, conn=conn)
    assert callback.alerts == [("Добавлено в избранное", False)]
    assert "★ В избранном" in [b.text for b in buttons(callback.message.last_markup)]
    callback = FakeCallback("fav:1", user=FakeUser(1))
    invoke(toggle_favorite, callback=callback, conn=conn)
    assert "☆ В избранное" in [b.text for b in buttons(callback.message.last_markup)]
