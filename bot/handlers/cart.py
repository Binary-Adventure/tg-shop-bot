from aiogram import F, Router
from aiogram.types import CallbackQuery

from bot import cart as cart_rules
from bot import texts
from bot.db import repo
from bot.keyboards import catalog as kb
from bot.money import format_price

router = Router(name="cart")


async def render(callback: CallbackQuery, conn) -> None:
    cart = repo.get_cart(conn, callback.from_user.id)
    products = repo.get_products(conn, list(cart))
    prices = {row["id"]: row["price_kop"] for row in products}
    titles = {row["id"]: row["title"] for row in products}

    if not cart:
        await callback.message.edit_text(texts.CART_EMPTY, reply_markup=kb.cart([]))
        return

    lines = [{"id": product_id, "title": titles[product_id]} for product_id in cart]
    body = "\n".join(
        texts.CART_LINE.format(
            title=texts.esc(titles[product_id]),
            qty=qty,
            sum=format_price(prices[product_id] * qty),
        )
        for product_id, qty in cart.items()
    )
    total = cart_rules.total_kop(cart, prices)
    text = f"{texts.CART_TITLE}\n\n{body}\n\n" + texts.CART_TOTAL.format(
        total=format_price(total), count=cart_rules.item_count(cart)
    )
    await callback.message.edit_text(text, reply_markup=kb.cart(lines))


@router.callback_query(F.data == "cart")
async def show_cart(callback: CallbackQuery, conn) -> None:
    await render(callback, conn)
    await callback.answer()


@router.callback_query(F.data.startswith("cart:"))
async def change_cart(callback: CallbackQuery, conn) -> None:
    try:
        _, action, product_id = callback.data.split(":")
        product_id = int(product_id)
    except ValueError:
        await callback.answer()
        return
    user_id = callback.from_user.id
    cart = repo.get_cart(conn, user_id)

    if action == "inc":
        cart_rules.add(cart, product_id)
    elif action == "dec":
        cart_rules.set_qty(cart, product_id, cart.get(product_id, 0) - 1)
    elif action == "del":
        cart_rules.remove(cart, product_id)

    repo.set_cart_qty(conn, user_id, product_id, cart.get(product_id, 0))
    await render(callback, conn)
    await callback.answer()
