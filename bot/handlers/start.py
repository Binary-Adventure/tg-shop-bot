from aiogram import Bot, F, Router
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from bot import cart as cart_rules
from bot import texts
from bot.commands import set_admin_commands
from bot.config import Config
from bot.db import repo
from bot.keyboards.menu import main_menu

router = Router(name="start")


@router.message(CommandStart())
async def start(message: Message, state: FSMContext, conn, config: Config, bot: Bot) -> None:
    await cart_rules.clear_keep_cart(state)
    user = message.from_user
    if user is not None:
        # заодно даёт узнать telegram id нового человека: он попадает в таблицу users
        repo.upsert_user(conn, user.id, user.username, user.first_name)
        if user.id in config.admin_ids:
            # the chat-scoped menu cannot be set before the admin has written to the bot, so retry here
            await set_admin_commands(bot, user.id)
    await message.answer(
        texts.MAIN_MENU.format(shop=texts.esc(config.shop_name)),
        reply_markup=main_menu(await cart_rules.count(state)),
    )


@router.callback_query(F.data == "menu")
async def back_to_menu(callback: CallbackQuery, state: FSMContext, config: Config) -> None:
    await callback.message.edit_text(
        texts.MAIN_MENU.format(shop=texts.esc(config.shop_name)),
        reply_markup=main_menu(await cart_rules.count(state)),
    )
    await callback.answer()


@router.callback_query(F.data == "noop")
async def noop(callback: CallbackQuery) -> None:
    await callback.answer()
