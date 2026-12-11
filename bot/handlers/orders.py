from aiogram import F, Router
from aiogram.types import CallbackQuery

from bot import texts
from bot.config import Config
from bot.db import options, repo
from bot.keyboards import orders as kb
from bot.money import format_price

router = Router(name="orders")


@router.callback_query(F.data == "orders")
async def my_orders(callback: CallbackQuery, conn) -> None:
    rows = repo.list_user_orders(conn, callback.from_user.id)
    if not rows:
        text = texts.MY_ORDERS_EMPTY
    else:
        lines = "\n".join(
            texts.MY_ORDERS_LINE.format(
                number=row["id"],
                date=texts.esc(row["created_at"][:16]),
                total=format_price(row["total_kop"]),
                status=texts.status_label(row["status"]),
            )
            for row in rows
        )
        text = f"{texts.MY_ORDERS_TITLE}\n\n{lines}"

    await callback.message.edit_text(text, reply_markup=kb.my_orders(bool(rows)))
    await callback.answer()


@router.callback_query(F.data == "repeat")
async def repeat_order(callback: CallbackQuery, conn, config: Config) -> None:
    """Puts the lines of the latest order back into the cart. A line whose product is hidden, or whose required
    option is gone, is skipped and counted, never added half-broken."""
    user_id = callback.from_user.id
    lines = options.last_order_lines(conn, user_id)
    if not lines:
        await callback.answer(texts.REPEAT_NO_ORDERS, show_alert=True)
        return
    added = skipped = 0
    for line in lines:
        ids = [int(part) for part in line["option_ids"].split(",") if part]
        normalised = options.normalise_option_ids(conn, line["product_id"], ids)
        product = repo.get_product(conn, line["product_id"])
        if normalised is None or product is None or not product["in_stock"]:
            skipped += 1
            continue
        options.add_to_cart(conn, user_id, line["product_id"], normalised, line["qty"])
        added += 1
    if not added:
        await callback.answer(texts.REPEAT_NOTHING, show_alert=True)
        return
    await callback.answer(
        texts.REPEAT_DONE.format(count=added, skipped=skipped) if skipped else f"Добавлено в корзину: {added} поз.",
        show_alert=bool(skipped),
    )
