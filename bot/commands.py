"""Telegram command menu. /start is for everybody; /admin is shown only in the chats of ADMIN_IDS,
so customers do not see a service command they cannot use."""

import logging

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError
from aiogram.types import BotCommand, BotCommandScopeChat, BotCommandScopeDefault

from bot import texts
from bot.config import Config

log = logging.getLogger(__name__)

START_COMMAND = BotCommand(command="start", description=texts.CMD_START)
ADMIN_COMMAND = BotCommand(command="admin", description=texts.CMD_ADMIN)


async def set_admin_commands(bot: Bot, chat_id: int) -> bool:
    """False if Telegram refused. The chat scope only works once the admin has opened a chat with the bot."""
    try:
        await bot.set_my_commands(
            [START_COMMAND, ADMIN_COMMAND], scope=BotCommandScopeChat(chat_id=chat_id)
        )
    except TelegramAPIError as exc:
        log.warning("set_my_commands for admin %s failed: %s", chat_id, exc)
        return False
    return True


async def set_commands(bot: Bot, config: Config) -> None:
    try:
        await bot.set_my_commands([START_COMMAND], scope=BotCommandScopeDefault())
    except TelegramAPIError as exc:
        log.warning("set_my_commands (default) failed: %s", exc)
    for admin_id in config.admin_ids:
        await set_admin_commands(bot, admin_id)
