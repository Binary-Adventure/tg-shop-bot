"""Cart rules, independent of Telegram and SQLite. A cart is {product_id: qty}; db/repo.py stores it."""

MAX_QTY = 99


def add(cart: dict[int, int], product_id: int, qty: int = 1) -> dict[int, int]:
    cart[product_id] = min(MAX_QTY, cart.get(product_id, 0) + qty)
    return cart


def set_qty(cart: dict[int, int], product_id: int, qty: int) -> dict[int, int]:
    """qty <= 0 removes the line; qty above MAX_QTY is clamped."""
    if qty <= 0:
        cart.pop(product_id, None)
    else:
        cart[product_id] = min(MAX_QTY, qty)
    return cart


def remove(cart: dict[int, int], product_id: int) -> dict[int, int]:
    cart.pop(product_id, None)
    return cart


def item_count(cart: dict[int, int]) -> int:
    return sum(cart.values())


def total_kop(cart: dict[int, int], prices: dict[int, int]) -> int:
    """prices: {product_id: price_kop}. Lines missing a price are skipped, never counted as free."""
    return sum(prices.get(product_id, 0) * qty for product_id, qty in cart.items())
