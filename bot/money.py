def format_price(kop: int) -> str:
    """45950 -> '459,50 ₽', 45900 -> '459 ₽'."""
    rub, rest = divmod(kop, 100)
    return f"{rub} ₽" if rest == 0 else f"{rub},{rest:02d} ₽"
