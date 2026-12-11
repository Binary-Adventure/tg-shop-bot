"""How a stored order is shown, and the one place that tells the admins about a new order.

Used by the cash flow (right after checkout) and by the online flow (after the payment is confirmed),
so both produce the same message from the same database rows.
"""

from aiogram import Bot

from bot import texts
from bot.config import Config
from bot.db import promo as promo_repo
from bot.db import repo
from bot.keyboards import admin as admin_kb
from bot.money import format_price
from bot.notify import send_safe


def body(items) -> str:
    return "\n".join(
        texts.CART_LINE.format(
            title=texts.line_title(row["title_snapshot"], row["options_snapshot"].partition("|")[2]),
            qty=row["qty"],
            sum=format_price(row["price_kop_snapshot"] * row["qty"]),
        )
        for row in items
    )


def goods_kop(items) -> int:
    return sum(row["price_kop_snapshot"] * row["qty"] for row in items)


def extras(order) -> str:
    return texts.order_extras(
        order["discount_kop"], order["promo_code"], order["bonus_spent_kop"], order["payment_method"]
    )


def accrue_bonus(conn, config: Config, order, order_id: int, status: str) -> str:
    """Cashback on the goods actually paid for, once per order. Returns the text to append to the customer message."""
    if status != "done" or config.bonus_percent <= 0:
        return ""
    if conn.execute(
        "SELECT 1 FROM bonus_ledger WHERE order_id = ? AND reason = 'accrual'", (order_id,)
    ).fetchone():
        return ""
    bonus = promo_repo.accrual(order["total_kop"] - order["delivery_fee_kop"], config.bonus_percent)
    if bonus <= 0:
        return ""
    promo_repo.bonus_add(conn, order["user_id"], bonus, order_id, "accrual")
    return "\n" + texts.BONUS_ACCRUED.format(
        bonus=format_price(bonus), balance=format_price(promo_repo.bonus_balance(conn, order["user_id"]))
    )


async def apply_status(bot: Bot, conn, config: Config, order_id: int, status: str) -> bool:
    """The one place an order changes status, for the chat buttons and for the web panel alike.
    False when the move is not allowed (a stale button, a double click): nothing is written or sent."""
    order = repo.get_order(conn, order_id)
    if order is None or status not in admin_kb.allowed_next(order["status"]):
        return False
    repo.set_status(conn, order_id, status)
    await send_safe(
        bot,
        order["user_id"],
        texts.CUSTOMER_STATUS_CHANGED.format(number=order_id, status=texts.status_label(status))
        + accrue_bonus(conn, config, order, order_id, status),
    )
    return True


def delivery_label(order) -> str:
    return texts.DELIVERY_DELIVERY if order["delivery_type"] == "delivery" else texts.DELIVERY_PICKUP


async def notify_admins(bot: Bot, conn, config: Config, order_id: int) -> None:
    """The order is already saved: an unreachable admin must not break anything, see send_safe."""
    order = repo.get_order(conn, order_id)
    items = repo.get_order_items(conn, order_id)
    user = conn.execute("SELECT username FROM users WHERE tg_id = ?", (order["user_id"],)).fetchone()
    customer = f"@{user['username']}" if user and user["username"] else str(order["user_id"])
    note = texts.ADMIN_NEW_ORDER.format(
        number=order_id,
        body=body(items),
        goods=format_price(goods_kop(items)),
        fee=format_price(order["delivery_fee_kop"]),
        extras=extras(order),
        total=format_price(order["total_kop"]),
        delivery=delivery_label(order),
        address=texts.esc(order["address"]) or texts.ORDER_SKIPPED,
        name=texts.esc(order["customer_name"]),
        phone=texts.esc(order["phone"]) or texts.ORDER_SKIPPED,
        comment=texts.esc(order["comment"]) or texts.ORDER_SKIPPED,
        customer=texts.esc(customer),
    )
    for admin_id in config.admin_ids:
        await send_safe(bot, admin_id, note, reply_markup=admin_kb.order_actions(order_id, "new"))
