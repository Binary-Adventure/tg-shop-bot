"""Owner's web panel. Login is a one-time link from the bot (see auth.issue_login_token), the session is a signed
cookie. Every POST carries a CSRF token and the cookie is SameSite=Strict, so a foreign page cannot act for the owner."""

import hashlib
import hmac
import secrets
from pathlib import Path

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates
from itsdangerous import BadSignature, URLSafeTimedSerializer

from bot import order_view, texts
from bot.admin_parse import parse_promo
from bot.config import Config
from bot.db import promo as promo_repo
from bot.db import repo
from bot.money import format_price, parse_rubles
from bot.web import auth

COOKIE = "panel"
SESSION_SECONDS = 12 * 3600
STATUSES = ("new", "accepted", "ready", "done", "declined")

templates = Jinja2Templates(directory=str(Path(__file__).with_name("templates")))
templates.env.filters["rub"] = format_price
# the value of a price input: 45900 -> "459", 45950 -> "459.5", what parse_rubles reads back unchanged
templates.env.filters["plain"] = lambda kop: f"{kop // 100}" if kop % 100 == 0 else f"{kop / 100:g}"
templates.env.globals["status_label"] = texts.status_label


PAYMENT_NAMES = {"cod": "при получении", "card": "картой онлайн", "stars": "Telegram Stars"}


def item_lines(items) -> list[str]:
    """Plain text, not the Telegram HTML of order_view.body: Jinja escapes it once, so '&' stays '&'."""
    lines = []
    for row in items:
        chosen = row["options_snapshot"].partition("|")[2]
        title = f"{row['title_snapshot']} ({chosen})" if chosen else row["title_snapshot"]
        lines.append(f"{title} × {row['qty']} = {format_price(row['price_kop_snapshot'] * row['qty'])}")
    return lines


def meta_lines(order) -> list[str]:
    contact = " · ".join(part for part in (order["customer_name"], order["phone"]) if part)
    lines = [contact] if contact else []
    lines.append(f"Доставка: {order['address']}" if order["delivery_type"] == "delivery" else "Самовывоз")
    if order["comment"]:
        lines.append(f"Комментарий: {order['comment']}")
    if order["discount_kop"]:
        lines.append(f"Скидка {order['promo_code'] or ''}: −{format_price(order['discount_kop'])}".replace("  ", " "))
    if order["bonus_spent_kop"]:
        lines.append(f"Бонусы: −{format_price(order['bonus_spent_kop'])}")
    lines.append(f"Оплата: {PAYMENT_NAMES.get(order['payment_method'], order['payment_method'])}")
    return lines


def build_router(conn, config: Config) -> APIRouter:
    router = APIRouter(prefix="/admin")
    # Not derived from the bot token: this repository is public, so the derivation would be public too, and anyone
    # who learns the token could forge an admin cookie. Without PANEL_SECRET the key is random per process, which
    # means a restart logs everybody out (and that is the only way to revoke a stolen cookie).
    key = config.panel_secret or secrets.token_hex(32)
    signer = URLSafeTimedSerializer(key, salt="panel")

    def session(request: Request) -> dict:
        try:
            data = signer.loads(request.cookies.get(COOKIE, ""), max_age=SESSION_SECONDS)
        except BadSignature:
            raise HTTPException(status_code=303, headers={"Location": "/admin/login"})
        if data.get("tg_id") not in config.admin_ids:
            raise HTTPException(status_code=303, headers={"Location": "/admin/login"})
        return data

    def csrf(request: Request, token: str = Form(""), data: dict = Depends(session)) -> dict:
        # bytes: compare_digest raises TypeError on a non-ASCII str, which would be a 500 instead of a 403
        if not hmac.compare_digest(token.encode(), data["csrf"].encode()):
            raise HTTPException(status_code=403, detail="bad csrf token")
        return data

    def page(request: Request, name: str, data: dict, **context):
        return templates.TemplateResponse(
            request, name, {"csrf": data["csrf"], "shop": config.shop_name, **context}
        )

    @router.get("/login")
    async def login(request: Request, token: str = ""):
        tg_id = auth.redeem_login_token(conn, token) if token else None
        if tg_id is None or tg_id not in config.admin_ids:
            return templates.TemplateResponse(request, "login.html", {"shop": config.shop_name}, status_code=401)
        response = RedirectResponse("/admin", status_code=303)
        response.set_cookie(
            COOKIE,
            signer.dumps({"tg_id": tg_id, "csrf": secrets.token_urlsafe(16)}),
            max_age=SESSION_SECONDS,
            httponly=True,
            samesite="strict",
            secure=config.webapp_url.startswith("https://"),
        )
        return response

    @router.post("/logout")
    async def logout(data: dict = Depends(csrf)):
        response = RedirectResponse("/admin/login", status_code=303)
        response.delete_cookie(COOKIE)
        return response

    @router.get("")
    async def orders(request: Request, status: str = "new", data: dict = Depends(session)):
        if status == "all":
            rows = repo.list_recent_orders(conn, limit=50)
        else:
            status = status if status in STATUSES else "new"
            rows = repo.list_orders_by_status(conn, status, limit=50)
        stats = repo.today_stats(conn, repo.today_start(config.tz))
        cards = []
        for row in rows:
            order = repo.get_order(conn, row["id"])
            cards.append(
                {
                    "order": order,
                    "lines": item_lines(repo.get_order_items(conn, row["id"])),
                    "meta": meta_lines(order),
                    "next": sorted(order_view.admin_kb.allowed_next(order["status"])),
                }
            )
        counts = {s: repo.count_orders(conn, s) for s in STATUSES}
        return page(request, "orders.html", data, cards=cards, status=status, stats=stats, counts=counts)

    @router.post("/order/{order_id}/status")
    async def set_status(request: Request, order_id: int, status: str = Form(...), data: dict = Depends(csrf)):
        await order_view.apply_status(request.app.state.bot, conn, config, order_id, status)
        # a fixed target, not the Referer header: that one is chosen by whoever links to the form
        return RedirectResponse("/admin", status_code=303)

    @router.get("/products")
    async def products(request: Request, data: dict = Depends(session)):
        return page(request, "products.html", data, rows=repo.list_products_admin(conn))

    @router.post("/products/{product_id}")
    async def edit_product(
        product_id: int, action: str = Form(...), price: str = Form(""), data: dict = Depends(csrf)
    ):
        product = repo.get_product_any(conn, product_id)
        if product is None:
            raise HTTPException(status_code=404)
        if action == "stock":
            repo.set_product_stock(conn, product_id, not product["in_stock"])
        elif action == "active":
            repo.set_product_active(conn, product_id, not product["is_active"])
        elif action == "price":
            kop = parse_rubles(price)
            if kop is None:
                raise HTTPException(status_code=422, detail="bad price")
            repo.set_product_price(conn, product_id, kop)
        else:
            raise HTTPException(status_code=422, detail="unknown action")
        return RedirectResponse("/admin/products", status_code=303)

    @router.get("/promos")
    async def promos(request: Request, error: str = "", data: dict = Depends(session)):
        return page(request, "promos.html", data, rows=promo_repo.list_promos(conn), error=error)

    @router.post("/promos")
    async def create_promo(line: str = Form(...), data: dict = Depends(csrf)):
        promo = parse_promo(line)
        if promo is None:
            return RedirectResponse("/admin/promos?error=bad", status_code=303)
        try:
            promo_repo.create_promo(conn, **promo)
        except Exception:  # the primary key is the code: a duplicate is the only expected failure
            return RedirectResponse("/admin/promos?error=exists", status_code=303)
        return RedirectResponse("/admin/promos", status_code=303)

    @router.post("/promos/{code}/toggle")
    async def toggle_promo(code: str, data: dict = Depends(csrf)):
        row = conn.execute("SELECT is_active FROM promo_codes WHERE code = ?", (code,)).fetchone()
        if row is None:
            raise HTTPException(status_code=404)
        promo_repo.set_promo_active(conn, code, not row["is_active"])
        return RedirectResponse("/admin/promos", status_code=303)

    return router
