"""Owner tools beyond orders and products: promo codes, mailings, product options, the web panel link."""

import asyncio
import sqlite3

from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, LinkPreviewOptions, Message

from bot import broadcast, screen, texts
from bot.admin_parse import parse_option_group, parse_promo
from bot.config import Config
from bot.db import options, repo
from bot.db import promo as promo_repo
from bot.handlers.admin import IsAdmin
from bot.keyboards import admin as kb
from bot.money import format_price
from bot.web import auth

router = Router(name="admin_shop")

# a task nobody references can be garbage collected half-way; the set keeps running mailings alive
_running: set[asyncio.Task] = set()


class NewPromo(StatesGroup):
    line = State()


class Cast(StatesGroup):
    content = State()


class NewGroup(StatesGroup):
    line = State()


def promo_line(row) -> str:
    value = f"{row['value']}%" if row["kind"] == "percent" else format_price(row["value"])
    limit = f" из {row['max_uses']}" if row["max_uses"] else ""
    state = "" if row["is_active"] else " (выключен)"
    return texts.ADMIN_PROMO_LINE.format(
        code=texts.esc(row["code"]), value=value, used=row["used_count"], limit=limit, state=state
    )


async def render_promos(message, conn) -> None:
    rows = promo_repo.list_promos(conn)
    lines = "\n".join(promo_line(row) for row in rows) or texts.ADMIN_PROMOS_EMPTY
    await message.edit_text(texts.ADMIN_PROMOS_TITLE.format(lines=lines), reply_markup=kb.promos(rows))


@router.callback_query(F.data == "admin:promos", IsAdmin())
async def show_promos(callback: CallbackQuery, conn) -> None:
    await render_promos(callback.message, conn)
    await callback.answer()


@router.callback_query(F.data.startswith("admin:promotog:"), IsAdmin())
async def toggle_promo(callback: CallbackQuery, conn) -> None:
    code = callback.data.split(":", 2)[2]
    row = conn.execute("SELECT is_active FROM promo_codes WHERE code = ?", (code,)).fetchone()
    if row is not None:
        promo_repo.set_promo_active(conn, code, not row["is_active"])
    await render_promos(callback.message, conn)
    await callback.answer()


@router.callback_query(F.data == "admin:promonew", IsAdmin())
async def ask_promo(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(NewPromo.line)
    await callback.message.edit_text(texts.ADMIN_PROMO_ASK, reply_markup=kb.cancel_only())
    await callback.answer()


@router.message(NewPromo.line, IsAdmin())
async def save_promo(message: Message, state: FSMContext, conn) -> None:
    promo = parse_promo(message.text or "")
    if promo is None:
        await message.answer(texts.ADMIN_PROMO_BAD, reply_markup=kb.cancel_only())
        return
    try:
        promo_repo.create_promo(conn, **promo)
    except sqlite3.IntegrityError:
        await message.answer(texts.ADMIN_PROMO_EXISTS, reply_markup=kb.cancel_only())
        return
    await state.clear()
    rows = promo_repo.list_promos(conn)
    await message.answer(
        texts.ADMIN_PROMO_SAVED.format(code=texts.esc(promo["code"])), reply_markup=kb.promos(rows)
    )


@router.callback_query(F.data == "admin:cast", IsAdmin())
async def ask_cast(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(Cast.content)
    await callback.message.edit_text(texts.ADMIN_CAST_ASK, reply_markup=kb.cancel_only())
    await callback.answer()


@router.message(Cast.content, IsAdmin())
async def preview_cast(message: Message, state: FSMContext, conn) -> None:
    text = (message.text or message.caption or "").strip()
    if not text:
        await message.answer(texts.ADMIN_CAST_BAD, reply_markup=kb.cancel_only())
        return
    photo = message.photo[-1].file_id if message.photo else None
    await state.update_data(cast_text=text[: broadcast.MAX_TEXT], cast_photo=photo)
    count = len(broadcast.recipients(conn))
    await message.answer(
        texts.ADMIN_CAST_PREVIEW.format(text=texts.esc(text[:1000]), count=count),
        reply_markup=kb.cast_confirm(count),
    )


async def run_broadcast(bot: Bot, conn, admin_id: int, text: str, photo: str | None, delay: float | None = None) -> None:
    sent, failed = await broadcast.send_all(bot, conn, text, photo, **({} if delay is None else {"delay": delay}))
    await bot.send_message(admin_id, texts.ADMIN_CAST_DONE.format(sent=sent, failed=failed))


@router.callback_query(F.data == "admin:castgo", IsAdmin())
async def start_cast(callback: CallbackQuery, state: FSMContext, conn, bot: Bot) -> None:
    data = await state.get_data()
    await state.clear()
    if not data.get("cast_text"):
        await callback.answer(texts.ADMIN_CAST_LOST, show_alert=True)
        return
    task = asyncio.create_task(
        run_broadcast(bot, conn, callback.from_user.id, data["cast_text"], data.get("cast_photo"))
    )
    _running.add(task)
    task.add_done_callback(_running.discard)
    await callback.message.edit_text(texts.ADMIN_CAST_STARTED)
    await callback.answer()


def options_text(conn, product) -> str:
    groups = options.list_groups(conn, product["id"])
    lines = []
    for group in groups:
        marks = ("обязательный выбор" if group["required"] else "по желанию") + (
            ", можно несколько" if group["kind"] == "multi" else ""
        )
        items = ", ".join(
            texts.esc(o["title"]) + (f" +{format_price(o['price_delta_kop'])}" if o["price_delta_kop"] else "")
            for o in group["options"]
        )
        lines.append(f"<b>{texts.esc(group['title'])}</b> ({marks}): {items}")
    return texts.ADMIN_OPTIONS_TITLE.format(
        title=texts.esc(product["title"]), groups="\n".join(lines) or texts.ADMIN_OPTIONS_NONE
    ), bool(groups)


async def render_options(message, conn, product_id: int) -> bool:
    product = repo.get_product_any(conn, product_id)
    if product is None:
        return False
    text, has_groups = options_text(conn, product)
    await screen.show(message, text, reply_markup=kb.options_menu(product_id, has_groups))
    return True


@router.callback_query(F.data.startswith("admin:opts:"), IsAdmin())
async def show_options(callback: CallbackQuery, conn) -> None:
    if not await render_options(callback.message, conn, int(callback.data.split(":")[2])):
        await callback.answer(texts.PRODUCT_GONE, show_alert=True)
        return
    await callback.answer()


@router.callback_query(F.data.startswith("admin:optadd:"), IsAdmin())
async def ask_group(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(NewGroup.line)
    await state.update_data(group_product=int(callback.data.split(":")[2]))
    await callback.message.edit_text(texts.ADMIN_OPTIONS_ASK, reply_markup=kb.cancel_only())
    await callback.answer()


@router.message(NewGroup.line, IsAdmin())
async def save_group(message: Message, state: FSMContext, conn) -> None:
    group = parse_option_group(message.text or "")
    if group is None:
        await message.answer(texts.ADMIN_OPTIONS_BAD, reply_markup=kb.cancel_only())
        return
    data = await state.get_data()
    product = repo.get_product_any(conn, int(data.get("group_product", 0)))
    await state.clear()
    if product is None:
        await message.answer(texts.PRODUCT_GONE)
        return
    group_id = options.add_group(conn, product["id"], group["title"], group["kind"], group["required"])
    for title, delta in group["options"]:
        options.add_option(conn, group_id, title, delta)
    text, has_groups = options_text(conn, product)
    await message.answer(
        texts.ADMIN_OPTIONS_SAVED.format(title=texts.esc(group["title"])) + "\n\n" + text,
        reply_markup=kb.options_menu(product["id"], has_groups),
    )


@router.callback_query(F.data.startswith("admin:optclear:"), IsAdmin())
async def clear_options(callback: CallbackQuery, conn) -> None:
    product_id = int(callback.data.split(":")[2])
    options.clear_groups(conn, product_id)
    await render_options(callback.message, conn, product_id)
    await callback.answer(texts.ADMIN_OPTIONS_CLEARED)


@router.callback_query(F.data == "admin:web", IsAdmin())
async def web_link(callback: CallbackQuery, conn, config: Config) -> None:
    if not config.webapp_url:
        await callback.answer(texts.ADMIN_WEB_OFF, show_alert=True)
        return
    token = auth.issue_login_token(conn, callback.from_user.id)
    # no preview: Telegram fetches a previewed link itself, and that GET would burn the one-time token
    await callback.message.answer(
        texts.ADMIN_WEB_LINK.format(url=f"{config.webapp_url}/admin/login?token={token}"),
        link_preview_options=LinkPreviewOptions(is_disabled=True),
    )
    await callback.answer()
