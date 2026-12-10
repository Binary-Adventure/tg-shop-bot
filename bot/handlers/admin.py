from aiogram import Bot, F, Router
from aiogram.filters import Command, Filter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message

from bot import cart as cart_rules
from bot import texts
from bot.config import Config
from bot.db import repo
from bot.keyboards import admin as kb
from bot.money import format_price
from bot.notify import send_safe

router = Router(name="admin")


class IsAdmin(Filter):
    async def __call__(self, event, config: Config) -> bool:
        user = getattr(event, "from_user", None)
        return bool(user) and user.id in config.admin_ids


class AddProduct(StatesGroup):
    title = State()
    price = State()
    category = State()


def parse_price(raw: str) -> int | None:
    """'459' -> 45900, '459.5' -> 45950, '459,50' -> 45950. None if it is not a price."""
    cleaned = raw.strip().replace(" ", "").replace(",", ".")
    try:
        rub, _, kop = cleaned.partition(".")
        if len(kop) > 2:
            return None
        value = int(rub or 0) * 100 + int((kop or "0").ljust(2, "0"))
    except ValueError:
        return None
    return value if value > 0 else None


def order_text(order, items) -> str:
    body = "\n".join(
        texts.CART_LINE.format(
            title=texts.esc(row["title_snapshot"]),
            qty=row["qty"],
            sum=format_price(row["price_kop_snapshot"] * row["qty"]),
        )
        for row in items
    )
    return texts.ADMIN_ORDER_CARD.format(
        number=order["id"],
        date=texts.esc(order["created_at"][:16]),
        body=body,
        total=format_price(order["total_kop"]),
        name=texts.esc(order["customer_name"]) or texts.ORDER_SKIPPED,
        phone=texts.esc(order["phone"]) or texts.ORDER_SKIPPED,
        comment=texts.esc(order["comment"]) or texts.ORDER_SKIPPED,
        status=texts.status_label(order["status"]),
    )


async def render_order(message, conn, order_id: int) -> bool:
    order = repo.get_order(conn, order_id)
    if order is None:
        return False
    await message.edit_text(
        order_text(order, repo.get_order_items(conn, order_id)),
        reply_markup=kb.order_card(order["id"], order["status"]),
    )
    return True


async def render_menu(message, conn) -> None:
    count = repo.count_orders(conn, "new")
    await message.edit_text(texts.ADMIN_MENU.format(new_count=count), reply_markup=kb.admin_menu(count))


async def render_products(message, conn) -> None:
    rows = repo.list_products_admin(conn)
    lines = "\n".join(
        texts.ADMIN_PRODUCT_LINE.format(
            title=texts.esc(row["title"]),
            price=format_price(row["price_kop"]),
            state=(
                texts.ADMIN_STATE_HIDDEN
                if not row["is_active"]
                else (texts.IN_STOCK if row["in_stock"] else texts.ADMIN_STATE_OUT)
            ),
        )
        for row in rows
    )
    await message.edit_text(
        f"{texts.ADMIN_PRODUCTS_TITLE}\n\n{lines}", reply_markup=kb.products(rows)
    )


@router.message(Command("admin"), IsAdmin())
async def admin_menu(message: Message, state: FSMContext, conn) -> None:
    await cart_rules.clear_keep_cart(state)  # leaves a half-filled "add product" form
    count = repo.count_orders(conn, "new")
    await message.answer(texts.ADMIN_MENU.format(new_count=count), reply_markup=kb.admin_menu(count))


@router.message(Command("admin"), ~IsAdmin())
async def admin_denied(message: Message) -> None:
    await message.answer(texts.ADMIN_DENIED)


@router.callback_query(F.data == "admin", IsAdmin())
async def admin_menu_callback(callback: CallbackQuery, conn) -> None:
    await render_menu(callback.message, conn)
    await callback.answer()


@router.callback_query(F.data == "admin:queue", IsAdmin())
async def show_queue(callback: CallbackQuery, conn) -> None:
    orders = repo.list_orders_by_status(conn, "new")
    if not orders:
        await render_menu(callback.message, conn)
    else:
        await callback.message.edit_text(texts.ADMIN_QUEUE_TITLE, reply_markup=kb.queue(orders))
    await callback.answer()


@router.callback_query(F.data.startswith("admin:order:"), IsAdmin())
async def show_order(callback: CallbackQuery, conn) -> None:
    if not await render_order(callback.message, conn, int(callback.data.split(":")[2])):
        await callback.answer(texts.ORDER_NOT_FOUND, show_alert=True)
        return
    await callback.answer()


@router.callback_query(F.data.startswith("admin:set:"), IsAdmin())
async def change_status(callback: CallbackQuery, conn, bot: Bot) -> None:
    _, _, order_id, status = callback.data.split(":")
    order_id = int(order_id)
    order = repo.get_order(conn, order_id)
    if order is None:
        await callback.answer(texts.ORDER_NOT_FOUND, show_alert=True)
        return
    if status not in kb.allowed_next(order["status"]):
        # stale button: the order has moved on, do not roll it back or notify twice
        await render_order(callback.message, conn, order_id)
        await callback.answer()
        return

    repo.set_status(conn, order_id, status)
    await send_safe(
        bot,
        order["user_id"],
        texts.CUSTOMER_STATUS_CHANGED.format(number=order_id, status=texts.status_label(status)),
    )
    await render_order(callback.message, conn, order_id)
    await callback.answer(f"Статус: {texts.status_label(status)}")


@router.callback_query(F.data == "admin:products", IsAdmin())
async def show_products(callback: CallbackQuery, conn) -> None:
    await render_products(callback.message, conn)
    await callback.answer()


@router.callback_query(F.data.startswith("admin:product:"), IsAdmin())
async def show_product(callback: CallbackQuery, conn) -> None:
    product = repo.get_product_any(conn, int(callback.data.split(":")[2]))
    if product is None:
        await callback.answer(texts.PRODUCT_GONE, show_alert=True)
        return
    await callback.message.edit_text(
        f"{texts.esc(product['title'])} · {format_price(product['price_kop'])}",
        reply_markup=kb.product_card(
            product["id"], bool(product["in_stock"]), bool(product["is_active"])
        ),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("admin:stock:"), IsAdmin())
async def toggle_stock(callback: CallbackQuery, conn) -> None:
    product = repo.get_product_any(conn, int(callback.data.split(":")[2]))
    if product is None:
        await callback.answer(texts.PRODUCT_GONE, show_alert=True)
        return
    repo.set_product_stock(conn, product["id"], not product["in_stock"])
    updated = repo.get_product_any(conn, product["id"])
    await callback.message.edit_text(
        f"{texts.esc(updated['title'])} · {format_price(updated['price_kop'])}",
        reply_markup=kb.product_card(
            updated["id"], bool(updated["in_stock"]), bool(updated["is_active"])
        ),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("admin:hide:"), IsAdmin())
async def toggle_visibility(callback: CallbackQuery, conn) -> None:
    product = repo.get_product_any(conn, int(callback.data.split(":")[2]))
    if product is None:
        await callback.answer(texts.PRODUCT_GONE, show_alert=True)
        return
    repo.set_product_active(conn, product["id"], not product["is_active"])
    await render_products(callback.message, conn)
    await callback.answer("Скрыт" if product["is_active"] else "Показан")


@router.callback_query(F.data == "admin:add", IsAdmin())
async def add_product(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(AddProduct.title)
    await callback.message.edit_text(texts.ADMIN_ADD_NAME, reply_markup=kb.cancel_only())
    await callback.answer()


@router.message(AddProduct.title, IsAdmin())
async def add_title(message: Message, state: FSMContext) -> None:
    title = (message.text or "").strip()
    if len(title) < 2:
        await message.answer(texts.ADMIN_ADD_NAME, reply_markup=kb.cancel_only())
        return
    await state.update_data(product_title=title[:120])
    await state.set_state(AddProduct.price)
    await message.answer(texts.ADMIN_ADD_PRICE, reply_markup=kb.cancel_only())


@router.message(AddProduct.price, IsAdmin())
async def add_price(message: Message, state: FSMContext, conn) -> None:
    price = parse_price(message.text or "")
    if price is None:
        await message.answer(texts.ADMIN_ADD_PRICE_BAD, reply_markup=kb.cancel_only())
        return
    await state.update_data(product_price=price)
    await state.set_state(AddProduct.category)
    await message.answer(
        texts.ADMIN_ADD_CATEGORY, reply_markup=kb.pick_category(repo.list_categories(conn))
    )


@router.callback_query(AddProduct.category, F.data.startswith("admin:cat:"), IsAdmin())
async def add_category(callback: CallbackQuery, state: FSMContext, conn) -> None:
    data = await state.get_data()
    await cart_rules.clear_keep_cart(state)
    category = repo.get_category(conn, int(callback.data.split(":")[2]))
    if "product_title" not in data or "product_price" not in data or category is None:
        # form data lost (restart) or the category was removed meanwhile
        await render_menu(callback.message, conn)
        await callback.answer(texts.ADMIN_ADD_LOST, show_alert=True)
        return
    repo.create_product(conn, category["id"], data["product_title"], data["product_price"])
    await callback.message.edit_text(
        texts.ADMIN_ADDED.format(
            title=texts.esc(data["product_title"]), price=format_price(data["product_price"])
        ),
        reply_markup=kb.admin_menu(repo.count_orders(conn, "new")),
    )
    await callback.answer()


@router.callback_query(F.data == "admin:cancel", IsAdmin())
async def cancel_add(callback: CallbackQuery, state: FSMContext, conn) -> None:
    await cart_rules.clear_keep_cart(state)
    await render_menu(callback.message, conn)
    await callback.answer(texts.ADMIN_CANCELLED)


@router.callback_query(F.data.startswith("admin"), ~IsAdmin())
async def admin_denied_callback(callback: CallbackQuery) -> None:
    await callback.answer(texts.ADMIN_DENIED, show_alert=True)
