from aiogram import F, Router
from aiogram.types import CallbackQuery

from bot import screen, texts
from bot.db import options, repo
from bot.keyboards import catalog as kb
from bot.money import format_price

router = Router(name="catalog")

PER_PAGE = 8


@router.callback_query(F.data == "catalog")
async def show_categories(callback: CallbackQuery, conn) -> None:
    rows = repo.list_categories(conn)
    await callback.message.edit_text(texts.CATEGORIES_TITLE, reply_markup=kb.categories(rows))
    await callback.answer()


@router.callback_query(F.data.startswith("catalog:"))
async def show_products(callback: CallbackQuery, conn) -> None:
    try:
        _, category_id, page = callback.data.split(":")
        category = repo.get_category(conn, int(category_id))
        page = int(page)
    except ValueError:
        await callback.answer()
        return
    if category is None:
        await callback.answer(texts.CATEGORY_GONE, show_alert=True)
        return

    rows = repo.list_products(conn, category["id"])
    title = texts.esc(category["title"])
    # the "back" button of a photo card lands here, so these screens must be able to replace a photo
    if not rows:
        await screen.show(
            callback.message,
            f"{title}\n\n{texts.CATEGORY_EMPTY}",
            reply_markup=kb.categories(repo.list_categories(conn)),
        )
        await callback.answer()
        return

    pages = -(-len(rows) // PER_PAGE)
    page = min(max(0, page), pages - 1)
    await screen.show(
        callback.message,
        f"{title}:",
        reply_markup=kb.products(rows, category["id"], page, PER_PAGE),
    )
    await callback.answer()


async def render_card(callback: CallbackQuery, conn, product) -> None:
    category = repo.get_category(conn, product["category_id"])

    def build(description: str) -> str:
        return texts.PRODUCT_CARD.format(
            title=texts.esc(product["title"]),
            description=texts.esc(description),
            price=format_price(product["price_kop"]),
            stock=texts.IN_STOCK if product["in_stock"] else texts.OUT_OF_STOCK,
            category=texts.esc(category["title"]) if category else "",
        )

    photo = product["photo_file_id"]
    # a photo caption is limited to 1024 characters, a text message is not
    text = screen.fit_caption(build, product["description"]) if photo else build(product["description"])
    favorite = options.is_favorite(conn, callback.from_user.id, product["id"])
    await screen.show(
        callback.message,
        text,
        reply_markup=kb.product_card(product["id"], product["category_id"], favorite),
        photo=photo,
    )


async def render_picker(callback: CallbackQuery, conn, product, groups: list, selected: set[int]) -> None:
    chosen = {o["id"]: o for g in groups for o in g["options"]}
    lines = []
    for group in groups:
        names = [chosen[i]["title"] for i in sorted(selected) if any(o["id"] == i for o in group["options"])]
        empty = texts.PICK_NOTHING_REQUIRED if group["required"] else texts.PICK_NOTHING
        lines.append(
            texts.PICK_GROUP.format(title=texts.esc(group["title"]), chosen=texts.esc(", ".join(names)) or empty)
        )
    price = product["price_kop"] + sum(chosen[i]["price_delta_kop"] for i in selected if i in chosen)
    await screen.show(
        callback.message,
        texts.PICK_TITLE.format(
            title=texts.esc(product["title"]), groups="\n".join(lines), price=format_price(price)
        ),
        reply_markup=kb.picker(product["id"], groups, selected),
        photo=product["photo_file_id"],
    )


@router.callback_query(F.data.startswith("product:"))
async def show_product(callback: CallbackQuery, conn) -> None:
    parts = callback.data.split(":")
    try:
        product = repo.get_product(conn, int(parts[1]))
    except (ValueError, IndexError):
        await callback.answer()
        return
    if product is None:
        await callback.answer(texts.PRODUCT_GONE, show_alert=True)
        return

    if len(parts) == 3 and parts[2] == "add":
        if not product["in_stock"]:
            await callback.answer(texts.OUT_OF_STOCK, show_alert=True)
            return
        groups = options.list_groups(conn, product["id"])
        if groups:
            await render_picker(callback, conn, product, groups, set())
            await callback.answer()
            return
        options.add_to_cart(conn, callback.from_user.id, product["id"], "")
        await callback.answer(texts.PRODUCT_ADDED.format(title=product["title"]))
        return

    await render_card(callback, conn, product)
    await callback.answer()


@router.callback_query(F.data.startswith("pick:"))
async def pick_options(callback: CallbackQuery, conn) -> None:
    """pick:<product>:<selected ids, comma separated>:<option id to toggle | done>. The selection lives in the
    callback data, so it needs no server state and survives a restart."""
    parts = callback.data.split(":")
    try:
        product = repo.get_product(conn, int(parts[1]))
        selected = {int(part) for part in parts[2].split(",") if part}
        action = parts[3]
    except (ValueError, IndexError):
        await callback.answer()
        return
    if product is None:
        await callback.answer(texts.PRODUCT_GONE, show_alert=True)
        return

    groups = options.list_groups(conn, product["id"])
    group_of = {o["id"]: g for g in groups for o in g["options"]}
    selected &= set(group_of)  # an option removed since the keyboard was drawn silently drops out

    if action == "done":
        if not product["in_stock"]:
            await callback.answer(texts.OUT_OF_STOCK, show_alert=True)
            return
        normalised = options.normalise_option_ids(conn, product["id"], sorted(selected))
        if normalised is None:
            await callback.answer(texts.PICK_INVALID, show_alert=True)
            return
        options.add_to_cart(conn, callback.from_user.id, product["id"], normalised)
        await callback.answer(texts.PRODUCT_ADDED.format(title=product["title"]))
        return

    try:
        toggled = int(action)
    except ValueError:
        await callback.answer()
        return
    if toggled not in group_of:
        await callback.answer(texts.PICK_OPTION_GONE, show_alert=True)
        return
    if toggled in selected:
        selected.discard(toggled)
    else:
        if group_of[toggled]["kind"] == "single":
            selected -= {o["id"] for o in group_of[toggled]["options"]}
        selected.add(toggled)
    await render_picker(callback, conn, product, groups, selected)
    await callback.answer()


@router.callback_query(F.data.startswith("fav:"))
async def toggle_favorite(callback: CallbackQuery, conn) -> None:
    try:
        product = repo.get_product(conn, int(callback.data.split(":")[1]))
    except (ValueError, IndexError):
        await callback.answer()
        return
    if product is None:
        await callback.answer(texts.PRODUCT_GONE, show_alert=True)
        return
    now_favorite = options.toggle_favorite(conn, callback.from_user.id, product["id"])
    await render_card(callback, conn, product)
    await callback.answer(texts.FAV_ADDED if now_favorite else texts.FAV_REMOVED)
