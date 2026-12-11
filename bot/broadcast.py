"""Mailing to every customer. Telegram allows about 30 messages a second to different chats; we stay under it."""

import asyncio
import logging
import sqlite3

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError, TelegramRetryAfter

log = logging.getLogger(__name__)

DELAY_SECONDS = 0.05  # 20 messages a second
MAX_TEXT = 4000


def recipients(conn: sqlite3.Connection) -> list[int]:
    return [row["tg_id"] for row in conn.execute("SELECT tg_id FROM users ORDER BY tg_id")]


async def _send(bot: Bot, chat_id: int, text: str, photo: str | None) -> bool:
    for attempt in (1, 2):
        try:
            if photo:
                await bot.send_photo(chat_id, photo, caption=text[:1024])
            else:
                await bot.send_message(chat_id, text)
            return True
        except TelegramRetryAfter as exc:
            if attempt == 2:
                return False
            await asyncio.sleep(exc.retry_after)
        except TelegramAPIError as exc:  # blocked the bot, deactivated, chat not found
            log.info("broadcast to %s failed: %s", chat_id, exc)
            return False
    return False


async def send_all(
    bot: Bot, conn: sqlite3.Connection, text: str, photo: str | None = None, delay: float = DELAY_SECONDS
) -> tuple[int, int]:
    """(sent, failed). The mailing is recorded first and finished at the end, so a crash leaves a visible 'sending'."""
    text = text.strip()[:MAX_TEXT]
    if not text:
        raise ValueError("empty broadcast")
    with conn:
        broadcast_id = conn.execute(
            "INSERT INTO broadcasts (text, photo_file_id) VALUES (?, ?)", (text, photo)
        ).lastrowid
    sent = failed = 0
    for chat_id in recipients(conn):
        if await _send(bot, chat_id, text, photo):
            sent += 1
        else:
            failed += 1
        if delay:
            await asyncio.sleep(delay)
    with conn:
        conn.execute(
            "UPDATE broadcasts SET status = 'done', sent = ?, failed = ? WHERE id = ?", (sent, failed, broadcast_id)
        )
    return sent, failed
