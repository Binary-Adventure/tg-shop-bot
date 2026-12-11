import re

import pytest
from fastapi.testclient import TestClient

from bot.db import promo as promo_repo
from bot.db import repo
from bot.web import auth
from bot.web.app import create_app
from fakes import FakeBot, make_config

ADMIN = 111


@pytest.fixture()
def shop(conn):
    conn.execute("INSERT INTO categories (title) VALUES ('Пицца')")
    conn.execute("INSERT INTO products (category_id, title, price_kop) VALUES (1, 'Пицца & сыр', 45950)")
    conn.execute("INSERT INTO users (tg_id, first_name) VALUES (7, 'Тест')")
    conn.commit()
    return conn


def make_client(conn, bot=None):
    return TestClient(create_app(conn, make_config(), bot or FakeBot()), follow_redirects=False)


def login(client, conn, tg_id=ADMIN):
    response = client.get(f"/admin/login?token={auth.issue_login_token(conn, tg_id)}")
    assert response.status_code == 303
    return client


def csrf_of(client):
    return re.search(r'name="token" value="([^"]+)"', client.get("/admin/products").text).group(1)


def order(conn):
    return repo.create_order(conn, 7, "Имя", "+79123456789", "", [{"id": 1, "title": "Пицца & сыр", "price_kop": 45950, "qty": 1}])


def test_panel_pages_redirect_to_login_without_a_session(shop):
    c = make_client(shop)
    for path in ("/admin", "/admin/products", "/admin/promos"):
        assert c.get(path).status_code == 303 and c.get(path).headers["location"] == "/admin/login"


def test_login_link_works_once_and_a_non_admin_cannot_use_it(shop):
    c = make_client(shop)
    token = auth.issue_login_token(shop, ADMIN)
    assert c.get(f"/admin/login?token={token}").status_code == 303
    assert make_client(shop).get(f"/admin/login?token={token}").status_code == 401  # already used
    stranger = auth.issue_login_token(shop, 555)
    assert make_client(shop).get(f"/admin/login?token={stranger}").status_code == 401


def test_a_forged_session_cookie_is_refused(shop):
    c = make_client(shop)
    c.cookies.set("panel", "forged.value.here")
    assert c.get("/admin").status_code == 303


def test_orders_page_shows_the_order_escaped_and_with_next_buttons(shop):
    order(shop)
    c = login(make_client(shop), shop)
    html = c.get("/admin").text
    assert "Пицца &amp; сыр" in html and "Принять" in html and "Отказ" in html
    assert "459,50 ₽" in html


def test_status_change_needs_the_csrf_token(shop):
    order_id = order(shop)
    bot = FakeBot()
    c = login(make_client(shop, bot), shop)
    assert c.post(f"/admin/order/{order_id}/status", data={"status": "accepted"}).status_code == 403
    assert c.post(f"/admin/order/{order_id}/status", data={"status": "accepted", "token": "wrong"}).status_code == 403
    assert repo.get_order(shop, order_id)["status"] == "new"

    token = csrf_of(c)
    assert c.post(f"/admin/order/{order_id}/status", data={"status": "accepted", "token": token}).status_code == 303
    assert repo.get_order(shop, order_id)["status"] == "accepted"
    assert [chat for chat, _ in bot.sent] == [7]  # the customer is told, as with the chat buttons


def test_a_stale_status_form_does_not_roll_the_order_back(shop):
    order_id = order(shop)
    bot = FakeBot()
    c = login(make_client(shop, bot), shop)
    token = csrf_of(c)
    for _ in range(2):
        c.post(f"/admin/order/{order_id}/status", data={"status": "accepted", "token": token})
    c.post(f"/admin/order/{order_id}/status", data={"status": "new", "token": token})
    assert repo.get_order(shop, order_id)["status"] == "accepted"
    assert len(bot.sent) == 1


def test_product_price_stock_and_visibility_can_be_edited(shop):
    c = login(make_client(shop), shop)
    token = csrf_of(c)
    c.post("/admin/products/1", data={"token": token, "action": "price", "price": "500,5"})
    c.post("/admin/products/1", data={"token": token, "action": "stock"})
    c.post("/admin/products/1", data={"token": token, "action": "active"})
    product = repo.get_product_any(shop, 1)
    assert (product["price_kop"], product["in_stock"], product["is_active"]) == (50050, 0, 0)


def test_bad_price_and_unknown_action_are_refused(shop):
    c = login(make_client(shop), shop)
    token = csrf_of(c)
    assert c.post("/admin/products/1", data={"token": token, "action": "price", "price": "abc"}).status_code == 422
    assert c.post("/admin/products/1", data={"token": token, "action": "drop"}).status_code == 422
    assert c.post("/admin/products/999", data={"token": token, "action": "stock"}).status_code == 404
    assert repo.get_product_any(shop, 1)["price_kop"] == 45950


def test_price_input_value_reads_back_unchanged(shop):
    c = login(make_client(shop), shop)
    assert 'value="459.5"' in c.get("/admin/products").text


def test_promo_can_be_created_duplicated_and_switched(shop):
    c = login(make_client(shop), shop)
    token = csrf_of(c)
    assert c.post("/admin/promos", data={"token": token, "line": "LETO10 10%"}).headers["location"] == "/admin/promos"
    assert c.post("/admin/promos", data={"token": token, "line": "LETO10 20%"}).headers["location"].endswith("error=exists")
    assert c.post("/admin/promos", data={"token": token, "line": "мусор"}).headers["location"].endswith("error=bad")
    c.post("/admin/promos/LETO10/toggle", data={"token": token})
    assert promo_repo.check_promo(shop, "LETO10", 10000) == (0, "inactive")


def test_logout_needs_csrf_and_ends_the_session(shop):
    c = login(make_client(shop), shop)
    assert c.post("/admin/logout", data={}).status_code == 403
    assert c.post("/admin/logout", data={"token": csrf_of(c)}).status_code == 303
    assert c.get("/admin").status_code == 303


def test_unpaid_online_orders_stay_off_the_panel(shop):
    repo.create_order(shop, 7, "Имя", "", "", [{"id": 1, "title": "X", "price_kop": 100, "qty": 1}], payment_method="card")
    c = login(make_client(shop), shop)
    assert "Заказов с таким статусом нет" in c.get("/admin").text


def test_status_redirect_ignores_a_hostile_referer(shop):
    order_id = order(shop)
    c = login(make_client(shop), shop)
    response = c.post(
        f"/admin/order/{order_id}/status",
        data={"status": "accepted", "token": csrf_of(c)},
        headers={"referer": "https://evil.example/phish"},
    )
    assert response.headers["location"] == "/admin"


def test_non_ascii_csrf_token_is_403_not_a_crash(shop):
    c = login(make_client(shop), shop)
    response = c.post("/admin/products/1", data={"token": "токен", "action": "stock"})
    assert response.status_code == 403


def test_cookie_signed_with_the_derived_key_of_the_bot_token_is_not_accepted(shop):
    import hashlib, hmac as hmac_module
    from itsdangerous import URLSafeTimedSerializer

    old_key = hmac_module.new(b"panel-session", make_config().bot_token.encode(), hashlib.sha256).hexdigest()
    forged = URLSafeTimedSerializer(old_key, salt="panel").dumps({"tg_id": ADMIN, "csrf": "x"})
    c = make_client(shop)
    c.cookies.set("panel", forged)
    assert c.get("/admin").status_code == 303


def test_a_fixed_panel_secret_keeps_sessions_across_restarts(shop):
    from dataclasses import replace

    config = replace(make_config(), panel_secret="s3cret")
    first = TestClient(create_app(shop, config, FakeBot()), follow_redirects=False)
    login(first, shop)
    second = TestClient(create_app(shop, config, FakeBot()), follow_redirects=False)
    second.cookies.set("panel", first.cookies.get("panel"))
    assert second.get("/admin").status_code == 200
