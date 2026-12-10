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


def confirm() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text=texts.BTN_CONFIRM, callback_data="checkout:confirm")
    builder.button(text=texts.BTN_CANCEL, callback_data="checkout:cancel")
    builder.adjust(1, 1)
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
