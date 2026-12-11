from aiogram.types import InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from bot import texts
from bot.money import format_price

QUEUE_FILTERS = (
    (texts.BTN_QUEUE_NEW, "new"),
    (texts.BTN_QUEUE_ACCEPTED, "accepted"),
    (texts.BTN_QUEUE_READY, "ready"),
    (texts.BTN_QUEUE_ALL, "all"),
)

NEXT_STATUS = {"new": "accepted", "accepted": "ready", "ready": "done"}
NEXT_LABEL = {"new": "Принять", "accepted": "Готов", "ready": "Выдан"}
DECLINABLE = ("new", "accepted")


def allowed_next(status: str) -> set[str]:
    """Statuses an order in `status` may move to. Same rules as the buttons order_card() draws."""
    allowed = {NEXT_STATUS[status]} if status in NEXT_STATUS else set()
    if status in DECLINABLE:
        allowed.add("declined")
    return allowed


def admin_menu(new_count: int, web: bool = True) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    queue = texts.BTN_ADMIN_QUEUE if not new_count else f"{texts.BTN_ADMIN_QUEUE} ({new_count})"
    builder.button(text=queue, callback_data="admin:queue")
    builder.button(text=texts.BTN_ADMIN_PRODUCTS, callback_data="admin:products")
    builder.button(text=texts.BTN_ADMIN_STATS, callback_data="admin:stats")
    builder.button(text=texts.BTN_ADMIN_PROMOS, callback_data="admin:promos")
    builder.button(text=texts.BTN_ADMIN_CAST, callback_data="admin:cast")
    sizes = [2, 1, 2]
    if web:
        builder.button(text=texts.BTN_ADMIN_WEB, callback_data="admin:web")
        sizes.append(1)
    builder.button(text=texts.BTN_BACK_TO_MENU, callback_data="menu")
    builder.adjust(*sizes, 1)
    return builder.as_markup()


def promos(rows: list) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for row in rows:
        mark = "✓" if row["is_active"] else "✕"
        builder.button(
            text=texts.BTN_PROMO_TOGGLE.format(mark=mark, code=row["code"]),
            callback_data=f"admin:promotog:{row['code']}",
        )
    builder.adjust(2)
    builder.button(text=texts.BTN_PROMO_NEW, callback_data="admin:promonew")
    builder.button(text=texts.BTN_BACK, callback_data="admin")
    builder.adjust(*([2] * (len(rows) // 2) + [1] * (len(rows) % 2)), 1, 1)
    return builder.as_markup()


def cast_confirm(count: int) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text=texts.BTN_CAST_SEND.format(count=count), callback_data="admin:castgo")
    builder.button(text=texts.BTN_CANCEL, callback_data="admin:cancel")
    builder.adjust(1, 1)
    return builder.as_markup()


def options_menu(product_id: int, has_groups: bool) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="Добавить группу", callback_data=f"admin:optadd:{product_id}")
    if has_groups:
        builder.button(text=texts.BTN_OPTIONS_CLEAR, callback_data=f"admin:optclear:{product_id}")
    builder.button(text=texts.BTN_BACK, callback_data=f"admin:product:{product_id}")
    builder.adjust(1)
    return builder.as_markup()


def stats() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text=texts.BTN_BACK, callback_data="admin")
    return builder.as_markup()


def order_actions(order_id: int, status: str) -> InlineKeyboardMarkup:
    """Принять/Отказ прямо в уведомлении о заказе, чтобы админу не искать заказ в очереди."""
    builder = InlineKeyboardBuilder()
    if status in NEXT_STATUS:
        builder.button(
            text=NEXT_LABEL[status], callback_data=f"admin:set:{order_id}:{NEXT_STATUS[status]}"
        )
    if status in DECLINABLE:
        builder.button(text=texts.BTN_DECLINE, callback_data=f"admin:set:{order_id}:declined")
    builder.adjust(2)
    return builder.as_markup()


def queue(orders: list, status: str = "new") -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for order in orders:
        builder.button(
            text=f"№{order['id']} · {format_price(order['total_kop'])}",
            callback_data=f"admin:order:{order['id']}",
        )
    builder.adjust(2)
    for label, value in QUEUE_FILTERS:
        mark = "· " if value == status else ""
        builder.button(text=mark + label, callback_data=f"admin:queue:{value}")
    builder.button(text=texts.BTN_BACK, callback_data="admin")
    builder.adjust(2, 4, 1)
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
    builder.button(text=texts.BTN_ADMIN_PHOTO, callback_data=f"admin:photo:{product_id}")
    builder.button(text=texts.BTN_ADMIN_OPTIONS, callback_data=f"admin:opts:{product_id}")
    builder.button(text=texts.BTN_ADMIN_PRICE, callback_data=f"admin:price:{product_id}")
    builder.button(text=texts.BTN_ADMIN_DESCRIPTION, callback_data=f"admin:desc:{product_id}")
    builder.button(text=texts.BTN_ADMIN_CATEGORY, callback_data=f"admin:move:{product_id}")
    builder.button(text=texts.BTN_ADMIN_DELETE, callback_data=f"admin:del:{product_id}")
    builder.button(text=texts.BTN_BACK, callback_data="admin:products")
    builder.adjust(2, 2, 2, 2, 1)
    return builder.as_markup()


def after_add(product_id: int) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text=texts.BTN_ADMIN_ADD_PHOTO, callback_data=f"admin:photo:{product_id}")
    builder.button(text=texts.BTN_ADMIN_HOME, callback_data="admin")
    builder.adjust(1, 1)
    return builder.as_markup()


def pick_category(rows: list) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for row in rows:
        builder.button(text=row["title"], callback_data=f"admin:cat:{row['id']}")
    builder.adjust(2)
    return builder.as_markup()


def move_category(rows: list, product_id: int) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for row in rows:
        builder.button(text=row["title"], callback_data=f"admin:movecat:{product_id}:{row['id']}")
    builder.button(text=texts.BTN_BACK, callback_data=f"admin:product:{product_id}")
    builder.adjust(2)
    return builder.as_markup()


def cancel_only() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text=texts.BTN_CANCEL, callback_data="admin:cancel")
    return builder.as_markup()
