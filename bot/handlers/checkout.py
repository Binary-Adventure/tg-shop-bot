import re

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message

from bot import order_view, payments, texts
from bot.config import PAYMENT_METHODS, Config
from bot.db import options, repo
from bot.db import promo as promo_repo
from bot.keyboards import checkout as kb
from bot.keyboards.menu import menu_for
from bot.money import format_price

router = Router(name="checkout")

PHONE_DIGITS = re.compile(r"\d")
MIN_DIGITS, MAX_DIGITS = 10, 15

DELIVERY, PICKUP = "delivery", "pickup"


class Checkout(StatesGroup):
    name = State()
    phone = State()
    comment = State()
    address = State()
    confirm = State()
    promo = State()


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


def cart_lines(conn, user_id: int) -> tuple[str, int, list[dict]]:
    """(текст корзины, сумма товаров в копейках, позиции для записи в заказ). price_kop включает опции."""
    items = [
        {
            "id": line["product_id"],
            "title": line["title"],
            "price_kop": line["unit_kop"],
            "qty": line["qty"],
            "option_ids": line["option_ids"],
            "options": line["options"],
        }
        for line in options.cart_lines(conn, user_id)
    ]
    body = "\n".join(
        texts.CART_LINE.format(
            title=texts.line_title(item["title"], item["options"]),
            qty=item["qty"],
            sum=format_price(item["price_kop"] * item["qty"]),
        )
        for item in items
    )
    return body, goods_total(items), items


def fee_for(config: Config, delivery_type: str) -> int:
    return config.delivery_fee_kop if delivery_type == DELIVERY else 0


def goods_total(items: list[dict]) -> int:
    return sum(item["price_kop"] * item["qty"] for item in items)


def delivery_label(delivery_type: str) -> str:
    return texts.DELIVERY_DELIVERY if delivery_type == DELIVERY else texts.DELIVERY_PICKUP


def methods_for(config: Config) -> tuple[str, ...]:
    """Payment methods the shop really offers: card needs a provider token, nothing configured means cash."""
    chosen = tuple(
        method
        for method in PAYMENT_METHODS
        if method in config.payment_methods and (method != payments.CARD or config.payment_provider_token)
    )
    return chosen or (payments.COD,)


def current_payment(data: dict, config: Config) -> str:
    methods = methods_for(config)
    payment = data.get("checkout_payment", methods[0])
    return payment if payment in methods else methods[0]


def pricing(data: dict, config: Config) -> tuple[int, int, int, int]:
    """(goods, fee, discount, bonus) in kopecks, from the data kept in the FSM state."""
    goods = goods_total(data.get("checkout_items") or [])
    discount = min(data.get("checkout_discount", 0), goods)
    bonus = 0
    if data.get("checkout_bonus"):
        bonus = promo_repo.max_bonus_spend(data.get("checkout_balance", 0), goods - discount)
    return goods, fee_for(config, data.get("checkout_delivery", PICKUP)), discount, bonus


@router.callback_query(F.data == "checkout")
async def ask_name(callback: CallbackQuery, state: FSMContext, conn, config: Config) -> None:
    body, total, items = cart_lines(conn, callback.from_user.id)
    if not items:
        await callback.answer(texts.CART_EMPTY, show_alert=True)
        return
    if total < config.min_order_kop:
        await callback.answer(
            texts.ORDER_TOO_SMALL.format(
                minimum=format_price(config.min_order_kop), total=format_price(total)
            ),
            show_alert=True,
        )
        return
    await state.update_data(
        checkout_items=items,
        checkout_body=body,
        checkout_balance=promo_repo.bonus_balance(conn, callback.from_user.id),
        checkout_promo=None,
        checkout_discount=0,
        checkout_bonus=False,
    )
    await state.set_state(Checkout.name)
    await callback.message.edit_text(texts.CHECKOUT_NAME, reply_markup=kb.skip_and_cancel(skip=False))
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


@router.message(Checkout.phone, F.text == texts.BTN_SKIP)
async def skip_phone_from_keyboard(message: Message, state: FSMContext) -> None:
    # the phone prompt carries a reply keyboard, so "skip" arrives as plain text, not as a callback
    await go_to_comment(message, state, "")


@router.message(Checkout.phone)
async def take_phone_from_text(message: Message, state: FSMContext) -> None:
    await save_phone(message, state, message.text or "")


async def save_phone(message: Message, state: FSMContext, raw: str) -> None:
    phone = normalise_phone(raw)
    if phone is None:
        await message.answer(texts.CHECKOUT_PHONE_BAD)
        return
    await go_to_comment(message, state, phone)


async def go_to_comment(message: Message, state: FSMContext, phone: str) -> None:
    await state.update_data(checkout_phone=phone)
    await state.set_state(Checkout.comment)
    await message.answer(texts.CHECKOUT_COMMENT, reply_markup=kb.skip_and_cancel())


@router.message(Checkout.comment)
async def take_comment(message: Message, state: FSMContext) -> None:
    await state.update_data(checkout_comment=(message.text or "").strip()[:400])
    await ask_delivery(message, state)


@router.callback_query(Checkout.phone, F.data == "checkout:skip")
async def skip_phone(callback: CallbackQuery, state: FSMContext) -> None:
    await go_to_comment(callback.message, state, "")
    await callback.answer()


@router.callback_query(Checkout.comment, F.data == "checkout:skip")
async def skip_comment(callback: CallbackQuery, state: FSMContext) -> None:
    await state.update_data(checkout_comment="")
    await ask_delivery(callback.message, state, answer=False)
    await callback.answer()


async def ask_delivery(message: Message, state: FSMContext, answer: bool = True) -> None:
    await state.set_state(Checkout.address)  # the next input is either the address or the choice
    send = message.answer if answer else message.edit_text
    await send(texts.CHECKOUT_DELIVERY, reply_markup=kb.delivery())


@router.callback_query(F.data == f"delivery:{PICKUP}")
async def choose_pickup(callback: CallbackQuery, state: FSMContext, config: Config) -> None:
    if not config.pickup_enabled:
        await callback.answer(texts.PICKUP_DISABLED, show_alert=True)
        return
    await state.update_data(checkout_delivery=PICKUP, checkout_address="")
    await show_confirm(callback.message, state, config, answer=False)
    await callback.answer()


@router.callback_query(F.data == f"delivery:{DELIVERY}")
async def choose_delivery(callback: CallbackQuery, state: FSMContext) -> None:
    await state.update_data(checkout_delivery=DELIVERY)
    await callback.message.edit_text(texts.CHECKOUT_ADDRESS, reply_markup=kb.cancel_only())
    await callback.answer()


@router.message(Checkout.address)
async def take_address(message: Message, state: FSMContext, config: Config) -> None:
    data = await state.get_data()
    if data.get("checkout_delivery") != DELIVERY:
        # typing instead of choosing: show the choice again
        await ask_delivery(message, state)
        return
    address = (message.text or "").strip()
    if len(address) < 5:
        await message.answer(texts.CHECKOUT_ADDRESS_SHORT, reply_markup=kb.cancel_only())
        return
    await state.update_data(checkout_address=address[:200])
    await show_confirm(message, state, config)


@router.callback_query(F.data == "checkout:cancel")
async def cancel(callback: CallbackQuery, state: FSMContext, conn, config: Config) -> None:
    await state.clear()
    await callback.message.edit_text(
        texts.CHECKOUT_CANCELLED,
        reply_markup=menu_for(conn, config, callback.from_user.id),
    )
    await callback.answer()


def confirm_text(data: dict, config: Config) -> str:
    goods, fee, discount, bonus = pricing(data, config)
    return texts.CHECKOUT_CONFIRM.format(
        body=data.get("checkout_body", ""),
        name=texts.esc(data.get("checkout_name", "")),
        phone=texts.esc(data.get("checkout_phone", "")) or texts.ORDER_SKIPPED,
        comment=texts.esc(data.get("checkout_comment", "")) or texts.ORDER_SKIPPED,
        delivery=delivery_label(data.get("checkout_delivery", PICKUP)),
        address=texts.esc(data.get("checkout_address", "")) or texts.ORDER_SKIPPED,
        goods=format_price(goods),
        fee=format_price(fee),
        extras=texts.order_extras(
            discount, data.get("checkout_promo"), bonus, current_payment(data, config)
        ),
        total=format_price(promo_repo.price_order(goods, fee, discount, bonus)),
    )


async def show_confirm(
    message: Message, state: FSMContext, config: Config, answer: bool = True
) -> None:
    data = await state.get_data()
    await state.set_state(Checkout.confirm)
    send = message.answer if answer else message.edit_text
    await send(
        confirm_text(data, config),
        reply_markup=kb.confirm(
            methods=methods_for(config),
            payment=current_payment(data, config),
            bonus_available=data.get("checkout_balance", 0) > 0,
            bonus_on=bool(data.get("checkout_bonus")),
            promo=data.get("checkout_promo"),
        ),
    )


@router.callback_query(F.data.startswith("checkout:pay:"))
async def choose_payment(callback: CallbackQuery, state: FSMContext, config: Config) -> None:
    method = callback.data.split(":")[2]
    if method not in methods_for(config):
        await callback.answer()
        return
    await state.update_data(checkout_payment=method)
    await show_confirm(callback.message, state, config, answer=False)
    await callback.answer()


@router.callback_query(F.data == "checkout:bonus")
async def toggle_bonus(callback: CallbackQuery, state: FSMContext, config: Config) -> None:
    data = await state.get_data()
    if data.get("checkout_balance", 0) <= 0:
        await callback.answer(texts.BONUS_NONE, show_alert=True)
        return
    await state.update_data(checkout_bonus=not data.get("checkout_bonus"))
    await show_confirm(callback.message, state, config, answer=False)
    await callback.answer()


@router.callback_query(F.data == "checkout:promo")
async def ask_promo(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(Checkout.promo)
    await callback.message.edit_text(texts.PROMO_ASK, reply_markup=kb.back_to_confirm())
    await callback.answer()


@router.callback_query(F.data == "checkout:back")
async def back_to_confirm(callback: CallbackQuery, state: FSMContext, config: Config) -> None:
    await show_confirm(callback.message, state, config, answer=False)
    await callback.answer()


@router.callback_query(F.data == "checkout:promo_off")
async def drop_promo(callback: CallbackQuery, state: FSMContext, config: Config) -> None:
    await state.update_data(checkout_promo=None, checkout_discount=0)
    await show_confirm(callback.message, state, config, answer=False)
    await callback.answer()


@router.message(Checkout.promo)
async def take_promo(message: Message, state: FSMContext, conn, config: Config) -> None:
    data = await state.get_data()
    goods = goods_total(data.get("checkout_items") or [])
    code = promo_repo.normalise_code(message.text or "")
    discount, reason = promo_repo.check_promo(conn, code, goods)
    if reason:
        await message.answer(texts.PROMO_ERRORS[reason], reply_markup=kb.back_to_confirm())
        return
    await state.update_data(checkout_promo=code, checkout_discount=discount)
    await show_confirm(message, state, config)


def invoice_lines(items: list[dict], fee: int, discount: int, bonus: int) -> list[tuple[str, int]]:
    lines = [(f"{item['title']} × {item['qty']}", item["price_kop"] * item["qty"]) for item in items]
    if fee:
        lines.append(("Доставка", fee))
    if discount:
        lines.append(("Скидка", -discount))
    if bonus:
        lines.append(("Бонусы", -bonus))
    return lines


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
    delivery_type = data.get("checkout_delivery", PICKUP)
    address = data.get("checkout_address", "") if delivery_type == DELIVERY else ""
    goods = goods_total(items)
    fee = fee_for(config, delivery_type)

    # the promo and the bonus balance are checked again here: they may have changed since the screen was drawn
    promo_code = data.get("checkout_promo")
    discount = 0
    if promo_code:
        discount, reason = promo_repo.check_promo(conn, promo_code, goods)
        if reason:
            await drop_promo_with_alert(callback, state, config, reason)
            return
    bonus = 0
    if data.get("checkout_bonus"):
        bonus = promo_repo.max_bonus_spend(promo_repo.bonus_balance(conn, user.id), goods - discount)
    total = promo_repo.price_order(goods, fee, discount, bonus)
    payment = current_payment(data, config)
    if total <= 0:
        payment = payments.COD  # nothing to charge: Telegram refuses a zero invoice

    # A double tap runs two handlers that both read the same state before either clears it. create_order empties
    # the cart in its transaction, so the second one sees an empty cart here and stops instead of ordering twice.
    if not options.cart_lines(conn, user.id):
        await callback.answer(texts.CART_EMPTY, show_alert=True)
        return

    repo.upsert_user(conn, user.id, user.username, user.first_name)
    try:
        order_id = repo.create_order(
            conn,
            user.id,
            data.get("checkout_name", ""),
            data.get("checkout_phone", ""),
            data.get("checkout_comment", ""),
            items,
            delivery_type=delivery_type,
            address=address,
            delivery_fee_kop=fee,
            payment_method=payment,
            promo_code=promo_code,
            discount_kop=discount,
            bonus_spent_kop=bonus,
        )
    except ValueError:
        # the last use of the promo went to someone else between the check and the order
        await drop_promo_with_alert(callback, state, config, "used_up")
        return
    body = data.get("checkout_body", "")
    await state.clear()

    if payment != payments.COD:
        try:
            await bot.send_invoice(
                chat_id=user.id,
                **payments.invoice_kwargs(
                    payment,
                    order_id,
                    config.shop_name,
                    invoice_lines(items, fee, discount, bonus),
                    config.star_price_kop,
                    config.payment_provider_token,
                ),
            )
        except (TelegramAPIError, ValueError):
            repo.cancel_unpaid(conn, order_id)
            # create_order emptied the cart; the customer must not lose it because Telegram refused the invoice
            for item in items:
                options.add_to_cart(conn, user.id, item["id"], item["option_ids"], item["qty"])
            await callback.message.edit_text(
                texts.PAY_FAILED, reply_markup=menu_for(conn, config, user.id)
            )
            await callback.answer()
            return
        await callback.message.edit_text(
            texts.PAY_WAITING.format(number=order_id), reply_markup=menu_for(conn, config, user.id, empty_cart=True)
        )
        await callback.answer()
        return

    # the order is already saved: a missing or blocked admin must not break the confirmation,
    # and the admins are told before the customer's message is edited, so a failed edit cannot hide the order
    await order_view.notify_admins(bot, conn, config, order_id)
    await callback.message.edit_text(
        texts.ORDER_CREATED.format(
            number=order_id,
            body=body,
            goods=format_price(goods),
            fee=format_price(fee),
            extras=texts.order_extras(discount, promo_code, bonus, payment),
            total=format_price(total),
            delivery=delivery_label(delivery_type),
            address=texts.esc(address) or texts.ORDER_SKIPPED,
            phone=texts.esc(data.get("checkout_phone", "")) or texts.ORDER_SKIPPED,
        ),
        reply_markup=menu_for(conn, config, user.id, empty_cart=True),
    )
    await callback.answer()


async def drop_promo_with_alert(callback: CallbackQuery, state: FSMContext, config: Config, reason: str) -> None:
    await state.update_data(checkout_promo=None, checkout_discount=0)
    await callback.answer(texts.PROMO_ERRORS[reason], show_alert=True)
    await show_confirm(callback.message, state, config, answer=False)
