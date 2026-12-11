from aiogram.types import InlineKeyboardMarkup, ReplyKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder, ReplyKeyboardBuilder

from bot import texts


def skip_and_cancel(skip: bool = True) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    if skip:
        builder.button(text=texts.BTN_SKIP, callback_data="checkout:skip")
    builder.button(text=texts.BTN_CANCEL, callback_data="checkout:cancel")
    builder.adjust(2)
    return builder.as_markup()


def confirm(
    methods: tuple[str, ...] = ("cod",),
    payment: str = "cod",
    bonus_available: bool = False,
    bonus_on: bool = False,
    promo: str | None = None,
) -> InlineKeyboardMarkup:
    """Order of button() calls matches the sizes list: payment methods, promo and bonus, confirm, cancel."""
    builder = InlineKeyboardBuilder()
    sizes: list[int] = []
    if len(methods) > 1:
        for method in methods:
            mark = "● " if method == payment else "○ "
            builder.button(text=mark + texts.PAY_BUTTONS[method], callback_data=f"checkout:pay:{method}")
        sizes += [1] * len(methods)
    if promo:
        builder.button(text=texts.BTN_PROMO_OFF.format(code=promo), callback_data="checkout:promo_off")
    else:
        builder.button(text=texts.BTN_PROMO, callback_data="checkout:promo")
    if bonus_available:
        builder.button(
            text=texts.BTN_BONUS_OFF if bonus_on else texts.BTN_BONUS_ON, callback_data="checkout:bonus"
        )
    sizes.append(2 if bonus_available else 1)
    builder.button(text=texts.BTN_CONFIRM, callback_data="checkout:confirm")
    builder.button(text=texts.BTN_CANCEL, callback_data="checkout:cancel")
    sizes += [1, 1]
    builder.adjust(*sizes)
    return builder.as_markup()


def back_to_confirm() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text=texts.BTN_BACK, callback_data="checkout:back")
    return builder.as_markup()


def cancel_only() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text=texts.BTN_CANCEL, callback_data="checkout:cancel")
    return builder.as_markup()


def delivery(pickup: bool = True) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text=texts.BTN_DELIVERY, callback_data="delivery:delivery")
    if pickup:
        builder.button(text=texts.BTN_PICKUP, callback_data="delivery:pickup")
    builder.button(text=texts.BTN_CANCEL, callback_data="checkout:cancel")
    builder.adjust(2, 1)
    return builder.as_markup()


def phone_request() -> ReplyKeyboardMarkup:
    builder = ReplyKeyboardBuilder()
    builder.button(text=texts.BTN_SEND_PHONE, request_contact=True)
    builder.button(text=texts.BTN_SKIP)
    builder.adjust(1, 1)
    return builder.as_markup(resize_keyboard=True, one_time_keyboard=True)
