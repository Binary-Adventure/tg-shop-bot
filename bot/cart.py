"""Cart rules, independent of Telegram. The cart is {product_id: qty} and lives in FSM data."""

MAX_QTY = 99

CART_KEY = "cart"


def add(cart: dict[int, int], product_id: int, qty: int = 1) -> dict[int, int]:
    cart[product_id] = min(MAX_QTY, cart.get(product_id, 0) + qty)
    return cart


async def load(state) -> dict[int, int]:
    """Read the cart from FSM data. SQLite keeps orders, not carts: a restart empties carts."""
    data = await state.get_data()
    return {int(product_id): qty for product_id, qty in data.get(CART_KEY, {}).items()}


async def save(state, cart: dict[int, int]) -> None:
    await state.update_data({CART_KEY: {str(product_id): qty for product_id, qty in cart.items()}})


async def count(state) -> int:
    return item_count(await load(state))


async def clear_keep_cart(state) -> None:
    """Drop the FSM state and flow data (checkout, admin forms) but keep the cart."""
    cart = await load(state)
    await state.clear()
    if cart:
        await save(state, cart)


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
