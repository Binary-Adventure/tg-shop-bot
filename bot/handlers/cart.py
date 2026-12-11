from aiogram import F, Router
from aiogram.types import CallbackQuery

from bot import cart as cart_rules
from bot import texts
from bot.db import options
from bot.keyboards import catalog as kb
from bot.money import format_price

router = Router(name="cart")


async def render(callback: CallbackQuery, conn) -> None:
    lines = options.cart_lines(conn, callback.from_user.id)
    if not lines:
        await callback.message.edit_text(texts.CART_EMPTY, reply_markup=kb.cart([]))
        return

    body = "\n".join(
        texts.CART_LINE.format(
            title=texts.line_title(line["title"], line["options"]),
            qty=line["qty"],
            sum=format_price(line["sum_kop"]),
        )
        for line in lines
    )
    text = f"{texts.CART_TITLE}\n\n{body}\n\n" + texts.CART_TOTAL.format(
        total=format_price(sum(line["sum_kop"] for line in lines)),
        count=sum(line["qty"] for line in lines),
    )
    await callback.message.edit_text(text, reply_markup=kb.cart(lines))


@router.callback_query(F.data == "cart")
async def show_cart(callback: CallbackQuery, conn) -> None:
    await render(callback, conn)
    await callback.answer()


@router.callback_query(F.data.startswith("cart:"))
async def change_cart(callback: CallbackQuery, conn) -> None:
    try:
        _, action, line_id = callback.data.split(":")
        line_id = int(line_id)
    except ValueError:
        await callback.answer()
        return
    user_id = callback.from_user.id
    qty = next((line["qty"] for line in options.cart_lines(conn, user_id) if line["line_id"] == line_id), None)

    if qty is not None:
        if action == "inc":
            options.set_line_qty(conn, user_id, line_id, min(cart_rules.MAX_QTY, qty + 1))
        elif action == "dec":
            options.set_line_qty(conn, user_id, line_id, qty - 1)
        elif action == "del":
            options.set_line_qty(conn, user_id, line_id, 0)
    await render(callback, conn)
    await callback.answer()
