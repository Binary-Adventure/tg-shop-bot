"""The two updates Telegram sends around an invoice: the last check before charging, and the confirmation."""

import logging

from aiogram import Bot, F, Router
from aiogram.types import Message, PreCheckoutQuery

from bot import order_view, payments, texts
from bot.config import Config
from bot.db import repo
from bot.notify import send_safe

log = logging.getLogger(__name__)
router = Router(name="payment")

NOT_PAYABLE = "Заказ уже недоступен для оплаты."
AMOUNT_CHANGED = "Сумма заказа изменилась. Оформите заказ заново."


@router.pre_checkout_query()
async def pre_checkout(query: PreCheckoutQuery, conn, config: Config) -> None:
    """Telegram waits 10 seconds for this answer. Anything that does not match an unpaid order of this user is refused."""
    order_id = payments.order_id_from_payload(query.invoice_payload)
    order = repo.get_order(conn, order_id) if order_id else None
    if order is None or order["user_id"] != query.from_user.id or order["payment_status"] != "pending":
        await query.answer(ok=False, error_message=NOT_PAYABLE)
        return
    if not payments.amount_matches(
        order["payment_method"], order["total_kop"], query.total_amount, config.star_price_kop
    ):
        await query.answer(ok=False, error_message=AMOUNT_CHANGED)
        return
    await query.answer(ok=True)


@router.message(F.successful_payment)
async def paid(message: Message, conn, config: Config, bot: Bot) -> None:
    payment = message.successful_payment
    order_id = payments.order_id_from_payload(payment.invoice_payload)
    order = repo.get_order(conn, order_id) if order_id else None
    if order is None or order["user_id"] != message.from_user.id:
        return
    charge_id = payment.telegram_payment_charge_id
    # False on a repeated update: the admins must not get the same order twice
    if repo.mark_paid(conn, order_id, charge_id):
        await order_view.notify_admins(bot, conn, config, order_id)
        await message.answer(texts.PAY_DONE.format(number=order_id))
        return
    if order["payment_charge_id"] == charge_id:
        return  # the same update delivered again
    # Money was taken but the order cannot take it: it expired during the payment, or was paid by a second invoice.
    # Telegram will not retry this, so the owner must hear about it with the charge id to refund by hand.
    log.warning("payment without an open order: order=%s charge=%s currency=%s", order_id, charge_id, payment.currency)
    for admin_id in config.admin_ids:
        await send_safe(
            bot,
            admin_id,
            texts.PAY_LATE_ADMIN.format(
                number=order_id, amount=payment.total_amount, currency=texts.esc(payment.currency), charge=texts.esc(charge_id)
            ),
        )
    await message.answer(texts.PAY_LATE_BUYER.format(number=order_id))
