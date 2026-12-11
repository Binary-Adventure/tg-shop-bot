import asyncio
from dataclasses import replace
from types import SimpleNamespace

from aiogram.exceptions import TelegramBadRequest
from aiogram.methods import SendInvoice

from bot.db import options, repo
from bot.db import promo as promo_repo
from bot.db.demo import seed_demo_catalogue
from bot.handlers import checkout as co
from bot.handlers import payment as pay
from fakes import FakeBot, FakeCallback, FakeMessage, FakeUser, buttons, invoke, make_config, make_state
from test_checkout import choose, fill_cart, to_delivery_choice


class InvoiceBot(FakeBot):
    def __init__(self, refuse=False, **kwargs):
        super().__init__(**kwargs)
        self.invoices = []
        self.refuse = refuse

    async def send_invoice(self, chat_id, **kwargs):
        if self.refuse:
            raise TelegramBadRequest(SendInvoice(chat_id=chat_id, **kwargs), "Bad Request: invalid")
        self.invoices.append((chat_id, kwargs))


class FakeQuery:
    def __init__(self, payload, user_id=7, amount=0):
        self.invoice_payload = payload
        self.from_user = FakeUser(user_id)
        self.total_amount = amount
        self.result = None

    async def answer(self, ok, error_message=None):
        self.result = (ok, error_message)


def online_config(**extra):
    base = make_config()
    return replace(
        base, payment_methods=frozenset({"cod", "card", "stars"}), payment_provider_token="381764678:TEST:1", **extra
    )


def reach_confirm(conn, config, user_id=7):
    state, comment = to_delivery_choice(conn, user_id, config)
    invoke(co.take_comment, message=comment, state=state)
    choose(state, "delivery:pickup", user_id, config)
    return state


def press_confirm(conn, state, config, bot, user_id=7):
    callback = FakeCallback("checkout:confirm", message=FakeMessage(), user=FakeUser(user_id))
    invoke(co.confirm, callback=callback, state=state, conn=conn, config=config, bot=bot)
    return callback


def test_card_order_sends_an_invoice_and_stays_hidden_from_the_admin(conn):
    seed_demo_catalogue(conn)
    config = online_config()
    state = reach_confirm(conn, config)
    invoke(co.choose_payment, callback=FakeCallback("checkout:pay:card"), state=state, config=config)
    bot = InvoiceBot()
    press_confirm(conn, state, config, bot)

    assert len(bot.invoices) == 1 and bot.invoices[0][1]["currency"] == "RUB"
    assert bot.sent == []  # the admins hear about the order only after the payment
    assert repo.count_orders(conn, "new") == 0
    assert repo.get_order(conn, 1)["payment_status"] == "pending"


def test_payment_confirmation_notifies_the_admins_once(conn):
    seed_demo_catalogue(conn)
    config = online_config()
    state = reach_confirm(conn, config)
    invoke(co.choose_payment, callback=FakeCallback("checkout:pay:stars"), state=state, config=config)
    bot = InvoiceBot()
    press_confirm(conn, state, config, bot)

    def paid_message():
        message = FakeMessage(user=FakeUser(7))
        message.successful_payment = SimpleNamespace(invoice_payload="order:1", telegram_payment_charge_id="ch1")
        return message

    for _ in range(2):  # Telegram may repeat the update
        invoke(pay.paid, message=paid_message(), conn=conn, config=config, bot=bot)
    assert sorted(chat for chat, _ in bot.sent) == [111, 222]
    assert repo.count_orders(conn, "new") == 1


def test_pre_checkout_refuses_a_foreign_unknown_or_changed_order(conn):
    seed_demo_catalogue(conn)
    config = online_config()
    state = reach_confirm(conn, config)
    invoke(co.choose_payment, callback=FakeCallback("checkout:pay:card"), state=state, config=config)
    press_confirm(conn, state, config, InvoiceBot())
    total = repo.get_order(conn, 1)["total_kop"]

    def ask(payload, user_id=7, amount=total):
        query = FakeQuery(payload, user_id, amount)
        invoke(pay.pre_checkout, query=query, conn=conn, config=config)
        return query.result[0]

    assert ask("order:1") is True
    assert ask("order:1", user_id=8) is False
    assert ask("order:999") is False
    assert ask("garbage") is False
    assert ask("order:1", amount=total - 100) is False


def test_refused_invoice_cancels_the_order_and_returns_the_cart(conn):
    seed_demo_catalogue(conn)
    config = online_config()
    state = reach_confirm(conn, config)
    invoke(co.choose_payment, callback=FakeCallback("checkout:pay:card"), state=state, config=config)
    callback = press_confirm(conn, state, config, InvoiceBot(refuse=True))
    assert "Заказ не создан" in callback.message.last_text
    assert repo.get_order(conn, 1)["payment_status"] == "cancelled"
    assert repo.cart_count(conn, 7) == 1


def test_card_is_offered_only_with_a_provider_token(conn):
    config = replace(make_config(), payment_methods=frozenset({"cod", "card", "stars"}))
    assert co.methods_for(config) == ("cod", "stars")
    assert co.methods_for(make_config()) == ("cod",)


def test_promo_code_changes_the_total_and_is_spent_once(conn):
    seed_demo_catalogue(conn)
    promo_repo.create_promo(conn, "TEN", "percent", 10, max_uses=1)
    config = make_config()
    state = reach_confirm(conn, config)
    message = FakeMessage("ten")
    invoke(co.take_promo, message=message, state=state, conn=conn, config=config)
    assert "Скидка (TEN): −45,90 ₽" in message.last_text
    press_confirm(conn, state, config, FakeBot())
    order = repo.get_order(conn, 1)
    assert order["discount_kop"] == 4590 and order["total_kop"] == 45900 - 4590
    assert promo_repo.check_promo(conn, "TEN", 45900)[1] == "used_up"


def test_unknown_promo_is_explained_and_the_total_is_unchanged(conn):
    seed_demo_catalogue(conn)
    config = make_config()
    state = reach_confirm(conn, config)
    message = FakeMessage("нет такого")
    invoke(co.take_promo, message=message, state=state, conn=conn, config=config)
    assert "Такого промокода нет" in message.last_text
    assert asyncio.run(state.get_data())["checkout_discount"] == 0


def test_promo_used_up_between_screen_and_order_is_dropped_without_an_order(conn):
    seed_demo_catalogue(conn)
    promo_repo.create_promo(conn, "ONCE", "fixed", 5000, max_uses=1)
    config = make_config()
    state = reach_confirm(conn, config)
    invoke(co.take_promo, message=FakeMessage("once"), state=state, conn=conn, config=config)
    promo_repo.consume_promo(conn, "ONCE")  # somebody else was faster
    callback = press_confirm(conn, state, config, FakeBot())
    assert callback.alerts and "уже использован" in callback.alerts[0][0]
    assert conn.execute("SELECT count(*) FROM orders").fetchone()[0] == 0


def test_bonus_spending_is_capped_at_half_of_the_goods(conn):
    seed_demo_catalogue(conn)
    promo_repo.bonus_add(conn, 7, 100000)
    config = make_config()
    state = reach_confirm(conn, config)
    callback = FakeCallback("checkout:bonus")
    invoke(co.toggle_bonus, callback=callback, state=state, config=config)
    assert "Бонусы: −229,50 ₽" in callback.message.last_text
    press_confirm(conn, state, config, FakeBot())
    assert promo_repo.bonus_balance(conn, 7) == 100000 - 22950


def test_zero_total_order_is_not_sent_as_an_invoice(conn):
    seed_demo_catalogue(conn)
    promo_repo.create_promo(conn, "FREE", "percent", 100)
    config = online_config()
    state = reach_confirm(conn, config)
    invoke(co.take_promo, message=FakeMessage("free"), state=state, conn=conn, config=config)
    invoke(co.choose_payment, callback=FakeCallback("checkout:pay:card"), state=state, config=config)
    bot = InvoiceBot()
    press_confirm(conn, state, config, bot)
    assert bot.invoices == [] and repo.get_order(conn, 1)["payment_method"] == "cod"


def test_payment_buttons_show_only_when_there_is_a_choice():
    from bot.keyboards.checkout import confirm

    assert not any(b.callback_data.startswith("checkout:pay:") for b in buttons(confirm(("cod",))))
    many = buttons(confirm(("cod", "card", "stars"), "card"))
    assert [b.text for b in many][:3] == ["○ Оплата при получении", "● Картой онлайн", "○ Telegram Stars"]


def paid_message(order_id, charge, user_id=7):
    message = FakeMessage(user=FakeUser(user_id))
    message.successful_payment = SimpleNamespace(
        invoice_payload=f"order:{order_id}", telegram_payment_charge_id=charge, total_amount=45900, currency="RUB"
    )
    return message


def test_payment_arriving_after_the_order_expired_is_reported_to_the_owner_not_lost(conn):
    seed_demo_catalogue(conn)
    config = online_config()
    state = reach_confirm(conn, config)
    invoke(co.choose_payment, callback=FakeCallback("checkout:pay:card"), state=state, config=config)
    bot = InvoiceBot()
    press_confirm(conn, state, config, bot)
    repo.cancel_unpaid(conn, 1)  # the order expired while the customer was in 3-D Secure

    message = paid_message(1, "late-charge")
    invoke(pay.paid, message=message, conn=conn, config=config, bot=bot)
    assert sorted(chat for chat, _ in bot.sent) == [111, 222]
    assert all("late-charge" in text and "вручную" in text for _, text in bot.sent)
    assert "заказ уже закрыт" in message.last_text
    assert repo.count_orders(conn, "new") == 0


def test_a_second_invoice_for_a_paid_order_is_also_reported(conn):
    seed_demo_catalogue(conn)
    config = online_config()
    state = reach_confirm(conn, config)
    invoke(co.choose_payment, callback=FakeCallback("checkout:pay:stars"), state=state, config=config)
    bot = InvoiceBot()
    press_confirm(conn, state, config, bot)
    invoke(pay.paid, message=paid_message(1, "first"), conn=conn, config=config, bot=bot)
    bot.sent.clear()
    invoke(pay.paid, message=paid_message(1, "first"), conn=conn, config=config, bot=bot)  # same update again
    assert bot.sent == []
    invoke(pay.paid, message=paid_message(1, "second"), conn=conn, config=config, bot=bot)  # a different charge
    assert sorted(chat for chat, _ in bot.sent) == [111, 222] and "second" in bot.sent[0][1]


def test_double_tap_on_confirm_creates_one_order(conn):
    seed_demo_catalogue(conn)
    config = make_config()
    state = reach_confirm(conn, config)
    first = press_confirm(conn, state, config, FakeBot())
    second = press_confirm(conn, state, config, FakeBot())
    assert conn.execute("SELECT count(*) FROM orders").fetchone()[0] == 1
    assert second.alerts and second.alerts[0][1] is True and "принят" in first.message.last_text


def test_a_promo_typed_in_any_case_is_stored_normalised_and_refunded_on_cancel(conn):
    seed_demo_catalogue(conn)
    promo_repo.create_promo(conn, "ONCE", "fixed", 5000, max_uses=1)
    config = online_config()
    state = reach_confirm(conn, config)
    invoke(co.take_promo, message=FakeMessage(" once "), state=state, conn=conn, config=config)
    invoke(co.choose_payment, callback=FakeCallback("checkout:pay:card"), state=state, config=config)
    press_confirm(conn, state, config, InvoiceBot())
    assert repo.get_order(conn, 1)["promo_code"] == "ONCE"
    repo.cancel_unpaid(conn, 1)
    assert promo_repo.check_promo(conn, "ONCE", 10000)[1] is None
