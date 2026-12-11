"""HTTP side: the Mini App API and the admin panel. Runs in the same event loop and on the same SQLite
connection as the bot (see bot/main.py), so every endpoint is `async def`: no thread pool, no second writer.

The Mini App covers the catalogue and the cart. The order itself is placed in the chat (delivery, promo code,
payment live there), so the app ends with "continue in the bot": the cart is already in the database."""

import time
from pathlib import Path as FilePath
from typing import Annotated

from fastapi import Depends, FastAPI, Header, HTTPException, Path
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from bot.config import Config
from bot.db import options, repo
from bot.db import promo as promo_repo
from bot.web import auth
from bot.web.panel import build_router

STATIC = FilePath(__file__).with_name("static")
PHOTO_CACHE_LIMIT = 200


# SQLite integers are 64-bit and Python's sqlite3 raises OverflowError above that: bound every id at the edge
Id = Annotated[int, Field(ge=1, le=2**31 - 1)]


class AddToCart(BaseModel):
    product_id: Id
    option_ids: list[Id] = Field(default_factory=list, max_length=20)


class LineQty(BaseModel):
    line_id: Id
    qty: int = Field(ge=0, le=99)


class Favorite(BaseModel):
    product_id: Id


def create_app(conn, config: Config, bot=None) -> FastAPI:
    app = FastAPI(title="tg-shop-bot", docs_url=None, redoc_url=None, openapi_url=None)
    app.state.conn = conn
    app.state.config = config
    app.state.bot = bot
    app.include_router(build_router(conn, config))
    photos: dict[int, tuple[bytes, str]] = {}

    async def current_user(x_init_data: str = Header(default="")) -> dict:
        user = auth.verify_init_data(x_init_data, config.bot_token, time.time())
        if user is None:
            raise HTTPException(status_code=401, detail="bad init data")
        repo.upsert_user(conn, user["id"], user.get("username"), user.get("first_name"))
        return user

    def cart_payload(user_id: int) -> dict:
        lines = options.cart_lines(conn, user_id)
        return {"lines": lines, "total_kop": sum(line["sum_kop"] for line in lines)}

    @app.get("/api/health")
    async def health() -> dict:
        return {"ok": True}

    @app.get("/api/me")
    async def me(user: dict = Depends(current_user)) -> dict:
        return {"id": user["id"], "name": user.get("first_name", ""), "is_admin": user["id"] in config.admin_ids}

    @app.get("/api/catalog")
    async def catalog(user: dict = Depends(current_user)) -> dict:
        categories = [dict(row) for row in repo.list_categories(conn)]
        favorites = {row["id"] for row in options.list_favorites(conn, user["id"])}
        products = []
        for row in repo.list_catalog(conn):
            # shortcut: one query per product for its options, fine for a shop menu, batch it past ~500 products
            products.append(
                {
                    **dict(row),
                    "has_photo": bool(row["has_photo"]),
                    "groups": options.list_groups(conn, row["id"]),
                    "favorite": row["id"] in favorites,
                }
            )
        return {
            "shop": config.shop_name,
            "categories": categories,
            "products": products,
            "balance_kop": promo_repo.bonus_balance(conn, user["id"]) if config.bonus_percent else None,
            "cart": cart_payload(user["id"]),
        }

    @app.get("/api/cart")
    async def get_cart(user: dict = Depends(current_user)) -> dict:
        return cart_payload(user["id"])

    @app.post("/api/cart/add")
    async def add_to_cart(body: AddToCart, user: dict = Depends(current_user)) -> dict:
        product = repo.get_product(conn, body.product_id)
        if product is None:
            raise HTTPException(status_code=404, detail="product gone")
        if not product["in_stock"]:
            raise HTTPException(status_code=409, detail="out of stock")
        chosen = options.normalise_option_ids(conn, product["id"], body.option_ids)
        if chosen is None:
            raise HTTPException(status_code=422, detail="invalid options")
        options.add_to_cart(conn, user["id"], product["id"], chosen)
        return cart_payload(user["id"])

    @app.post("/api/cart/line")
    async def set_line(body: LineQty, user: dict = Depends(current_user)) -> dict:
        options.set_line_qty(conn, user["id"], body.line_id, body.qty)
        return cart_payload(user["id"])

    @app.post("/api/favorite")
    async def favorite(body: Favorite, user: dict = Depends(current_user)) -> dict:
        return {"favorite": options.toggle_favorite(conn, user["id"], body.product_id)}

    @app.get("/api/photo/{product_id}")
    async def photo(product_id: Annotated[int, Path(ge=1, le=2**31 - 1)]) -> Response:
        """The product photo, fetched from Telegram by file_id and cached. Public on purpose: an <img> tag cannot
        send the init data header, and these are the pictures of the public catalogue anyway."""
        if product_id not in photos:
            product = repo.get_product(conn, product_id)
            if bot is None or product is None or not product["photo_file_id"]:
                raise HTTPException(status_code=404)
            try:
                file = await bot.get_file(product["photo_file_id"])
                stream = await bot.download_file(file.file_path)
            except Exception:  # a file_id of another bot, a removed file, Telegram down
                raise HTTPException(status_code=404)
            if len(photos) >= PHOTO_CACHE_LIMIT:
                photos.pop(next(iter(photos)))
            photos[product_id] = (stream.read(), "image/jpeg")
        data, media_type = photos[product_id]
        return Response(data, media_type=media_type, headers={"Cache-Control": "public, max-age=3600"})

    @app.get("/")
    async def index() -> FileResponse:
        return FileResponse(STATIC / "index.html")

    if STATIC.is_dir():
        app.mount("/static", StaticFiles(directory=STATIC), name="static")
    return app
