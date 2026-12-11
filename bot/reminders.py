"""Abandoned-cart reminder: one message per forgotten cart, never a second one for the same lines."""

import asyncio
import logging
import sqlite3
from datetime import datetime, timedelta, timezone

from aiogram import Bot

from bot import texts
from bot.config import Config
from bot.db import repo
from bot.db.options import cart_lines
from bot.keyboards.orders import cart_reminder
from bot.money import format_price
from bot.notify import send_safe

log = logging.getLogger(__name__)

TIME_FORMAT = "%Y-%m-%d %H:%M:%S"
CHECK_EVERY_SECONDS = 600
# a cart older than this is not "forgotten an hour ago" but abandoned for good; switching the feature on must not
# message everybody who left in the spring
MAX_AGE_HOURS = 48


def due_users(conn: sqlite3.Connection, hours: int, now: datetime | None = None) -> list[int]:
    """Customers whose newest cart change is older than `hours`, still unreminded, with no order after it."""
    now = now or datetime.now(timezone.utc)
    cutoff = (now - timedelta(hours=hours)).strftime(TIME_FORMAT)
    oldest = (now - timedelta(hours=MAX_AGE_HOURS)).strftime(TIME_FORMAT)
    rows = conn.execute(
        """
        SELECT c.user_id FROM cart_items c
        GROUP BY c.user_id
        HAVING max(c.updated_at) <= ? AND max(c.updated_at) >= ?
           AND max(c.updated_at) > coalesce(max(c.reminded_at), '')
        """,
        (cutoff, oldest),
    ).fetchall()
    return [row["user_id"] for row in rows]


def mark_reminded(conn: sqlite3.Connection, user_id: int, now: datetime) -> None:
    """Stamped with the same clock due_users compares against, otherwise a cart is reminded again."""
    with conn:
        conn.execute(
            "UPDATE cart_items SET reminded_at = ? WHERE user_id = ?", (now.strftime(TIME_FORMAT), user_id)
        )


async def run_once(bot: Bot, conn: sqlite3.Connection, config: Config, now: datetime | None = None) -> int:
    """Sends the reminders that are due. Returns how many customers were messaged."""
    if config.cart_reminder_hours <= 0:
        return 0
    now = now or datetime.now(timezone.utc)
    sent = 0
    for user_id in due_users(conn, config.cart_reminder_hours, now):
        lines = cart_lines(conn, user_id)
        mark_reminded(conn, user_id, now)  # before sending: a crash must not turn into a message every ten minutes
        if not lines:
            continue
        total = sum(line["sum_kop"] for line in lines)
        text = texts.CART_REMINDER.format(
            shop=texts.esc(config.shop_name), count=sum(line["qty"] for line in lines), total=format_price(total)
        )
        if await send_safe(bot, user_id, text, reply_markup=cart_reminder()):
            sent += 1
    return sent


async def loop(bot: Bot, conn: sqlite3.Connection, config: Config) -> None:
    while True:
        try:
            expired = repo.expire_unpaid(conn)
            if expired:
                log.info("unpaid online orders cancelled: %s", expired)
            sent = await run_once(bot, conn, config)
            if sent:
                log.info("cart reminders sent: %s", sent)
        except Exception:  # a reminder bug must never take the bot down
            log.exception("cart reminder pass failed")
        await asyncio.sleep(CHECK_EVERY_SECONDS)
