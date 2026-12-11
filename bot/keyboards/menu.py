from aiogram.types import InlineKeyboardMarkup, WebAppInfo
from aiogram.utils.keyboard import InlineKeyboardBuilder

from bot import texts


def menu_for(conn, config, user_id: int, empty_cart: bool = False) -> InlineKeyboardMarkup:
    """The main menu as this shop and this customer should see it. One place, so no screen forgets a button."""
    from bot.db import repo

    count = 0 if empty_cart else repo.cart_count(conn, user_id)
    return main_menu(count, config.webapp_url, config.bonus_percent > 0)


def main_menu(cart_count: int = 0, webapp_url: str = "", bonus: bool = False) -> InlineKeyboardMarkup:
    """The Mini App button comes first when the shop has one; bonuses show only when the shop pays them."""
    builder = InlineKeyboardBuilder()
    sizes: list[int] = []
    if webapp_url:
        builder.button(text=texts.BTN_WEBAPP, web_app=WebAppInfo(url=webapp_url))
        sizes.append(1)
    cart_label = texts.BTN_CART if not cart_count else f"{texts.BTN_CART} ({cart_count})"
    builder.button(text=texts.BTN_CATALOG, callback_data="catalog")
    builder.button(text=texts.BTN_SEARCH, callback_data="search")
    builder.button(text=texts.BTN_FAVORITES, callback_data="favorites")
    builder.button(text=cart_label, callback_data="cart")
    builder.button(text=texts.BTN_MY_ORDERS, callback_data="orders")
    sizes += [2, 2, 1]
    if bonus:
        builder.button(text=texts.BTN_BONUS, callback_data="bonus")
        sizes.append(1)
    builder.adjust(*sizes)
    return builder.as_markup()
