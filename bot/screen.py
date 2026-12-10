"""Replace the screen under an inline button, whether it is a text message or a photo card.

Telegram cannot turn a text message into a photo or back (edit_text fails on a photo, edit_media needs a
photo), so a change of kind sends a new message and deletes the old one. The same kind is edited in place.
"""

import logging
from collections.abc import Callable

from aiogram.exceptions import TelegramAPIError, TelegramBadRequest
from aiogram.types import InlineKeyboardMarkup, InputMediaPhoto, Message

log = logging.getLogger(__name__)

CAPTION_LIMIT = 1024
ELLIPSIS = "…"


def fit_caption(build: Callable[[str], str], description: str) -> str:
    """build(description) -> finished caption. Cuts the description until the caption fits a photo caption.

    build() escapes HTML, so the cut is made on the raw text and an entity is never split in half.
    """
    text = build(description)
    if len(text) <= CAPTION_LIMIT:
        return text
    # binary search for the longest cut that fits: escaping makes the caption length uneven per character
    low, high = 0, len(description)
    while high - low > 1:
        middle = (low + high) // 2
        if len(build(description[:middle].rstrip() + ELLIPSIS)) <= CAPTION_LIMIT:
            low = middle
        else:
            high = middle
    return build(description[:low].rstrip() + ELLIPSIS) if low else build("")


async def _delete(message: Message) -> None:
    try:
        await message.delete()
    except TelegramAPIError as exc:
        log.warning("could not delete the old screen: %s", exc)


async def show(
    message: Message, text: str, reply_markup: InlineKeyboardMarkup | None = None, photo: str | None = None
) -> None:
    """Put the screen in place of the message a button was pressed on.

    If Telegram refuses the photo (a file_id of another bot, a removed file), the screen is shown as text.
    """
    on_photo = bool(getattr(message, "photo", None))
    if photo:
        try:
            if on_photo:
                await message.edit_media(InputMediaPhoto(media=photo, caption=text), reply_markup=reply_markup)
            else:
                await message.answer_photo(photo, caption=text, reply_markup=reply_markup)
                await _delete(message)
            return
        except TelegramBadRequest as exc:
            if "message is not modified" in str(exc):
                raise
            log.warning("photo refused, showing text instead: %s", exc)
    if on_photo:
        await message.answer(text, reply_markup=reply_markup)
        await _delete(message)
    else:
        await message.edit_text(text, reply_markup=reply_markup)
