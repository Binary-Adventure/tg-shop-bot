"""Search, favorites and the bonus screen: ways to reach a product that are not the category tree."""

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message

from bot import texts
from bot.config import Config
from bot.db import options
from bot.db import promo as promo_repo
from bot.keyboards import orders as kb
from bot.money import format_price

router = Router(name="browse")

MAX_QUERY = 60


class Search(StatesGroup):
    query = State()


@router.callback_query(F.data == "search")
async def ask_query(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(Search.query)
    await callback.message.edit_text(texts.SEARCH_ASK, reply_markup=kb.back_to_menu())
    await callback.answer()


@router.message(Search.query)
async def show_results(message: Message, state: FSMContext, conn) -> None:
    query = (message.text or "").strip()[:MAX_QUERY]
    found = options.search_products(conn, query, limit=10) if query else []
    if not found:
        await message.answer(texts.SEARCH_EMPTY.format(query=texts.esc(query)), reply_markup=kb.back_to_menu())
        return
    await state.clear()
    await message.answer(texts.SEARCH_TITLE.format(query=texts.esc(query)), reply_markup=kb.product_list(found))


@router.callback_query(F.data == "favorites")
async def show_favorites(callback: CallbackQuery, conn) -> None:
    rows = options.list_favorites(conn, callback.from_user.id)
    if not rows:
        await callback.message.edit_text(texts.FAVORITES_EMPTY, reply_markup=kb.back_to_menu())
    else:
        await callback.message.edit_text(texts.FAVORITES_TITLE, reply_markup=kb.product_list(rows))
    await callback.answer()


@router.callback_query(F.data == "bonus")
async def show_bonus(callback: CallbackQuery, conn, config: Config) -> None:
    balance = promo_repo.bonus_balance(conn, callback.from_user.id)
    await callback.message.edit_text(
        texts.BONUS_TITLE.format(balance=format_price(balance), percent=config.bonus_percent),
        reply_markup=kb.back_to_menu(),
    )
    await callback.answer()
