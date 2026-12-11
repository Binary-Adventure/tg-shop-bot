MAX_KOP = 10**10  # 100 million rubles: far above any shop price, far below SQLite's 64-bit integer limit


def parse_rubles(raw: str) -> int | None:
    """'459' -> 45900, '459.5' -> 45950, '459,50' -> 45950. None if it is not a positive, sane price."""
    cleaned = raw.strip().replace(" ", "").replace(",", ".")
    try:
        rub, _, kop = cleaned.partition(".")
        if len(kop) > 2:
            return None
        value = int(rub or 0) * 100 + int((kop or "0").ljust(2, "0"))
    except ValueError:
        return None
    return value if 0 < value <= MAX_KOP else None


def format_price(kop: int) -> str:
    """45950 -> '459,50 ₽', 45900 -> '459 ₽'."""
    rub, rest = divmod(kop, 100)
    return f"{rub} ₽" if rest == 0 else f"{rub},{rest:02d} ₽"
