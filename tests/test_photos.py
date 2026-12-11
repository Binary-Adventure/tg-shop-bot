from bot import screen
from bot.db import repo
from bot.db.demo import seed_demo_catalogue
from bot.db.repo import create_product, list_categories, list_products
from bot.handlers import admin as ad
from bot.handlers.catalog import show_product, show_products

from fakes import (
    FakeCallback,
    FakeMessage,
    FakePhoto,
    FakeUser,
    bad_request,
    buttons,
    invoke,
    make_state,
)

ADMIN = FakeUser(111)


class RefusingMessage(FakeMessage):
    """Telegram rejects the file_id (it belongs to another bot, or the file is gone)."""

    async def answer_photo(self, *args, **kwargs):
        raise bad_request()

    async def edit_media(self, *args, **kwargs):
        raise bad_request()


def product_with_photo(conn, description="Томатный соус"):
    seed_demo_catalogue(conn)
    category_id = list_categories(conn)[0]["id"]
    product_id = create_product(conn, category_id, "Фото-пицца", 50000, description)
    repo.set_product_photo(conn, product_id, "FILE_ID")
    return product_id, category_id


def open_card(conn, product_id, message=None):
    callback = FakeCallback(f"product:{product_id}", message=message)
    invoke(show_product, callback=callback, state=make_state(), conn=conn)
    return callback.message


def test_card_without_photo_stays_text(conn):
    seed_demo_catalogue(conn)
    product = list_products(conn, list_categories(conn)[0]["id"])[0]
    message = open_card(conn, product["id"])
    assert message.photos == []
    assert product["title"] in message.last_text


def test_card_with_photo_is_sent_as_photo_with_the_same_buttons(conn):
    product_id, category_id = product_with_photo(conn)
    message = open_card(conn, product_id)
    assert message.photos[-1][0] == "FILE_ID"
    assert "Фото-пицца" in message.photos[-1][1] and "500 ₽" in message.photos[-1][1]
    assert [b.callback_data for b in buttons(message.last_markup)] == [
        f"product:{product_id}:add",
        f"fav:{product_id}",
        f"catalog:{category_id}:0",
    ]
    assert message.deleted is True  # the text screen the button sat on is replaced


def test_photo_card_to_photo_card_is_edited_in_place(conn):
    product_id, _ = product_with_photo(conn)
    message = open_card(conn, product_id, FakeMessage(photo=[FakePhoto("OLD")]))
    assert message.photos[-1][0] == "FILE_ID"
    assert message.deleted is False


def test_back_from_a_photo_card_replaces_it_with_the_text_list(conn):
    product_id, category_id = product_with_photo(conn)
    message = FakeMessage(photo=[FakePhoto("FILE_ID")])
    callback = FakeCallback(f"catalog:{category_id}:0", message=message)
    invoke(show_products, callback=callback, conn=conn)
    assert message.deleted is True
    assert message.photos == []
    assert "Фото-пицца" in [b.text for b in buttons(message.last_markup)]


def test_long_description_is_cut_to_the_caption_limit(conn):
    product_id, _ = product_with_photo(conn, "а" * 3000)
    caption = open_card(conn, product_id).photos[-1][1]
    assert len(caption) <= screen.CAPTION_LIMIT
    assert "…" in caption and "Цена: <b>500 ₽</b>" in caption


def test_cut_never_splits_an_html_entity(conn):
    product_id, _ = product_with_photo(conn, "&" * 1500)
    caption = open_card(conn, product_id).photos[-1][1]
    assert len(caption) <= screen.CAPTION_LIMIT
    assert "&" not in caption.replace("&amp;", "")


def test_short_caption_is_left_alone():
    assert screen.fit_caption(lambda description: f"<b>x</b>{description}", "abc") == "<b>x</b>abc"


def test_long_description_is_not_cut_without_a_photo(conn):
    seed_demo_catalogue(conn)
    category_id = list_categories(conn)[0]["id"]
    product_id = create_product(conn, category_id, "Без фото", 100, "б" * 3000)
    assert "б" * 3000 in open_card(conn, product_id).last_text


def test_refused_photo_falls_back_to_text(conn):
    product_id, _ = product_with_photo(conn)
    message = open_card(conn, product_id, RefusingMessage())
    assert message.photos == []
    assert "Фото-пицца" in message.last_text


def test_admin_attaches_a_photo_to_an_existing_product(conn):
    seed_demo_catalogue(conn)
    product = list_products(conn, list_categories(conn)[0]["id"])[0]
    state = make_state()
    invoke(ad.ask_photo, callback=FakeCallback(f"admin:photo:{product['id']}", user=ADMIN), state=state, conn=conn)

    upload = FakeMessage(user=ADMIN, photo=[FakePhoto("SMALL"), FakePhoto("BIG")])
    invoke(ad.take_photo, message=upload, state=state, conn=conn)

    assert repo.get_product_any(conn, product["id"])["photo_file_id"] == "BIG"
    assert upload.photos[-1][0] == "BIG"


def test_admin_text_instead_of_a_photo_is_refused():
    message = FakeMessage("вот фото", user=ADMIN)
    invoke(ad.photo_expected, message=message)
    assert "Нужно фото" in message.last_text


def test_photo_for_a_vanished_product_does_not_crash(conn):
    message = FakeMessage(user=ADMIN, photo=[FakePhoto("BIG")])
    invoke(ad.take_photo, message=message, state=make_state(), conn=conn)
    assert "больше нет" in message.last_text


def test_new_product_offers_to_add_a_photo(conn):
    seed_demo_catalogue(conn)
    state = make_state()
    invoke(ad.add_product, callback=FakeCallback("admin:add", user=ADMIN), state=state)
    invoke(ad.add_title, message=FakeMessage("Фокачча", user=ADMIN), state=state)
    invoke(ad.add_price, message=FakeMessage("349", user=ADMIN), state=state, conn=conn)
    pick = FakeCallback(f"admin:cat:{list_categories(conn)[0]['id']}", user=ADMIN)
    invoke(ad.add_category, callback=pick, state=state, conn=conn)

    new_id = conn.execute("SELECT id FROM products WHERE title = 'Фокачча'").fetchone()["id"]
    assert f"admin:photo:{new_id}" in [b.callback_data for b in buttons(pick.message.last_markup)]


def test_admin_card_shows_the_photo_and_toggle_keeps_it(conn):
    product_id, _ = product_with_photo(conn)
    card = FakeCallback(f"admin:product:{product_id}", user=ADMIN)
    invoke(ad.show_product, callback=card, conn=conn)
    assert card.message.photos[-1][0] == "FILE_ID"

    toggle = FakeCallback(
        f"admin:stock:{product_id}", message=FakeMessage(photo=[FakePhoto("FILE_ID")]), user=ADMIN
    )
    invoke(ad.toggle_stock, callback=toggle, conn=conn)
    assert toggle.message.photos[-1][0] == "FILE_ID"
    assert toggle.message.deleted is False
