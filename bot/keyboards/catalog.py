from aiogram.types import InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from bot import texts


def categories(categories: list) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for category in categories:
        builder.button(text=category["title"], callback_data=f"catalog:{category['id']}:0")
    builder.button(text=texts.BTN_BACK_TO_MENU, callback_data="menu")
    builder.adjust(2)
    return builder.as_markup()


def products(rows: list, category_id: int, page: int, per_page: int) -> InlineKeyboardMarkup:
    """rows: every product of the category; this function cuts out the requested page."""
    builder = InlineKeyboardBuilder()
    page_rows = rows[page * per_page : (page + 1) * per_page]
    for row in page_rows:
        builder.button(text=row["title"], callback_data=f"product:{row['id']}")
    sizes = [2] * (len(page_rows) // 2) + [1] * (len(page_rows) % 2)

    total_pages = max(1, -(-len(rows) // per_page))
    if total_pages > 1:
        nav = 1
        if page > 0:
            builder.button(text="‹", callback_data=f"catalog:{category_id}:{page - 1}")
            nav += 1
        builder.button(text=f"{page + 1}/{total_pages}", callback_data="noop")
        if page + 1 < total_pages:
            builder.button(text="›", callback_data=f"catalog:{category_id}:{page + 1}")
            nav += 1
        sizes.append(nav)

    builder.button(text=texts.BTN_BACK_TO_CATEGORIES, callback_data="catalog")
    sizes.append(1)
    builder.adjust(*sizes)
    return builder.as_markup()


def product_card(product_id: int, category_id: int) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text=texts.BTN_ADD_TO_CART, callback_data=f"product:{product_id}:add")
    builder.button(text=texts.BTN_BACK, callback_data=f"catalog:{category_id}:0")
    builder.adjust(1, 1)
    return builder.as_markup()


def cart(lines: list, with_checkout: bool = True) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for line in lines:
        builder.button(text=f"− {line['title']}", callback_data=f"cart:dec:{line['id']}")
        builder.button(text=f"+ {line['title']}", callback_data=f"cart:inc:{line['id']}")
    builder.adjust(2)
    if lines and with_checkout:
        builder.button(text=texts.BTN_CHECKOUT, callback_data="checkout")
    builder.button(text=texts.BTN_BACK_TO_MENU, callback_data="menu")
    return builder.as_markup()
