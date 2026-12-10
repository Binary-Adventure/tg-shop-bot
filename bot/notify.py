"""Sending that must never break the handler that called it."""

import logging

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError

log = logging.getLogger(__name__)


async def send_safe(bot: Bot, chat_id: int, text: str, **kwargs) -> bool:
    """False if Telegram refused (bot blocked, chat not found, network). The caller's own work is already done."""
    try:
        await bot.send_message(chat_id, text, **kwargs)
    except TelegramAPIError as exc:
        log.warning("send to %s failed: %s", chat_id, exc)
        return False
    return True
