from aiogram import F, Router
from aiogram.types import CallbackQuery

from bot import cart as cart_rules
from bot import texts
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
    _, category_id, page = callback.data.split(":")
    category = repo.get_category(conn, int(category_id))
    if category is None:
        await callback.answer(texts.PRODUCT_GONE, show_alert=True)
        return

    rows = repo.list_products(conn, category["id"])
    if not rows:
        await callback.message.edit_text(
            f"{category['title']}\n\n{texts.CATEGORY_EMPTY}",
            reply_markup=kb.categories(repo.list_categories(conn)),
        )
        await callback.answer()
        return

    page = max(0, int(page))
    page_rows = rows[page * PER_PAGE : (page + 1) * PER_PAGE]
    await callback.message.edit_text(
        f"{category['title']}:",
        reply_markup=kb.products(page_rows, category["id"], page, PER_PAGE),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("product:"))
async def show_product(callback: CallbackQuery, state, conn) -> None:
    parts = callback.data.split(":")
    product = repo.get_product(conn, int(parts[1]))
    if product is None:
        await callback.answer(texts.PRODUCT_GONE, show_alert=True)
        return

    if len(parts) == 3 and parts[2] == "add":
        cart = await cart_rules.load(state)
        cart_rules.add(cart, product["id"])
        await cart_rules.save(state, cart)
        await callback.answer(texts.PRODUCT_ADDED.format(title=product["title"]))
        return

    category = repo.get_category(conn, product["category_id"])
    text = texts.PRODUCT_CARD.format(
        title=product["title"],
        description=product["description"],
        price=format_price(product["price_kop"]),
        stock=texts.IN_STOCK if product["in_stock"] else texts.OUT_OF_STOCK,
        category=category["title"] if category else "",
    )
    await callback.message.edit_text(
        text,
        reply_markup=kb.product_card(product["id"], product["category_id"]),
    )
    await callback.answer()
