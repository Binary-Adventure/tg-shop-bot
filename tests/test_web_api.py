import json
import time
from urllib.parse import quote

from fastapi.testclient import TestClient

from bot.db.demo import seed_demo_catalogue
from bot.web import auth
from bot.web.app import create_app
from tests.fakes import make_config


def init_data(user_id=692369849, token="123:test"):
    user = json.dumps({"id": user_id, "first_name": "Милат"}, ensure_ascii=False, separators=(",", ":"))
    raw = auth.sign_init_data({"auth_date": str(int(time.time())), "user": user}, token)
    return "&".join(f"{k}={quote(v, safe='')}" for k, v in (p.split("=", 1) for p in raw.split("&")))


def client(conn, admin_ids=(692369849,)):
    return TestClient(create_app(conn, make_config(admin_ids=admin_ids)))


def test_health_needs_no_auth(conn):
    assert client(conn).get("/api/health").json() == {"ok": True}


def test_api_without_or_with_forged_init_data_is_401(conn):
    c = client(conn)
    assert c.get("/api/me").status_code == 401
    assert c.get("/api/me", headers={"X-Init-Data": "hash=abc&auth_date=1"}).status_code == 401
    assert c.get("/api/catalog", headers={"X-Init-Data": init_data(token="999:other")}).status_code == 401


def test_me_knows_who_is_admin(conn):
    c = client(conn)
    assert c.get("/api/me", headers={"X-Init-Data": init_data()}).json()["is_admin"] is True
    assert c.get("/api/me", headers={"X-Init-Data": init_data(user_id=5)}).json()["is_admin"] is False


def test_catalog_lists_active_products_and_never_leaks_file_ids(conn):
    seed_demo_catalogue(conn)
    conn.execute("UPDATE products SET is_active = 0 WHERE title = 'Маргарита'")
    conn.execute("UPDATE products SET photo_file_id = 'SECRET-FILE-ID' WHERE title = 'Пепперони'")
    conn.commit()
    response = client(conn).get("/api/catalog", headers={"X-Init-Data": init_data()})
    body = response.json()
    titles = [product["title"] for product in body["products"]]
    assert "Маргарита" not in titles and "Пепперони" in titles
    assert "SECRET-FILE-ID" not in response.text


def seeded_pizza(conn):
    from bot.db import options

    conn.execute("INSERT INTO categories (title) VALUES ('Пицца')")
    conn.execute("INSERT INTO products (category_id, title, price_kop) VALUES (1, 'Пепперони', 50000)")
    conn.commit()
    group = options.add_group(conn, 1, "Размер", required=True)
    return options.add_option(conn, group, "30 см"), options.add_option(conn, group, "40 см", 10000)


def post(c, path, body, user_id=5):
    return c.post(path, json=body, headers={"X-Init-Data": init_data(user_id=user_id)})


def test_add_to_cart_validates_options_and_prices_the_line(conn):
    small, big = seeded_pizza(conn)
    c = client(conn)
    assert post(c, "/api/cart/add", {"product_id": 1, "option_ids": []}).status_code == 422
    assert post(c, "/api/cart/add", {"product_id": 1, "option_ids": [small, big]}).status_code == 422
    assert post(c, "/api/cart/add", {"product_id": 999}).status_code == 404
    body = post(c, "/api/cart/add", {"product_id": 1, "option_ids": [big]}).json()
    assert body["total_kop"] == 60000 and body["lines"][0]["options"] == "40 см"


def test_out_of_stock_product_cannot_be_added(conn):
    seeded_pizza(conn)
    conn.execute("UPDATE products SET in_stock = 0")
    conn.commit()
    assert post(client(conn), "/api/cart/add", {"product_id": 1, "option_ids": [1]}).status_code == 409


def test_line_qty_is_bounded_and_scoped_to_the_caller(conn):
    small, _ = seeded_pizza(conn)
    c = client(conn)
    line = post(c, "/api/cart/add", {"product_id": 1, "option_ids": [small]}, user_id=5).json()["lines"][0]
    assert post(c, "/api/cart/line", {"line_id": line["line_id"], "qty": 100}, user_id=5).status_code == 422
    post(c, "/api/cart/line", {"line_id": line["line_id"], "qty": 0}, user_id=6)  # someone else's line
    assert len(post(c, "/api/cart/line", {"line_id": line["line_id"], "qty": 3}, user_id=5).json()["lines"]) == 1
    assert post(c, "/api/cart/line", {"line_id": line["line_id"], "qty": 0}, user_id=5).json()["lines"] == []


def test_writes_without_init_data_are_401(conn):
    seeded_pizza(conn)
    assert client(conn).post("/api/cart/add", json={"product_id": 1}).status_code == 401
    assert client(conn).post("/api/favorite", json={"product_id": 1}).status_code == 401


def test_favorite_toggles_and_shows_in_the_catalog(conn):
    seeded_pizza(conn)
    c = client(conn)
    assert post(c, "/api/favorite", {"product_id": 1}).json() == {"favorite": True}
    catalog = c.get("/api/catalog", headers={"X-Init-Data": init_data(user_id=5)}).json()
    assert catalog["products"][0]["favorite"] is True and catalog["products"][0]["groups"][0]["title"] == "Размер"


def test_photo_is_404_without_a_photo_or_a_bot(conn):
    seeded_pizza(conn)
    assert client(conn).get("/api/photo/1").status_code == 404
    assert client(conn).get("/api/photo/999").status_code == 404


def test_absurd_ids_are_rejected_with_422_not_a_server_error(conn):
    seeded_pizza(conn)
    c = client(conn)
    big = 10**20
    assert post(c, "/api/favorite", {"product_id": big}).status_code == 422
    assert post(c, "/api/cart/add", {"product_id": 1, "option_ids": [big]}).status_code == 422
    assert post(c, "/api/cart/line", {"line_id": big, "qty": 1}).status_code == 422
    assert post(c, "/api/cart/add", {"product_id": 0}).status_code == 422
    assert c.get(f"/api/photo/{big}").status_code == 422
