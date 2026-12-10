from aiogram.types import InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from bot import texts


def main_menu(cart_count: int = 0) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    cart_label = texts.BTN_CART if not cart_count else f"{texts.BTN_CART} ({cart_count})"
    builder.button(text=texts.BTN_CATALOG, callback_data="catalog")
    builder.button(text=cart_label, callback_data="cart")
    builder.button(text=texts.BTN_MY_ORDERS, callback_data="orders")
    builder.adjust(2, 1)
    return builder.as_markup()
