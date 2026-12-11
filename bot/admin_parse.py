"""Parsing of the one-line forms the owner types in the admin chat. Pure functions, no Telegram, no database."""

from datetime import datetime, timedelta, timezone

from bot.money import parse_rubles

TIME_FORMAT = "%Y-%m-%d %H:%M:%S"


def parse_promo(raw: str, now: datetime | None = None) -> dict | None:
    """'LETO10 10%'  ·  'WELCOME 200 min=1000 uses=50 days=30'.
    A bare number is rubles off, 'N%' is a percentage. min and uses are optional, days sets the expiry."""
    parts = raw.split()
    if len(parts) < 2:
        return None
    code = parts[0].upper()
    if not code.isalnum() or not 3 <= len(code) <= 20:
        return None
    value_raw = parts[1]
    if value_raw.endswith("%"):
        kind, value = "percent", int(value_raw[:-1]) if value_raw[:-1].isdigit() else 0
        if not 1 <= value <= 100:
            return None
    else:
        kind, value = "fixed", parse_rubles(value_raw)
        if not value:
            return None
    promo = {"code": code, "kind": kind, "value": value, "min_order_kop": 0, "max_uses": None, "expires_at": None}
    for extra in parts[2:]:
        key, _, number = extra.partition("=")
        if not number.isdigit() or len(number) > 9:  # 9 digits: no overflow in SQLite or in timedelta
            return None
        count = int(number)
        if key == "min":
            promo["min_order_kop"] = count * 100
        elif key == "uses" and count > 0:
            promo["max_uses"] = count
        elif key == "days" and 0 < count <= 3650:
            promo["expires_at"] = ((now or datetime.now(timezone.utc)) + timedelta(days=count)).strftime(TIME_FORMAT)
        else:
            return None
    return promo


def parse_option_group(raw: str) -> dict | None:
    """'Размер*: 30 см, 40 см +100, 50 см +200' is a required pick-one group, '*' marks required.
    'Добавки+: Сыр +50, Бекон +80' is a pick-any group, '+' marks multi. Prices are rubles added to the product."""
    head, sep, tail = raw.partition(":")
    if not sep:
        return None
    head = head.strip()
    required = "*" in head
    multi = head.endswith("+") or head.rstrip("*").endswith("+")
    title = head.replace("*", "").replace("+", "").strip()
    if not title:
        return None
    items = []
    for chunk in tail.split(","):
        chunk = chunk.strip()
        if not chunk:
            continue
        name, _, price = chunk.rpartition(" +")
        if name and price.replace(",", "").replace(".", "").isdigit():
            items.append((name.strip(), parse_rubles(price) or 0))
        else:
            items.append((chunk, 0))
    if not items or any(not name for name, _ in items):
        return None
    return {"title": title, "kind": "multi" if multi else "single", "required": required, "options": items}
