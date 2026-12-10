import re

from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message

from bot import cart as cart_rules
from bot import texts
from bot.config import Config
from bot.db import repo
from bot.keyboards import checkout as kb
from bot.keyboards.menu import main_menu
from bot.money import format_price

router = Router(name="checkout")

PHONE_DIGITS = re.compile(r"\d")
MIN_DIGITS, MAX_DIGITS = 10, 15


class Checkout(StatesGroup):
    name = State()
    phone = State()
    comment = State()
    confirm = State()


def normalise_phone(raw: str) -> str | None:
    """'8 (912) 345-67-89' -> '+79123456789'. None if the digits do not add up."""
    digits = "".join(PHONE_DIGITS.findall(raw))
    if not (MIN_DIGITS <= len(digits) <= MAX_DIGITS):
        return None
    if raw.strip().startswith("+"):
        return "+" + digits
    if len(digits) == 11 and digits[0] in "78":
        return "+7" + digits[1:]
    return digits


async def cart_lines(state, conn) -> tuple[str, int, list[dict]]:
    """(текст корзины, сумма в копейках, позиции для записи в заказ)."""
    cart = await cart_rules.load(state)
    products = repo.get_products(conn, list(cart))
    prices = {row["id"]: row["price_kop"] for row in products}
    items = [
        {"id": row["id"], "title": row["title"], "price_kop": row["price_kop"], "qty": cart[row["id"]]}
        for row in products
        if row["id"] in cart
    ]
    body = "\n".join(
        texts.CART_LINE.format(
            title=texts.esc(item["title"]),
            qty=item["qty"],
            sum=format_price(item["price_kop"] * item["qty"]),
        )
        for item in items
    )
    return body, cart_rules.total_kop(cart, prices), items


@router.callback_query(F.data == "checkout")
async def ask_name(callback: CallbackQuery, state: FSMContext, conn) -> None:
    body, total, items = await cart_lines(state, conn)
    if not items:
        await callback.answer(texts.CART_EMPTY, show_alert=True)
        return
    await state.update_data(checkout_items=items, checkout_total=total, checkout_body=body)
    await state.set_state(Checkout.name)
    await callback.message.answer(texts.CHECKOUT_NAME, reply_markup=kb.skip_and_cancel(skip=False))
    await callback.answer()


@router.message(Checkout.name)
async def take_name(message: Message, state: FSMContext) -> None:
    name = (message.text or "").strip()
    if len(name) < 2:
        await message.answer(texts.CHECKOUT_NAME_BAD, reply_markup=kb.skip_and_cancel(skip=False))
        return
    await state.update_data(checkout_name=name[:80])
    await state.set_state(Checkout.phone)
    await message.answer(texts.CHECKOUT_PHONE, reply_markup=kb.phone_request())


@router.message(Checkout.phone, F.contact)
async def take_phone_from_contact(message: Message, state: FSMContext) -> None:
    await save_phone(message, state, message.contact.phone_number)


@router.message(Checkout.phone)
async def take_phone_from_text(message: Message, state: FSMContext) -> None:
    await save_phone(message, state, message.text or "")


async def save_phone(message: Message, state: FSMContext, raw: str) -> None:
    phone = normalise_phone(raw)
    if phone is None:
        await message.answer(texts.CHECKOUT_PHONE_BAD)
        return
    await state.update_data(checkout_phone=phone)
    await state.set_state(Checkout.comment)
    await message.answer(texts.CHECKOUT_COMMENT, reply_markup=kb.skip_and_cancel())


@router.message(Checkout.comment)
async def take_comment(message: Message, state: FSMContext) -> None:
    await state.update_data(checkout_comment=(message.text or "").strip()[:400])
    await show_confirm(message, state)


@router.callback_query(Checkout.phone, F.data == "checkout:skip")
async def skip_phone(callback: CallbackQuery, state: FSMContext) -> None:
    await state.update_data(checkout_phone="")
    await state.set_state(Checkout.comment)
    await callback.message.answer(texts.CHECKOUT_COMMENT, reply_markup=kb.skip_and_cancel())
    await callback.answer()


@router.callback_query(Checkout.comment, F.data == "checkout:skip")
async def skip_comment(callback: CallbackQuery, state: FSMContext) -> None:
    await state.update_data(checkout_comment="")
    await show_confirm(callback.message, state, answer=False)
    await callback.answer()


@router.callback_query(F.data == "checkout:cancel")
async def cancel(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await callback.message.answer(
        texts.CHECKOUT_CANCELLED, reply_markup=main_menu(await cart_count(state))
    )
    await callback.answer()


async def cart_count(state: FSMContext) -> int:
    return cart_rules.item_count(await cart_rules.load(state))


async def show_confirm(message: Message, state: FSMContext, answer: bool = True) -> None:
    data = await state.get_data()
    await state.set_state(Checkout.confirm)
    await message.answer(
        texts.CHECKOUT_CONFIRM.format(
            body=data.get("checkout_body", ""),
            name=texts.esc(data.get("checkout_name", "")),
            phone=texts.esc(data.get("checkout_phone", "")) or texts.ORDER_SKIPPED,
            comment=texts.esc(data.get("checkout_comment", "")) or texts.ORDER_SKIPPED,
        ),
        reply_markup=kb.confirm(),
    )


@router.callback_query(F.data == "checkout:confirm")
async def confirm(
    callback: CallbackQuery, state: FSMContext, conn, config: Config, bot: Bot
) -> None:
    data = await state.get_data()
    items = data.get("checkout_items") or []
    if not items:
        await callback.answer(texts.CART_EMPTY, show_alert=True)
        await state.clear()
        return

    user = callback.from_user
    repo.upsert_user(conn, user.id, user.username, user.first_name)
    order_id = repo.create_order(
        conn,
        user.id,
        data.get("checkout_name", ""),
        data.get("checkout_phone", ""),
        data.get("checkout_comment", ""),
        items,
    )
    total = data.get("checkout_total", 0)
    body = data.get("checkout_body", "")

    await state.clear()
    await cart_rules.save(state, {})
    await callback.message.answer(
        texts.ORDER_CREATED.format(
            number=order_id,
            body=body,
            total=format_price(total),
            phone=texts.esc(data.get("checkout_phone", "")) or texts.ORDER_SKIPPED,
        ),
        reply_markup=main_menu(0),
    )
    await callback.answer()

    customer = f"@{user.username}" if user.username else str(user.id)
    note = texts.ADMIN_NEW_ORDER.format(
        number=order_id,
        body=body,
        total=format_price(total),
        name=texts.esc(data.get("checkout_name", "")),
        phone=texts.esc(data.get("checkout_phone", "")) or texts.ORDER_SKIPPED,
        comment=texts.esc(data.get("checkout_comment", "")) or texts.ORDER_SKIPPED,
        customer=texts.esc(customer),
    )
    for admin_id in config.admin_ids:
        await bot.send_message(admin_id, note)
