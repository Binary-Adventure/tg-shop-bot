from aiogram.types import InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from bot import texts


def my_orders(has_orders: bool) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    if has_orders:
        builder.button(text=texts.BTN_REPEAT, callback_data="repeat")
        builder.button(text=texts.BTN_CART, callback_data="cart")
    builder.button(text=texts.BTN_BACK_TO_MENU, callback_data="menu")
    builder.adjust(2, 1) if has_orders else builder.adjust(1)
    return builder.as_markup()


def product_list(rows: list, back: str = "menu") -> InlineKeyboardMarkup:
    """rows: dicts with id and title. Used by search results and favorites."""
    builder = InlineKeyboardBuilder()
    for row in rows:
        builder.button(text=row["title"], callback_data=f"product:{row['id']}")
    builder.adjust(2)
    builder.button(text=texts.BTN_BACK_TO_MENU, callback_data=back)
    builder.adjust(*([2] * (len(rows) // 2) + [1] * (len(rows) % 2)), 1)
    return builder.as_markup()


def cart_reminder() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text=texts.BTN_CART, callback_data="cart")
    return builder.as_markup()


def back_to_menu() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text=texts.BTN_BACK_TO_MENU, callback_data="menu")
    return builder.as_markup()
