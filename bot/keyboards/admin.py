from aiogram.types import InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from bot import texts
from bot.money import format_price

NEXT_STATUS = {"new": "accepted", "accepted": "ready", "ready": "done"}
NEXT_LABEL = {"new": "Принять", "accepted": "Готов", "ready": "Выдан"}
DECLINABLE = ("new", "accepted")


def allowed_next(status: str) -> set[str]:
    """Statuses an order in `status` may move to. Same rules as the buttons order_card() draws."""
    allowed = {NEXT_STATUS[status]} if status in NEXT_STATUS else set()
    if status in DECLINABLE:
        allowed.add("declined")
    return allowed


def admin_menu(new_count: int) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    queue = texts.BTN_ADMIN_QUEUE if not new_count else f"{texts.BTN_ADMIN_QUEUE} ({new_count})"
    builder.button(text=queue, callback_data="admin:queue")
    builder.button(text=texts.BTN_ADMIN_PRODUCTS, callback_data="admin:products")
    builder.button(text=texts.BTN_BACK_TO_MENU, callback_data="menu")
    builder.adjust(2, 1)
    return builder.as_markup()


def queue(orders: list) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for order in orders:
        builder.button(
            text=f"№{order['id']} · {format_price(order['total_kop'])}",
            callback_data=f"admin:order:{order['id']}",
        )
    builder.adjust(2)
    builder.button(text=texts.BTN_BACK, callback_data="admin")
    return builder.as_markup()


def order_card(order_id: int, status: str) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    if status in NEXT_STATUS:
        builder.button(
            text=NEXT_LABEL[status], callback_data=f"admin:set:{order_id}:{NEXT_STATUS[status]}"
        )
    if status in DECLINABLE:
        builder.button(text="Отказ", callback_data=f"admin:set:{order_id}:declined")
    builder.button(text=texts.BTN_BACK, callback_data="admin:queue")
    builder.adjust(2, 1)
    return builder.as_markup()


def products(rows: list) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for row in rows:
        mark = "✓" if row["is_active"] else "✕"
        builder.button(
            text=f"{mark} {row['title']}",
            callback_data=f"admin:product:{row['id']}",
        )
    builder.adjust(2)
    builder.button(text=texts.BTN_ADMIN_ADD, callback_data="admin:add")
    builder.button(text=texts.BTN_BACK, callback_data="admin")
    builder.adjust(2, 1, 1)
    return builder.as_markup()


def product_card(product_id: int, in_stock: bool, is_active: bool) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(
        text="Нет в наличии" if in_stock else "В наличии",
        callback_data=f"admin:stock:{product_id}",
    )
    builder.button(
        text="Показать" if not is_active else "Скрыть",
        callback_data=f"admin:hide:{product_id}",
    )
    builder.button(text=texts.BTN_BACK, callback_data="admin:products")
    builder.adjust(2, 1)
    return builder.as_markup()


def pick_category(rows: list) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for row in rows:
        builder.button(text=row["title"], callback_data=f"admin:cat:{row['id']}")
    builder.adjust(2)
    return builder.as_markup()


def cancel_only() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text=texts.BTN_CANCEL, callback_data="admin:cancel")
    return builder.as_markup()
