from aiogram import F, Router
from aiogram.types import CallbackQuery

from bot import texts
from bot.db import repo
from bot.keyboards.menu import main_menu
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

    await callback.message.edit_text(
        text, reply_markup=main_menu(repo.cart_count(conn, callback.from_user.id))
    )
    await callback.answer()
