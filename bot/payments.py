"""Invoices for Telegram Payments (card, test mode) and Stars. Pure functions: no network, no database.

Card amounts are kopecks, which is what the Bot API wants for RUB. Stars (currency XTR) are whole units, so the
total in kopecks is divided by the price of one star from the config and rounded up: the shop never undercharges.
"""

from aiogram.types import LabeledPrice

CARD, STARS, COD = "card", "stars", "cod"
PAYLOAD_PREFIX = "order:"
TITLE_LIMIT, DESCRIPTION_LIMIT, LABEL_LIMIT = 32, 255, 64


def stars_for(total_kop: int, star_price_kop: int) -> int:
    """150 kop per star: 459 rub -> 306 stars. Never 0 for a positive total."""
    if total_kop <= 0:
        return 0
    return -(-total_kop // star_price_kop)


def payload(order_id: int) -> str:
    return f"{PAYLOAD_PREFIX}{order_id}"


def order_id_from_payload(raw: str) -> int | None:
    """Parses what Telegram echoes back in pre_checkout_query and successful_payment."""
    if not raw.startswith(PAYLOAD_PREFIX):
        return None
    tail = raw[len(PAYLOAD_PREFIX) :]
    return int(tail) if tail.isdigit() else None


def invoice_kwargs(
    method: str,
    order_id: int,
    shop_name: str,
    lines: list[tuple[str, int]],
    star_price_kop: int,
    provider_token: str = "",
) -> dict:
    """Arguments for bot.send_invoice. lines: [(label, amount_kop)]; discounts are negative lines,
    so the total of the invoice equals the total of the order to the kopeck."""
    total = sum(amount for _, amount in lines)
    common = {
        "title": f"Заказ №{order_id}"[:TITLE_LIMIT],
        "description": f"{shop_name}: оплата заказа №{order_id}"[:DESCRIPTION_LIMIT],
        "payload": payload(order_id),
    }
    if method == STARS:
        # one price line: Stars invoices accept exactly one
        stars = stars_for(total, star_price_kop)
        return {
            **common,
            "currency": "XTR",
            "prices": [LabeledPrice(label=f"Заказ №{order_id}"[:LABEL_LIMIT], amount=stars)],
            "provider_token": "",
        }
    if method == CARD:
        if not provider_token:
            raise ValueError("PAYMENT_PROVIDER_TOKEN is not set")
        return {
            **common,
            "currency": "RUB",
            "prices": [LabeledPrice(label=label[:LABEL_LIMIT], amount=amount) for label, amount in lines],
            "provider_token": provider_token,
        }
    raise ValueError(f"no invoice for payment method {method!r}")


def amount_matches(method: str, total_kop: int, paid: int, star_price_kop: int) -> bool:
    """pre_checkout guard: the amount Telegram is about to charge must equal what the order costs now."""
    expected = stars_for(total_kop, star_price_kop) if method == STARS else total_kop
    return paid == expected
