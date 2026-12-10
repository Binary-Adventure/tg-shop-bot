from aiogram import F, Router
from aiogram.types import CallbackQuery

from bot import cart as cart_rules
from bot import screen, texts
from bot.db import repo
from bot.keyboards import catalog as kb
from bot.money import format_price

router = Router(name="catalog")

PER_PAGE = 8


@router.callback_query(F.data == "catalog")
async def show_categories(callback: CallbackQuery, conn) -> None:
    rows = repo.list_categories(conn)
    await callback.message.edit_text(texts.CATEGORIES_TITLE, reply_markup=kb.categories(rows))
    await callback.answer()


@router.callback_query(F.data.startswith("catalog:"))
async def show_products(callback: CallbackQuery, conn) -> None:
    try:
        _, category_id, page = callback.data.split(":")
        category = repo.get_category(conn, int(category_id))
        page = int(page)
    except ValueError:
        await callback.answer()
        return
    if category is None:
        await callback.answer(texts.CATEGORY_GONE, show_alert=True)
        return

    rows = repo.list_products(conn, category["id"])
    title = texts.esc(category["title"])
    # the "back" button of a photo card lands here, so these screens must be able to replace a photo
    if not rows:
        await screen.show(
            callback.message,
            f"{title}\n\n{texts.CATEGORY_EMPTY}",
            reply_markup=kb.categories(repo.list_categories(conn)),
        )
        await callback.answer()
        return

    pages = -(-len(rows) // PER_PAGE)
    page = min(max(0, page), pages - 1)
    await screen.show(
        callback.message,
        f"{title}:",
        reply_markup=kb.products(rows, category["id"], page, PER_PAGE),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("product:"))
async def show_product(callback: CallbackQuery, conn) -> None:
    parts = callback.data.split(":")
    try:
        product = repo.get_product(conn, int(parts[1]))
    except (ValueError, IndexError):
        await callback.answer()
        return
    if product is None:
        await callback.answer(texts.PRODUCT_GONE, show_alert=True)
        return

    if len(parts) == 3 and parts[2] == "add":
        if not product["in_stock"]:
            await callback.answer(texts.OUT_OF_STOCK, show_alert=True)
            return
        user_id = callback.from_user.id
        cart = cart_rules.add(repo.get_cart(conn, user_id), product["id"])
        repo.set_cart_qty(conn, user_id, product["id"], cart[product["id"]])
        await callback.answer(texts.PRODUCT_ADDED.format(title=product["title"]))
        return

    category = repo.get_category(conn, product["category_id"])

    def build(description: str) -> str:
        return texts.PRODUCT_CARD.format(
            title=texts.esc(product["title"]),
            description=texts.esc(description),
            price=format_price(product["price_kop"]),
            stock=texts.IN_STOCK if product["in_stock"] else texts.OUT_OF_STOCK,
            category=texts.esc(category["title"]) if category else "",
        )

    photo = product["photo_file_id"]
    # a photo caption is limited to 1024 characters, a text message is not
    text = screen.fit_caption(build, product["description"]) if photo else build(product["description"])
    await screen.show(
        callback.message,
        text,
        reply_markup=kb.product_card(product["id"], product["category_id"]),
        photo=photo,
    )
    await callback.answer()
