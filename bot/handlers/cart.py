from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery

from bot import cart as cart_rules
from bot import texts
from bot.db import repo
from bot.keyboards import catalog as kb
from bot.keyboards.menu import main_menu
from bot.money import format_price

router = Router(name="cart")


async def render(callback: CallbackQuery, state: FSMContext, conn) -> None:
    cart = await cart_rules.load(state)
    products = repo.get_products(conn, list(cart))
    prices = {row["id"]: row["price_kop"] for row in products}
    cart = {product_id: qty for product_id, qty in cart.items() if product_id in prices}
    await cart_rules.save(state, cart)

    if not cart:
        await callback.message.edit_text(texts.CART_EMPTY, reply_markup=kb.cart([]))
        return

    lines = [{"id": row["id"], "title": row["title"]} for row in products]
    body = "\n".join(
        texts.CART_LINE.format(
            title=texts.esc(next(line["title"] for line in lines if line["id"] == product_id)),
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
async def show_cart(callback: CallbackQuery, state: FSMContext, conn) -> None:
    await render(callback, state, conn)
    await callback.answer()


@router.callback_query(F.data.startswith("cart:"))
async def change_cart(callback: CallbackQuery, state: FSMContext, conn) -> None:
    try:
        _, action, product_id = callback.data.split(":")
        product_id = int(product_id)
    except ValueError:
        await callback.answer()
        return
    cart = await cart_rules.load(state)

    if action == "inc":
        cart_rules.add(cart, product_id)
    elif action == "dec":
        cart_rules.set_qty(cart, product_id, cart.get(product_id, 0) - 1)
    elif action == "del":
        cart_rules.remove(cart, product_id)

    await cart_rules.save(state, cart)
    await render(callback, state, conn)
    await callback.answer()
